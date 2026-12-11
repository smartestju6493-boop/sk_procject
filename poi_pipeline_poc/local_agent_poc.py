import json
import time
import requests
import urllib.parse
from playwright.sync_api import sync_playwright

OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL_NAME = "qwen2.5vl:7b"  # qwen2.5-vl 등 사용자 환경에 맞춰 변경 가능

def scrape_search_text(query):
    """Scrape visible text from a Google search page."""
    print(f"[*] Playwright 봇 가동 - '{query}' 검색 중...")
    
    scraped_text = ""
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
            locale="ko-KR"
        )
        page = context.new_page()
        
        try:
            url = f"https://www.google.com/search?q={urllib.parse.quote(query)}"
            page.goto(url, wait_until="domcontentloaded")
            time.sleep(3)  # Wait for dynamic rendering
            
            # Extracting the whole body's visible text. 
            # To save LLM tokens, we try to target the Knowledge Panel right-side block (#rhs) first
            rhs_panel = page.query_selector('#rhs')
            if rhs_panel:
                scraped_text = rhs_panel.inner_text()
                print("[*] 지식 패널(우측) 텍스트 확보 성공! (문맥 압축 완료)")
            else:
                print("[!] 지식 패널을 찾을 수 없어 전체 페이지 텍스트를 수집합니다.")
                body = page.query_selector('body')
                if body:
                    scraped_text = body.inner_text()
                
        except Exception as e:
            print(f"Crawler error: {e}")
        finally:
            browser.close()
            
    return scraped_text

def extract_info_via_llm(raw_text):
    """Pass raw text to Local Ollama Qwen2.5 and parse JSON."""
    if not raw_text.strip():
        return {"error": "No text fetched"}
        
    print(f"\n[*] Ollama ({MODEL_NAME}) 모델 추론 구동 중... (문맥 분석 및 추출)")
    
    # We truncate text if it is massive to avoid Context length overflow and speed up inference
    truncated_text = raw_text[:3000]
    
    prompt = f"""
다음은 상가 검색에 대한 구글 웹 페이지의 원문 텍스트입니다. 
당신은 정보를 추출(Extraction)하는 AI 에이전트입니다.
이 텍스트를 읽고 '영업 시간', '주소', '전화번호'를 완벽하게 추출하여 아래 JSON 형식으로만 응답하세요. 
JSON 외에 다른 인사말이나 설명은 일절 출력하지 마세요.
찾을 수 없는 항목은 null로 기재하세요.

[JSON 응답 포맷]
{{
  "hours": "...",
  "address": "...",
  "phone": "..."
}}

[웹 페이지 원문 텍스트]
{truncated_text}
"""
    
    payload = {
        "model": MODEL_NAME,
        "prompt": prompt,
        "stream": False,
        "format": "json"  # 강제로 JSON 출력 형태를 지시 (Ollama 0.1.24+ 지원)
    }
    
    try:
        response = requests.post(OLLAMA_URL, json=payload, timeout=120)
        response.raise_for_status()
        
        result_content = response.json().get('response', '')
        
        # Parse JSON
        parsed_json = json.loads(result_content)
        return parsed_json
        
    except Exception as e:
        print(f"LLM API 에러: {e}")
        print("힌트: Ollama 서비스가 실행 중인지 확인하고, 모델 이름(qwen2.5vl:7b)이 정확한지 확인하세요 (`ollama list`)")
        if 'response' in locals():
            print(f"Raw Response: {response.text}")
        return None

if __name__ == "__main__":
    # Test query
    test_query = "속초 만석닭강정 본점"
    print("====================================================")
    print(f"🚀 Local LLM Web Agent 파이프라인 테스트")
    print("====================================================")
    
    # 1. Scrape
    text_data = scrape_search_text(test_query)
    
    # 2. Extract
    if text_data:
        extracted_data = extract_info_via_llm(text_data)
        if extracted_data:
            print("\n✅ [로컬 LLM 최종 추출 결과]")
            print(json.dumps(extracted_data, indent=2, ensure_ascii=False))
        else:
            print("\n❌ 정보 추출 실패")
    else:
        print("웹 페이지에서 텍스트를 가져오지 못했습니다.")
