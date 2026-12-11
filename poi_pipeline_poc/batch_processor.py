"""
폴더 안의 메뉴판 사진을 일괄 분석해 JSONL 로 저장 (v2 엔진 사용).
    python batch_processor.py [이미지폴더] [출력.jsonl]
파일명이 '<poi_id>__아무이름.jpg' 형태면 poi_id 를 함께 기록한다 (load_enriched_data.py 매핑용).
"""
import glob
import json
import os
import sys

import local_ocr_llm_agent as agent

INPUT_DIR = sys.argv[1] if len(sys.argv) > 1 else "./test_images"
OUTPUT_FILE = sys.argv[2] if len(sys.argv) > 2 else "poi_enriched_batch.jsonl"
EXTS = ("*.jpg", "*.jpeg", "*.png", "*.webp", "*.bmp", "*.jfif", "*.JPG", "*.JPEG", "*.PNG")

if __name__ == "__main__":
    if not os.path.isdir(INPUT_DIR):
        os.makedirs(INPUT_DIR)
        print(f"[!] '{INPUT_DIR}' 폴더를 만들었습니다. 메뉴판 사진을 넣고 다시 실행하세요.")
        sys.exit(0)

    files = sorted({p for ext in EXTS for p in glob.glob(os.path.join(INPUT_DIR, ext))})
    print(f"[*] 총 {len(files)}개 이미지 처리 (PaddleOCR 는 1회만 로딩됩니다)")
    with open(OUTPUT_FILE, "a", encoding="utf-8") as f:
        for i, path in enumerate(files, 1):
            name = os.path.basename(path)
            print(f"\n>> [{i}/{len(files)}] {name}")
            result = agent.analyze_image(path)
            print(f"   - 상태: {result['status']} {result.get('reason') or ''}")
            if result["status"] != "parsed":
                continue
            record = {"source_file": name, **{k: result["parsed"][k] for k in ("hours", "closed_days", "menu")}}
            if "__" in name:
                record["poi_id"] = name.split("__", 1)[0]
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"\n[*] 완료 → {OUTPUT_FILE}")
