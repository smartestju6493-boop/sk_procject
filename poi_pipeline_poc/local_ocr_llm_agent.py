"""
Two-Stage 메뉴판 분석 엔진: PaddleOCR(한국어) → 로컬 LLM(Ollama qwen2.5:7b) JSON 구조화.

v2 변경점
- PaddleOCR 인스턴스를 1회만 생성(싱글톤) → 요청마다 모델 로딩하던 지연 제거
- 파일 경로 대신 이미지 bytes/ndarray 처리 → 한글 파일명(Windows cv2.imread 실패) 문제 해결, webp 지원
- OCR 결과를 '행(row)' 단위로 재조립:  "물회 | 15,000" 처럼 메뉴명-가격이 같은 줄로 LLM 에 전달
- 가격 패턴이 거의 없는 사진은 LLM 호출 전에 걸러냄(메뉴판 아님) → 사진당 수십 초 절약
- 프롬프트: 섹션(식사/안주/음료), 사이즈별 가격(variants), 시가 표기, OCR 오타 교정 규칙 추가
"""
from __future__ import annotations

import json
import os
import sys
import threading

import requests

import config
from menu_aggregator import price_likelihood, sanitize_parsed

if sys.stdout and getattr(sys.stdout, "encoding", None) and sys.stdout.encoding.lower() != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

OLLAMA_URL = config.OLLAMA_URL
MODEL_NAME = config.OLLAMA_MODEL
SAMPLE_IMAGE = "sample_menu.jfif"
MAX_SIDE = 1800  # 너무 큰 사진은 줄여서 OCR 속도 확보

_ocr = None
_ocr_lock = threading.Lock()


def get_ocr():
    """PaddleOCR 싱글톤 (첫 호출 시 모델 로딩)."""
    global _ocr
    if _ocr is None:
        with _ocr_lock:
            if _ocr is None:
                from paddleocr import PaddleOCR

                # enable_mkldnn=False: Windows oneDNN 호환성 이슈 회피 (기존 설정 유지)
                _ocr = PaddleOCR(use_textline_orientation=True, lang="korean", enable_mkldnn=False)
    return _ocr


# ------------------------------------------------------------------ 이미지 로딩
def load_image(source):
    """경로(str) / bytes / ndarray → BGR ndarray. 한글 경로, webp, jfif 지원."""
    import cv2
    import numpy as np

    if isinstance(source, np.ndarray):
        img = source
    else:
        data = source if isinstance(source, (bytes, bytearray)) else np.fromfile(source, dtype=np.uint8).tobytes()
        img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if img is None:  # cv2 가 못 읽는 포맷(heic 등) → Pillow 시도
            from io import BytesIO

            from PIL import Image

            pil = Image.open(BytesIO(bytes(data))).convert("RGB")
            img = cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)
    h, w = img.shape[:2]
    scale = MAX_SIDE / max(h, w)
    if scale < 1:
        img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    return img


def ensure_supported_image(image_path):
    """(하위호환) 예전 코드에서 사용하던 함수. 이제 load_image 가 포맷을 처리한다."""
    return image_path


