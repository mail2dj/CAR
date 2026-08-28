import json
import json
import re
from datetime import datetime
import requests

HOST_IP = "192.168.0.93"
url = f"http://{HOST_IP}:8080/http://192.168.100.10:9935/enexrcg"


def extract_token_from_file(file_path="token.txt"):
    """token.txt에서 Authorization JWT 토큰만 자동 추출"""
    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read()

    # 정규식으로 Authorization: 뒤의 토큰 문자열 추출
    match = re.search(r"Authorization[:\s]+([^\s\'\"\^\\]+)", content)
    if match:
        token = match.group(1).strip()
        # 토큰 중간에 혹시 들어간 캐럿(^)이나 공백 제거
        token = token.replace("^", "")
        print(f"🔑 토큰 자동 추출 성공! (앞 30자리: {token[:30]}...)")
        return token
    else:
        raise ValueError("token.txt 파일에서 Authorization 토큰을 찾을 수 없습니다.")


def fetch_parking_data():
    try:
        token = extract_token_from_file()

        headers = {
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
            "Authorization": token,
            "Connection": "keep-alive",
            "Content-Type": "application/json",
            "Origin": "http://192.168.100.10:84",
            "Referer": "http://192.168.100.10:84/",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/151.0.0.0 Safari/537.36",
        }

        today = datetime.now().strftime("%Y-%m-%d")
        payload = {
            "parkno": "",
            "bgndt": f"{today}T00:00:00",
            "enddt": f"{today}T23:59:59",
            "carno": "",
            "enextypeid": "",
            "tkttypeid": "",
        }

        response = requests.post(url, headers=headers, json=payload, timeout=10)

        if response.status_code != 200:
            print(f"서버 응답 에러 ({response.status_code}): {response.text}")
            return None

        data = response.json()
        print(f"✅ 조회 성공! 오늘 입출차 총 건수: {len(data)}건\n")
        return data

    except Exception as e:
        print(f"실행 에러: {e}")
        return None


if __name__ == "__main__":
    result = fetch_parking_data()
    if result:
        print("[최신 입출차 데이터 샘플]")
        print(json.dumps(result[:3], indent=2, ensure_ascii=False))
