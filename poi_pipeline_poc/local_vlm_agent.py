import os
import json
import base64
import requests

OLLAMA_URL = "http://localhost:11434/api/generate"
# Note: Basic 'qwen2.5' might be a text-only model. If you get an error reading images, 
# you should try a vision-enabled model like 'llava' or 'qwen2.5-vl' if available via Ollama.
MODEL_NAME = "qwen2.5" 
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
당신은 대한민국 지역 상가의 이미지 속 텍스트를 정확하게 판독하고 정형화된 JSON 포맷으로 
변환하는 역할을 맡은 전문 AI 에이전트입니다.
업로드된 사진(메뉴판, 영업시간 등)을 분석하여 아래 내용만 추출하세요.

[요구사항]
1. 사진 내 텍스트에서 '영업시간(hours)'과 '정기 휴무일(closed_days)'을 정확히 찾으세요.
2. 메뉴와 가격 정보가 있다면 숫자만 추출하여 리스트(menu)로 매핑하세요 (예: 4,000).
3. 절대 환각(Hallucination)을 일으키지 마시고, 텍스트에서 찾을 수 없는 항목은 null 또는 빈 리스트 [] 로 처리하세요.
4. 인사말, 변환 과정, 부연 설명 등 일체의 다른 출력 없이 오직 요구된 포맷의 JSON만 응답하세요.

[출력 JSON 포맷]
{
  "hours": "00:00 - 00:00 형식",
  "closed_days": "휴무일 문자열",
  "menu": [
    {"name": "수제돈까스", "price": 10000}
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
        print("\n✅ [로컬 VLM 이미지 파싱 및 추출 최종 결과]")
        print(json.dumps(parsed_json, indent=2, ensure_ascii=False))
        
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

if __name__ == "__main__":
    print("=====================================================")
    print("Phase 3: 로컬 VLM (Vision Language Model) 데이터 파이프라인")
    print("=====================================================")
    extract_menu_via_vlm(SAMPLE_IMAGE)
