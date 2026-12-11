import os
import requests
import urllib.parse
from dotenv import load_dotenv

load_dotenv()

NAVER_CLIENT_ID = os.getenv("NAVER_CLIENT_ID")
NAVER_CLIENT_SECRET = os.getenv("NAVER_CLIENT_SECRET")

def fetch_places_from_naver(query, display=5):
    """Fetch place information from Naver Local Search API."""
    if not NAVER_CLIENT_ID or not NAVER_CLIENT_SECRET or NAVER_CLIENT_ID == "your_naver_client_id_here":
        print("Error: Naver API keys are missing in .env")
        return []

    url = f"https://openapi.naver.com/v1/search/local.json?query={urllib.parse.quote(query)}&display={display}"
    
    headers = {
        "X-Naver-Client-Id": NAVER_CLIENT_ID,
        "X-Naver-Client-Secret": NAVER_CLIENT_SECRET
    }
    
    response = requests.get(url, headers=headers)
    if response.status_code == 200:
        data = response.json()
        return data.get("items", [])
    else:
        print(f"Error fetching Naver data: {response.status_code}")
        print(response.text)
        return []

if __name__ == "__main__":
    # Test execution
    print("Testing Naver API Call...")
    places = fetch_places_from_naver("속초시 교동 카페", display=2)
    for p in places:
        print(p)
