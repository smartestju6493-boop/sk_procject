import sys
import os
import json
import base64
import requests

if sys.stdout.encoding.lower() != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')

OLLAMA_URL = "http://localhost:11434/api/generate"
# Note: Basic 'qwen2.5' might be a text-only model. If you get an error reading images, 
# you should try a vision-enabled model like 'llava' or 'qwen2.5-vl' if available via Ollama.
MODEL_NAME = "qwen2.5vl:7b"
SAMPLE_IMAGE = "sample_menu.jfif"

def encode_image(image_path):
    with open(image_path, "rb") as image_file:
        return base64.b64encode(image_file.read()).decode('utf-8')

def extract_menu_via_vlm(image_path):
    if not os.path.exists(image_path):
        print(f"[!] 에러: '{image_path}' 파일을 찾을 수 없습니다.")
        print("💡 힌트: 테스트하실 '메뉴판'이나 '안내문' 사진 1장을 프로젝트 폴더에 'sample_menu.jpg' 이름으로 넣어주세요!")
        return
        
    print(f"[*] 이미지 로드 완료: {image_path}")
    base64_image = encode_image(image_path)
    
    print(f"[*] Ollama ({MODEL_NAME}) VLM 에이전트 구동 중... (이미지 파싱)")
    print(f"[*] 서버 주소: {OLLAMA_URL} / 잠시만 기다려주세요...")
    
    # Phase 3 : 비정형 데이터 추출을 위한 시스템 프롬프트 최적화 (Optimized Prompt)
    prompt = """
이미지 속 텍스트를 정확하게 판독하여 지정된 JSON 포맷으로만 출력하라.

[데이터 추출 및 정제 규칙]
1. 영업시간(hours): 이미지에 시간이 있다면 "HH:MM - HH:MM" 형식으로 정제하라. 없으면 null.
2. 휴무일(closed_days): 휴무 안내가 있다면 요일이나 날짜를 추출하라. 없으면 null.
3. 메뉴(menu): 메뉴명(name)과 가격(price)을 정확히 매핑하라.
   - 가격(price)은 '원', ',', '\\' 등의 기호를 모두 제거하고 순수 '정수(Integer)' 타입으로만 변환하라. (예: "15,000원" -> 15000)
   - "싯가", "변동", "무료" 등 숫자로 변환할 수 없는 가격은 price 필드를 null로 처리하고, name 필드에 해당 내용을 병기하라. (예: {"name": "활어회(싯가)", "price": null})
4. 환각(Hallucination) 금지: 이미지에서 식별할 수 없는 정보는 절대 유추하지 말고 null 또는 빈 배열 []을 반환하라.
5. 마크다운 태그(```json 등)나 부연 설명, 인사말을 절대 포함하지 마라. 오직 순수한 JSON 객체 텍스트만 출력하라.

[출력 JSON 포맷 예시]
{
  "hours": "09:00 - 20:00",
  "closed_days": "매주 화요일",
  "menu": [
    {"name": "오징어순대", "price": 15000},
    {"name": "모듬회(대)", "price": 80000},
    {"name": "대게(싯가)", "price": null}
  ]
}
"""
    
    payload = {
        "model": MODEL_NAME,
        "prompt": prompt,
        "images": [base64_image],
        "stream": False,
        "format": "json"  # Ollama 0.1.24+ JSON 모드 강제
    }
    
    try:
        response = requests.post(OLLAMA_URL, json=payload, timeout=300)
        response.raise_for_status()
        
        result_content = response.json().get('response', '')
        
        # JSON 포맷팅 출력
        parsed_json = json.loads(result_content)
        print("\n✅ [로컬 VLM 이미지 파싱 및 추출 완료]")
        # print(json.dumps(parsed_json, indent=2, ensure_ascii=False))
        return parsed_json
        
    except requests.exceptions.ConnectionError:
        print("\n[!] 연결 에러: Ollama 프로세스가 백그라운드에 켜져 있는지 확인하세요.")
    except json.JSONDecodeError:
        print("\n[!] 에러: LLM이 올바른 JSON을 반환하지 않았습니다. (모델 제한일 수 있음)")
        print(f"원시 응답값: {result_content}")
    except Exception as e:
        print(f"\n[!] 예측 실패: {e}")
        print("💡 핵심 체크: Ollama에 구동 중인 'qwen2.5' 모델이 이미지를 인식할 수 없는 텍스트 전용(Text-only) 모델일 수 있습니다.")
        print("해결책: 멀티모달(Vision)을 공식 지원하는 `llava`, `bakllava`, `llama3-vision` 등으로 MODEL_NAME을 변경해 보세요.")
        if 'response' in locals():
            print(f"원시 에러 응답: {response.text}")
        return None

if __name__ == "__main__":
    print("=====================================================")
    print("Phase 3: 로컬 VLM (Vision Language Model) 데이터 파이프라인")
    print("=====================================================")
    extract_menu_via_vlm(SAMPLE_IMAGE)
