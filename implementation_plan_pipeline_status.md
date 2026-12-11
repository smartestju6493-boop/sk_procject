# Phase 5: Client App Architecture & Async API Integration

제안해주신 프론트엔드/백엔드 아키텍처 설계와 리스크 관리 방안(OOM 방지, 비동기 로딩)은 성능과 UX 측면에서 매우 완벽한 접근입니다! 🚀

## User Review Required
> [!IMPORTANT]
> 설계하신 내용을 바탕으로 백엔드 API와 클라이언트 개발을 본격적으로 시작하겠습니다. 
> 클라이언트 개발의 경우, 빠른 로컬 테스트와 화면 확인을 위해 **React + Vite (모바일 사이즈 PWA 형태)** 기반으로 시작하고자 하는데 괜찮으실까요? (만약 실제 디바이스 빌드가 바로 필요하시다면 `React Native (Expo)`로 맞추어 설정하겠습니다. 편하신 스택을 하나만 골라주세요!)

---

## Proposed Changes

### 1. 백엔드 (FastAPI) 비동기화 및 공간 쿼리 확장
동기식 로딩 이탈 리스크와 대규모 마커 클러스터링 리스크를 해결하기 위해 [api_server.py](file:///c:/sk_procject/poi_pipeline_poc/api_server.py)를 대폭 확장합니다.
#### [MODIFY] [api_server.py](file:///c:/sk_procject/poi_pipeline_poc/api_server.py)
- **비동기 제보 엔드포인트 (`POST /api/extract`)**: 
  - FastAPI의 `BackgroundTasks`를 이용하여 이미지 저장 후 바로 HTTP 202 (Accepted)와 `task_id`를 클라이언트에 반환합니다.
  - OCR + LLM 파싱은 백그라운드 태스크로 실행되며, 완료 시 상태를 `completed`로 메모리나 임시 DB(Redis/SQLite/PostgreSQL 등)에 기록합니다.
- **폴링 엔드포인트 (`GET /api/tasks/{task_id}`)**:
  - 클라이언트가 주기적으로 또는 메인 화면에서 태스크의 처리 상태(pending, processing, completed, error)를 조회할 수 있게 엽니다.
- **지도 BBox 검색 엔드포인트 (`GET /api/pois`)**:
  - 쿼리 파라미터로 `sw_lat, sw_lng, ne_lat, ne_lng` (남서, 북동 좌표)를 받습니다.
  - PostgreSQL + PostGIS의 `ST_MakeEnvelope` 함수를 사용하여 화면 Bounding Box 안에 존재하는 `poi_enriched` + `poi_baseline` 정보만 필터링하여 응답 배열 수를 조절(OOM 방지)합니다.

### 2. 프론트엔드 (React / Zustand / Axios / KakaoMap)
#### [NEW] `client_app/` (새로운 프론트엔드 디렉터리)
- **지도 화면 컴포넌트**: `react-kakao-maps-sdk`를 사용해 지도를 띄우고, `onBoundsChanged` 등 카메라 이동 이벤트 발생 시 상태 관리(Zustand)를 통해 BBox를 갱신하여 백엔드 `/api/pois`를 호출합니다.
- **하단 제보하기 버텀시트/모달**: 카메라나 갤러리 엑세스를 통해 이미지를 선택하고, Axios Multipart/form-data로 `/api/extract`에 전송합니다.
- **비동기 토스트 알림 로직**: "제보 완료! AI가 분석 중입니다"를 띄우고 즉시 메인 화면 BBox 쿼리 상태로 돌리되, Zustand 내에서 `task_id` 목록을 순회(Polling)하며 백그라운드로 처리 완료 시 화면 하단에 완료 알림을 렌더링합니다.

---

## Verification Plan

### Automated Tests
- `/api/extract` 호출 시 백그라운드 태스크가 트리거되고 즉시 응답을 받는지 테스트 (`pytest` 비동기 테스트)
- `GET /api/pois?sw_lat=...&sw_lng=...` 호출이 PostGIS를 통해 잘라진 좌표 데이터를 리턴하는지 BBox 연산 쿼리 확인

### Manual Verification
- 클라이언트 웹뷰를 띄워 카카오 지도를 드래그할 때마다 POI 마커가 네트워크(Network Tab) 탭에서 효율적으로 필터링/로드 되는지 확인.
- 사진 업로드 후 50초 렉 없이 지도가 정상적으로 움직이는지(Main Thread 블로킹 없음) UX 체감.

---

# Phase 6: Data Validation Guardrails

## User Review Required
> [!IMPORTANT]
> **신뢰도 점수(Confidence Score) 기반 데이터 오염 방지 아키텍처**를 구현합니다.
> 현재 설정한 임계치(Threshold)는 **60점**입니다. 60점 미만의 신뢰성을 가지거나 카테고리/상호명과 무관한 파일이 업로드되면 DB 업데이트를 거부합니다. 정책이 괜찮으신지 확인해주세요!

## Proposed Changes

### 1. LLM 검증 로직 고도화
#### [MODIFY] [local_ocr_llm_agent.py](file:///c:/sk_procject/poi_pipeline_poc/local_ocr_llm_agent.py)
- [structure_data_with_llm](file:///c:/sk_procject/poi_pipeline_poc/local_ocr_llm_agent.py#54-114) 함수가 `shop_name`과 `category`를 인자로 받습니다.
- 출력 시스템 프롬프트에 `confidence_score` (0~100)와 `is_valid` 항목을 추가하고, 상호/카테고리와 매칭하여 유효하지 않을 경우 데이터를 무시하도록 LLM에 지시합니다.

### 2. 백엔드 분기 처리 고도화
#### [MODIFY] [api_server.py](file:///c:/sk_procject/poi_pipeline_poc/api_server.py)
- `POST /api/extract` 엔드포인트에서 `shop_name` 과 `category` 쿼리 파라미터를 추가로 수신하여 백그라운드 태스크로 넘깁니다.
- 파싱된 JSON 객체의 `is_valid` 가 `false`이거나 `confidence_score < 60`일 경우, `poi_enriched` 테이블 접근을 셧다운(Block) 하고 태스크 상태를 `error` 로 반환합니다.

### 3. 클라이언트 컨텍스트 전송
#### [MODIFY] [client_app/src/App.jsx](file:///c:/sk_procject/poi_pipeline_poc/client_app/src/App.jsx)
- 사진 업로드 시 `selectedPoi.name`과 `selectedPoi.category`를 `/api/extract` URL 파라미터에 실어 보냅니다.
- 서버가 거절 시(error) 반환하는 `reason` 필드를 사용자에게 Toast UI로 보여주어 "유효하지 않은 메뉴판 이미지입니다"라는 사실을 인지시킵니다.
