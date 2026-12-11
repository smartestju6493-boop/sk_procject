# 메뉴렌즈 (Phase 7) — 리뷰 사진으로 메뉴판 자동 정리

지도 앱에 메뉴·가격이 없거나 오래된 가게를 대상으로, **블로그·리뷰에 올라온 메뉴판 사진을 찾아 OCR로 읽고
여러 장을 하나의 메뉴판으로 합쳐** 지도 위에 보여주는 보조 프로그램입니다.

## 전체 흐름

```
[카카오 장소검색으로 가게 선택] → POST /api/pois (가게 등록)
        │
        ├─ "리뷰 사진에서 메뉴 찾기" → POST /api/pois/{id}/collect
        │     네이버 이미지 검색 API ("속초 만석닭강정 메뉴판" 등 3개 검색어)
        │     → 출처 글 제목과 상호명 일치도 80점 이상, 450px 이상 사진만 남김
        │     → 사진 URL 에서 업로드 날짜 복원 (블로그 사진 주소에 날짜가 들어 있음) → 최신순 6장
        │
        ├─ "사진 올리기" (사용자가 직접 찍은 사진) → POST /api/extract
        │
        ▼
 사진별 분석 (단일 작업 큐 — GPU 메모리 초과 방지)
   PaddleOCR(싱글톤) → 글자를 '행' 단위로 재조립 ("물회 | 15,000")
   → 가격 숫자가 거의 없으면 메뉴판 아님 처리 (LLM 호출 생략)
   → Qwen2.5 로 JSON 구조화 (섹션 / 사이즈별 가격 / 시가 / 오타 교정)
   → 정제(쓰레기 항목 제거, "1만5천" 같은 가격 → 15000) + 신뢰도 60점 가드레일
   → menu_images 테이블에 사진 1장 = 1행 저장
        ▼
 여러 장 병합 (menu_aggregator.py)
   같은 메뉴 묶기: 자모 분해 후 유사도 88 이상 ("찌개" / "찌게" OCR 오타 흡수)
   대표 가격 = 가장 최근 사진의 가격, 사진마다 다르면 '가격 변동' + 이력 표시
        ▼
 poi_enriched.llm_parsed_menu (v2 형식) → 지도 핀에 최저가, 하단 시트에 정리된 메뉴판
```

## 바뀐 파일 (poi_pipeline_poc/)

| 파일 | 내용 |
| --- | --- |
| `menu_photo_collector.py` | **신규** 네이버 이미지 검색으로 메뉴판 사진 후보 수집, 날짜 추정, 안전한 다운로드(8MB/이미지 타입 제한) |
| `menu_aggregator.py` | **신규** 가격 파싱·항목 정제·여러 장 병합 (DB/OCR 의존 없음, 단위 테스트 포함) |
| `menu_pipeline.py` | **신규** 수집 → 분석 → 저장 → 병합 오케스트레이션 |
| `db.py`, `schema_v2.sql` | **신규** DB 계층, `menu_images` 테이블 및 `poi_baseline` 컬럼(전화/링크) 추가 — 서버 시작 시 자동 적용, 기존 데이터 유지 |
| `jobs.py` | **신규** 1개씩 처리하는 작업 큐 + 진행률 |
| `config.py` | **신규** 환경변수 설정 (DB, Ollama, 네이버 키, 임계치) |
| `local_ocr_llm_agent.py` | PaddleOCR 싱글톤, 한글 경로·webp 지원, 행 재조립, 메뉴판 사전 필터, 새 프롬프트, `analyze_image()` |
| `api_server.py` | v3: `/api/health`, `POST /api/pois`, `GET /api/pois/{id}`, `POST /api/pois/{id}/collect` 추가. `/api/extract`, `/api/tasks`, `/api/pois`(BBox) 는 기존 호환 |
| `batch_processor.py` | 새 엔진 사용 (`python batch_processor.py 폴더 출력.jsonl`) |
| `tests/` | 단위 테스트 18개 + PostGIS 통합 테스트 2개 |
| `client_app/src/*` | 가게 검색, 지도 핀(최저가 표시), 섹션별 메뉴판, 가격 변동 이력, 사진 출처 탭, 정보 신선도, 진행률, 토스트 |

### 기존 코드에서 고친 버그
- 지도를 움직여도 마커가 다시 조회되지 않던 문제 (`onBoundsChanged` 가 같은 map 객체를 set → 재렌더링 없음) → `onIdle` + 디바운스로 교체
- 분석 완료 알림의 `data.result.source_file` 이 항상 undefined 였던 문제
- 요청마다 PaddleOCR 모델을 새로 로딩하던 문제 (사진당 수 초~수십 초 낭비)
- 한글 파일명 업로드 시 `cv2.imread` 실패 (Windows) 문제
- 마커마다 정보창이 항상 열려 지도가 가려지던 문제
- 새 사진이 기존 메뉴를 통째로 덮어쓰던 문제 → 사진별 저장 후 병합

## 실행 방법 (Windows)

```powershell
cd C:\sk_procject\poi_pipeline_poc
docker compose up -d                 # PostGIS (5433)
ollama serve                         # 다른 창에서, 모델: ollama pull qwen2.5:7b
pip install -r requirements.txt      # fastapi, python-multipart 등 추가됨
python api_server.py                 # http://127.0.0.1:8000/docs

cd client_app
npm install
npm run dev                          # http://localhost:5173
```

- `.env` 의 `NAVER_CLIENT_ID / NAVER_CLIENT_SECRET` 이 있어야 리뷰 사진 자동 수집이 동작합니다.
  네이버 개발자센터 애플리케이션에 **'검색' API 사용 설정**이 되어 있는지 확인하세요.
- 카카오 키는 `client_app/.env` 의 `VITE_KAKAO_APP_KEY` 로 바꿀 수 있습니다 (없으면 기존 키 사용).
- 테스트: `pytest tests` (통합 테스트는 DB 가 떠 있을 때만 실행)

## 데이터 출처 정책 메모
- 구글/네이버/카카오 **지도 앱의 리뷰 사진은 공식 API가 없고, 페이지를 긁는 방식은 각 서비스 약관 위반 소지**가 있어 사용하지 않았습니다.
- 대신 공식 **네이버 검색 API(이미지)** 로 블로그·카페 리뷰의 메뉴판 사진을 찾고, 원본 사진은 저장하지 않고
  **추출한 메뉴 데이터 + 원본 링크(출처)** 만 보관합니다. 사진 출처 탭에서 원문으로 이동할 수 있습니다.
- 구글 Places API(New)의 사진 기능도 공식 경로이지만, 약관상 콘텐츠 저장/가공 제한이 있어 도입 전 검토가 필요합니다.

## 다음 단계 제안
1. 실제 가게 10~20곳으로 수집 정확도 측정 (사진 날짜 복원률, 오매칭률, 메뉴 정확도)
2. 네이버 블로그 검색 API의 글 작성일·본문 요약에서 "짬뽕 9,000원" 같은 텍스트 가격도 보조 근거로 활용
3. 작업 상태를 메모리 대신 DB/Redis 에 저장 (서버 재시작 시 진행 중 작업 유실 방지)
4. 오래된 메뉴판(18개월+) 가게를 주기적으로 재수집하는 스케줄러 (`next_sync_due` 컬럼 활용)
