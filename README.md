# 메뉴렌즈 (sk_procject)

지도 앱에 메뉴·가격 정보가 없거나 오래된 식당을 대상으로, **블로그·리뷰에 올라온 메뉴판 사진을 OCR로 읽어
여러 장을 하나의 최신 메뉴판으로 정리해 지도 위에 보여주는** 보조 프로그램입니다.

| 폴더 | 내용 |
| --- | --- |
| `poi_pipeline_poc/` | 로컬 버전: FastAPI 백엔드 + PaddleOCR·Ollama(qwen2.5) 분석 + PostGIS + React/카카오맵 클라이언트 |
| `poi_pipeline_poc/client_app/` | 지도 앱 (React + Vite) |
| `menulens_artifact/` | 브라우저만으로 쓰는 Claude 아티팩트 버전 (사진 업로드 → AI 판독 → 메뉴판 병합) |

구조와 실행 방법은 [`walkthrough_menulens.md`](walkthrough_menulens.md) 를 보세요.

## 빠른 실행

```powershell
cd poi_pipeline_poc
copy .env.example .env          # 네이버 검색 API 키 입력
docker compose up -d            # PostGIS
ollama pull qwen2.5:7b
pip install -r requirements.txt
python api_server.py            # http://127.0.0.1:8000/docs

cd client_app
npm install
npm run dev                     # http://localhost:5173
```

테스트: `cd poi_pipeline_poc && pytest tests`
