import os
import json
import time
from pathlib import Path

# Import agents
import local_ocr_llm_agent
import local_vlm_agent

TEST_IMAGES_DIR = "test_images"
OUTPUT_FILE = "evaluation_results.json"

def run_evaluation():
    print("=====================================================")
    print("🚀 POI 파이프라인 성능 평가 (OCR+LLM vs VLM)")
    print("=====================================================")
    
    if not os.path.exists(TEST_IMAGES_DIR):
        print(f"[!] '{TEST_IMAGES_DIR}' 디렉터리가 없습니다.")
        return

    images = [f for f in os.listdir(TEST_IMAGES_DIR) if f.lower().endswith(('.jpg', '.jpeg', '.png', '.jfif', '.bmp'))]
    if not images:
        print(f"[!] '{TEST_IMAGES_DIR}' 내에 테스트할 이미지가 없습니다.")
        return

    results = []

    for img_name in images:
        img_path = os.path.join(TEST_IMAGES_DIR, img_name)
        print(f"\n\n▶ 평가 시작: {img_name}")
        
        item_result = {
            "image": img_name,
            "ocr_llm": {},
            "vlm": {}
        }
        
        # 1. OCR + LLM Pipeline
        print("\n--- [1] OCR + Qwen2.5 (Text-only) 파이프라인 ---")
        start_time = time.time()
        ocr_result_text = local_ocr_llm_agent.extract_text_with_ocr(img_path)
        
        parsed_ocr_llm = None
        if ocr_result_text and ocr_result_text.strip():
            parsed_ocr_llm = local_ocr_llm_agent.structure_data_with_llm(ocr_result_text)
        
        ocr_llm_time = time.time() - start_time
        
        item_result["ocr_llm"] = {
            "parsed_json": parsed_ocr_llm,
            "time_seconds": round(ocr_llm_time, 2)
        }
        
        # 2. VLM Pipeline
        print(f"\n--- [2] Qwen2.5-VL (Vision) 파이프라인 ---")
        start_time = time.time()
        parsed_vlm = local_vlm_agent.extract_menu_via_vlm(img_path)
        
        vlm_time = time.time() - start_time
        
        item_result["vlm"] = {
            "parsed_json": parsed_vlm,
            "time_seconds": round(vlm_time, 2)
        }
        
        results.append(item_result)
        
        print(f"\n✅ {img_name} 완료 (OCR+LLM: {ocr_llm_time:.2f}s, VLM: {vlm_time:.2f}s)")

    # Save results
    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
        
    print(f"\n🎉 전체 평가 완료! 결과가 '{OUTPUT_FILE}'에 저장되었습니다.")

if __name__ == "__main__":
    run_evaluation()
