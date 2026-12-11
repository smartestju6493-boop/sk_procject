# POI Data Extraction Pipeline (POC) 🚀

지역 상가 이미지(노포 메뉴판, 손글씨 안내문 등)에서 비정형 텍스트를 추출하고, 이를 정형화된 JSON 형태의 DB 데이터로 가공하기 위한 **Two-Stage OCR + LLM 파이프라인 POC**의 모든 개발 단계를 성공적으로 완료했습니다.

## 🎯 주요 달성 목표 (Accomplishments)

### 1. 품질 평가 및 엔진 확정 (Evaluation)
- **OCR + LLM 엔진:** `PaddleOCR v3.4(로컬)`와 `Qwen2.5:7b(텍스트 모델)`를 결합. 오타 교정이 가능하며 안정적인 작동 확인.
- **VLM 단일 엔진:** `Qwen2.5-VL` 등 비전 모델은 로컬 랩탑 환경의 제한된 VRAM(약 8~12GB)으로 인해 지속적인 `OOM(Out Of Memory)` 에러(코드 500)가 발생하여 프로덕션 부적합 판정을 내림.
- **결론:** 메모리 안정성과 한글 오타("된장피개" -> "된장찌개") 교정 능력이 우수한 **Two-Stage (OCR+LLM) 엔진**으로 파이프라인 확정.
  * 📎 [evaluation_report.md](file:///C:/Users/smart/.gemini/antigravity/brain/d08e125a-30b1-46e9-9b74-21daa5302f9a/evaluation_report.md)

### 2. 배치 병렬 처리 (Batch Processing)
단일 이미지 하드코딩 처리 로직을 벗어나, `test_images/` 등의 폴더를 순회하며 대량의 이미지를 일괄 처리하는 스크립트를 구현했습니다.
- [batch_processor.py](file:///c:/sk_procject/poi_pipeline_poc/batch_processor.py)
- PaddleOCR 모듈의 인스턴스를 하나만 생성하여 리소스 누수(Memory Leak) 없이 여러 이미지를 안전하게 스캔.
- 결과물은 중간 중단 시에도 복구가 쉬운 **JSON Lines (.jsonl)** 형태로 누적 저장.

### 3. 데이터베이스 적재 (PostgreSQL + PostGIS)
Docker 기반 PostgreSQL 15 데이터베이스의 `poi_enriched` 테이블에, LLM이 파싱한 최신 JSON 데이터를 Upsert(Insert/Update) 하는 파이프라인.
- [load_enriched_data.py](file:///c:/sk_procject/poi_pipeline_poc/load_enriched_data.py)
- SQLAlchemy의 [text()](file:///c:/sk_procject/poi_pipeline_poc/batch_processor.py#32-45) 함수에서 PostgreSQL의 `::jsonb` 캐스팅 문법 충돌(`f405` ProgrammingError) 문제를 표준 SQL `CAST(:param AS jsonb)` 형태로 우회하여 100% 문법 정합성 달성 완료.

### 4. REST API 서버 연동 (FastAPI)
최종 클라이언트 애플리케이션(모바일 앱이나 웹)에서 사진을 올려 언제든 데이터를 파싱해갈 수 있도록 FastAPI 백엔드를 완성했습니다.
- [api_server.py](file:///c:/sk_procject/poi_pipeline_poc/api_server.py)
- `POST /extract` 엔드포인트 지원
- 멀티파트 이미지 업로드시 로컬 임시파일 전송 ➔ 텍스트 추출 ➔ 삭제 로직 기반의 안전한 메모리 운용

---

## 💡 개발 스택 (Tech Stack)
- **AI / ML:** PaddleOCR (v3.4, mkldnn disabled for compatibility), Ollama (qwen2.5:7b)
- **Backend / DB:** Python 3, FastAPI, Uvicorn, PostgreSQL 15, SQLAlchemy, PostGIS

## ✅ 검증 결과 (Validation)
1. DB Insert: `[INFO] 총 2건의 데이터가 poi_enriched 테이블에 적재되었습니다.` 정상 완료
2. API 통신 테스트 ([test_api.py](file:///c:/sk_procject/poi_pipeline_poc/test_api.py)): HTTP Status 200 OK 수신 및 파싱 완료 JSON 객체 정상 반환 확인
