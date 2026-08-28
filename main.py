import json
import re
import time
from datetime import datetime
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# 관제 PC Wi-Fi IP
HOST_IP = "192.168.0.76"

ENEX_API_URL = f"http://{HOST_IP}:8080/http://192.168.100.10:9935/enexrcg"
REG_CAR_API_URL = f"http://{HOST_IP}:8080/http://192.168.100.10:9935/scs/get"

# n8n Webhook URL
N8N_WEBHOOK_URL = "https://n8n-production-01e0.up.railway.app/webhook/car-sync"


def extract_token_from_file(file_path="token.txt"):
    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read()
    match = re.search(r"Authorization[:\s]+([^\s\'\"\^\\]+)", content)
    if match:
        return match.group(1).strip().replace("^", "")
    raise ValueError("token.txt에서 토큰을 찾을 수 없습니다.")


def get_headers(token):
    return {
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Authorization": token,
        "Content-Type": "application/json",
        "Origin": "http://192.168.100.10:84",
        "Referer": "http://192.168.100.10:84/",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    }


def create_session():
    """안정적인 네트워크 통신을 위한 재시도 세션"""
    session = requests.Session()
    retry_strategy = Retry(
        total=3,
        backoff_factor=1,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["POST"],
    )
    adapter = HTTPAdapter(max_retries=retry_strategy)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def main():
    token = extract_token_from_file()
    headers = get_headers(token)
    session = create_session()

    # 1. 정기차량 등록 명부 조회
    print("📋 정기차량 등록 명부 가져오는 중...")
    reg_payload = {
        "parkname": "",
        "carno": "",
        "username": "",
        "org": "",
        "part": "",
        "pos": "",
        "scuserid": "",
        "scsttypeid": "",
        "shopid": "",
        "carexist": 0,
    }
    reg_res = session.post(
        REG_CAR_API_URL, headers=headers, json=reg_payload, timeout=20
    )
    reg_data = reg_res.json()

    reg_dict = {}
    if isinstance(reg_data, list):
        for item in reg_data:
            c_no = item.get("carno", "").strip().replace(" ", "")
            if c_no:
                reg_dict[c_no] = {
                    "group": item.get("scstname")
                    or item.get("groupname")
                    or item.get("org", ""),
                    "name": item.get("username") or item.get("name", ""),
                    "phone": item.get("tel") or item.get("phone") or item.get("hp", ""),
                    "dong": item.get("part") or item.get("dong", ""),
                    "ho": item.get("pos") or item.get("ho", ""),
                }
    print(f"✅ 정기차량 등록 정보 {len(reg_dict)}대 로드 완료")

    # 2. 당일 입출차 기록 조회
    today = datetime.now().strftime("%Y-%m-%d")
    print(f"🚗 {today} 입출차 기록 가져오는 중...")
    enex_payload = {
        "parkno": "",
        "bgndt": f"{today}T00:00:00",
        "enddt": f"{today}T23:59:59",
        "carno": "",
        "enextypeid": "",
        "tkttypeid": "",
    }
    enex_res = session.post(
        ENEX_API_URL, headers=headers, json=enex_payload, timeout=20
    )
    enex_data = enex_res.json()

    # 3. 데이터 결합
    combined_list = []
    if isinstance(enex_data, list):
        for item in enex_data:
            c_no_raw = item.get("carno", "")
            c_no_clean = c_no_raw.strip().replace(" ", "")
            info = reg_dict.get(c_no_clean, {})

            dong = info.get("dong", "")
            ho = info.get("ho", "")
            dong_ho = f"{dong}동 {ho}호" if dong and ho else (dong or ho or "")

            combined_list.append(
                {
                    "carno": c_no_raw,
                    "gubun": item.get("ttname", "정기권"),
                    "inout": item.get("etname", ""),
                    "time": item.get("enexdt", ""),
                    "gate": item.get("eqname", ""),
                    "group": info.get("group", ""),
                    "name": info.get("name", ""),
                    "phone": info.get("phone", ""),
                    "dong_ho": dong_ho,
                    "img_path": item.get("rcgfname", ""),
                }
            )

    total_count = len(combined_list)
    print(f"✨ 최종 결합 데이터 {total_count}건 생성 완료!")

    # 4. n8n 전송 (200건씩 분할 전송)
    if combined_list:
        chunk_size = 200
        print(f"📡 n8n Webhook으로 전송 시작 (총 {total_count}건)...")

        for i in range(0, total_count, chunk_size):
            chunk = combined_list[i : i + chunk_size]
            res = session.post(N8N_WEBHOOK_URL, json={"items": chunk}, timeout=30)
            print(
                f"  ➔ [{i + 1} ~ {min(i + chunk_size, total_count)}건] 전송 완료 (상태: {res.status_code})"
            )
            time.sleep(0.5)

        print("🎉 전체 데이터 전송 완료!")


if __name__ == "__main__":
    main()
