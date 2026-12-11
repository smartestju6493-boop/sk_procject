import requests
import json

url = "http://127.0.0.1:8000/extract"
file_path = "test_images/sample_menu.jpg"

print(f"[*] API 서버 ({url}) 로 '{file_path}' 전송 시작...")

try:
    with open(file_path, "rb") as f:
        files = {"file": f}
        # 넉넉한 타임아웃
        response = requests.post(url, files=files, timeout=300)
        
    print(f"\n[HTTP Status] {response.status_code}")
    print("\n[Parsed JSON Response]")
    print(json.dumps(response.json(), indent=2, ensure_ascii=False))
except Exception as e:
    print(f"[!] 에러 발생: {e}")