# ------------------------------------------------------------------ OCR
def group_lines_into_rows(items, row_tol: float = 0.6):
    """
    items: [(text, score, (x1, y1, x2, y2)), ...]
    같은 높이(y 중심)에 있는 텍스트 조각을 한 행으로 묶고 x 순서로 정렬해 "메뉴 | 가격" 문자열로 만든다.
    """
    boxes = [it for it in items if it[0] and it[0].strip()]
    if not boxes:
        return []
    heights = sorted(max(1.0, b[2][3] - b[2][1]) for b in boxes)
    median_h = heights[len(heights) // 2]
    boxes.sort(key=lambda b: (b[2][1] + b[2][3]) / 2)

    rows, current, current_y = [], [], None
    for b in boxes:
        cy = (b[2][1] + b[2][3]) / 2
        if current and abs(cy - current_y) > median_h * row_tol:
            rows.append(current)
            current = []
        current.append(b)
        current_y = cy if len(current) == 1 else (current_y * (len(current) - 1) + cy) / len(current)
    if current:
        rows.append(current)
    return [" | ".join(t[0].strip() for t in sorted(r, key=lambda b: b[2][0])) for r in rows]


def _box_of(res, i):
    for key in ("rec_boxes",):
        boxes = res.get(key)
        if boxes is not None and len(boxes) > i:
            x1, y1, x2, y2 = [float(v) for v in boxes[i][:4]]
            return (x1, y1, x2, y2)
    for key in ("rec_polys", "dt_polys"):
        polys = res.get(key)
        if polys is not None and len(polys) > i:
            xs = [float(p[0]) for p in polys[i]]
            ys = [float(p[1]) for p in polys[i]]
            return (min(xs), min(ys), max(xs), max(ys))
    return (0.0, float(i) * 10, 0.0, float(i) * 10 + 8)


def extract_text_with_ocr(source, min_score: float = 0.5) -> str:
    """이미지(경로/bytes/ndarray)에서 한국어 텍스트를 행 단위로 추출."""
    img = load_image(source)
    ocr = get_ocr()
    with _ocr_lock:  # PaddleOCR 인스턴스는 스레드 안전하지 않음
        results = ocr.predict(img)

    items = []
    for res in results:
        texts = res.get("rec_texts", []) or []
        scores = res.get("rec_scores", []) or []
        for i, (text, score) in enumerate(zip(texts, scores)):
            if score >= min_score:
                items.append((text, float(score), _box_of(res, i)))
    return "\n".join(group_lines_into_rows(items))


def looks_like_menu(ocr_text: str) -> bool:
    """가격처럼 보이는 숫자가 충분히 있는가 (LLM 호출 전 저비용 필터)."""
    return price_likelihood(ocr_text) >= 4


# ------------------------------------------------------------------ LLM
def build_prompt(ocr_text: str, shop_name: str | None = None, category: str | None = None) -> str:
    context_str = ""
    if shop_name or category:
        context_str = f"\n[타겟 상점 컨텍스트]\n- 식당 이름: {shop_name or '알 수 없음'}\n- 카테고리: {category or '알 수 없음'}\n"

    return f"""
당신은 [OCR 추출 텍스트]를 분석해 지정된 JSON 으로만 답하는 '대한민국 식당 메뉴판 정리 에이전트'입니다.
OCR 텍스트는 사진의 한 줄이 한 행이며, 같은 줄의 글자 덩어리는 " | " 로 구분되어 있습니다.
{context_str}
[OCR 추출 텍스트]
{ocr_text}

[규칙]
1. 유효성(is_valid): 메뉴판/가격표가 아니거나(주차 안내, 영수증, 간판만 있는 사진 등) 타겟 상점과 명백히 다른 가게의 메뉴라면
   "is_valid": false, "confidence_score" 는 60 미만, "reason" 에 이유를 적는다.
   상호명이 안 보여도 카테고리에 맞는 메뉴판이면 "is_valid": true, "confidence_score" 60~100.
2. 오타 교정: OCR 오인식(예: "된장피개"→"된장찌개", "공기빕"→"공기밥")은 음식 문맥에 맞게 표준어로 고친다.
   읽을 수 없는 조각이나 숫자뿐인 조각은 메뉴로 만들지 않는다.
3. 메뉴(menu): 각 항목은 {{"section", "name", "price", "variants", "note"}}.
   - section: 메뉴판의 구분 제목(예: "식사", "안주", "음료", "주류"). 없으면 null.
   - price: 순수 정수(원). "15,000"→15000, "1만5천"→15000. 메뉴판이 천원 단위를 생략해 "15" 로 썼다면 15000.
   - variants: 소/중/대, 1인/2인, 반마리/한마리 등 크기별 가격이 있으면 [{{"label": "중", "price": 18000}}], 없으면 [].
   - "싯가/시가/변동" 이면 price 는 null, note 에 "시가".
4. 영업시간(hours): "HH:MM - HH:MM" 형식, 없으면 null. 휴무일(closed_days): 있으면 문자열, 없으면 null.
5. 마크다운 없이 JSON 객체만 출력한다.

[출력 예시]
{{
  "is_valid": true,
  "confidence_score": 92,
  "reason": null,
  "hours": "11:00 - 21:00",
  "closed_days": "매주 화요일",
  "menu": [
    {{"section": "식사", "name": "물회", "price": 15000, "variants": [], "note": null}},
    {{"section": "식사", "name": "닭강정", "price": 18000, "variants": [{{"label": "중", "price": 18000}}, {{"label": "대", "price": 25000}}], "note": null}},
    {{"section": "회", "name": "모듬회", "price": null, "variants": [], "note": "시가"}}
  ]
}}
"""


def structure_data_with_llm(ocr_text, shop_name=None, category=None, raw: bool = False):
    """OCR 텍스트를 로컬 LLM 으로 구조화. 기본은 정제(sanitize)까지 끝낸 dict 반환, 실패 시 None."""
    payload = {
        "model": MODEL_NAME,
        "prompt": build_prompt(ocr_text, shop_name, category),
        "stream": False,
        "format": "json",
        "options": {"temperature": 0.1},
    }
    result_content = ""
    try:
        response = requests.post(OLLAMA_URL, json=payload, timeout=config.OLLAMA_TIMEOUT)
        response.raise_for_status()
        result_content = response.json().get("response", "")
        clean_content = result_content.strip().strip("`")
        if clean_content.startswith("json"):
            clean_content = clean_content[4:]
        parsed = json.loads(clean_content)
        return parsed if raw else sanitize_parsed(parsed)
    except requests.exceptions.ConnectionError:
        print("[!] 연결 에러: Ollama 가 실행 중인지 확인하세요 (ollama serve).")
    except json.JSONDecodeError as e:
        print(f"[!] JSON 파싱 에러: {e}\n원시 응답값: {result_content[:500]}")
    except Exception as e:
        print(f"[!] LLM 처리 실패: {e}")
    return None


def analyze_image(source, shop_name=None, category=None) -> dict:
    """
    사진 1장 전체 분석. 반환:
    {"status": "parsed"|"not_menu"|"rejected"|"error", "ocr_text", "parsed", "confidence", "reason"}
    """
    try:
        ocr_text = extract_text_with_ocr(source)
    except Exception as e:
        return {"status": "error", "ocr_text": None, "parsed": None, "confidence": 0, "reason": f"OCR 실패: {e}"}

    if not ocr_text.strip():
        return {"status": "not_menu", "ocr_text": "", "parsed": None, "confidence": 0, "reason": "글자를 찾지 못했습니다."}
    if not looks_like_menu(ocr_text):
        return {"status": "not_menu", "ocr_text": ocr_text, "parsed": None, "confidence": 0, "reason": "가격 정보가 거의 없어 메뉴판이 아닌 것으로 판단했습니다."}

    parsed = structure_data_with_llm(ocr_text, shop_name, category)
    if parsed is None:
        return {"status": "error", "ocr_text": ocr_text, "parsed": None, "confidence": 0, "reason": "LLM 이 JSON 을 만들지 못했습니다 (Ollama 상태 확인)."}

    conf = parsed["confidence_score"]
    if not parsed["is_valid"] or conf < config.CONFIDENCE_THRESHOLD:
        return {
            "status": "rejected",
            "ocr_text": ocr_text,
            "parsed": parsed,
            "confidence": conf,
            "reason": parsed.get("reason") or f"해당 상점의 메뉴판이 아닐 확률이 높습니다. (신뢰도 {conf}점)",
        }
    if not parsed["menu"]:
        return {"status": "not_menu", "ocr_text": ocr_text, "parsed": parsed, "confidence": conf, "reason": "메뉴 항목을 찾지 못했습니다."}
    return {"status": "parsed", "ocr_text": ocr_text, "parsed": parsed, "confidence": conf, "reason": None}


if __name__ == "__main__":
    print("=====================================================")
    print(">> Two-Stage OCR+LLM Pipeline v2 (PaddleOCR + Qwen2.5)")
    print("=====================================================")
    path = sys.argv[1] if len(sys.argv) > 1 else SAMPLE_IMAGE
    if not os.path.exists(path):
        print(f"[!] 에러: '{path}' 파일을 찾을 수 없습니다.")
    else:
        result = analyze_image(path)
        print(f"\n--- OCR (행 단위) ---\n{result['ocr_text']}\n")
        print(json.dumps(result, ensure_ascii=False, indent=2))
