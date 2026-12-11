"""
메뉴 렌즈 API (v3)

지도 앱에 최신 메뉴/가격이 없을 때, 리뷰·블로그에 올라온 메뉴판 사진을 OCR 로 읽어
'정리된 메뉴판'으로 보여주는 지도 보조 서비스의 백엔드.

엔드포인트
- GET  /api/health                       DB / Ollama / 네이버 키 상태
- GET  /api/pois?sw_lat&sw_lng&ne_lat&ne_lng   지도 화면 안의 가게 (최대 500)
- POST /api/pois                         카카오 장소검색 결과를 가게로 등록(upsert)
- GET  /api/pois/{poi_id}                가게 상세 + 정리된 메뉴판 + 사진 출처 목록
- POST /api/pois/{poi_id}/collect        리뷰/블로그 메뉴판 사진 자동 수집·분석 (비동기, task_id 반환)
- POST /api/extract?poi_id=...           사용자가 찍은 메뉴판 사진 업로드 (비동기, 기존 호환)
- GET  /api/tasks/{task_id}              작업 상태 폴링
"""
from __future__ import annotations

import os
from contextlib import asynccontextmanager

import requests
import uvicorn
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import config
import db
import menu_pipeline
from jobs import jobs
from menu_aggregator import aggregate_menus, sanitize_parsed

MAX_UPLOAD_BYTES = 15 * 1024 * 1024


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        db.run_migrations()
        print("[*] DB 스키마 확인 완료 (schema_v2)")
    except Exception as e:  # noqa: BLE001
        print(f"[!] DB 마이그레이션 실패 - docker compose up -d 로 PostGIS 가 떠 있는지 확인하세요: {e}")
    yield


app = FastAPI(title="Menu Lens API", description="리뷰 사진 OCR 기반 메뉴판 정리 지도 보조 API", version="3.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

os.makedirs(config.UPLOAD_DIR, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=config.UPLOAD_DIR), name="uploads")


# ------------------------------------------------------------------ 상태
@app.get("/api/health")
def health():
    status = {"db": False, "ollama": False, "ollama_model": config.OLLAMA_MODEL, "naver_keys": config.naver_keys_ready()}
    try:
        status["db"] = db.ping()
    except Exception as e:  # noqa: BLE001
        status["db_error"] = str(e)[:200]
    try:
        tags = requests.get(config.OLLAMA_URL.replace("/api/generate", "/api/tags"), timeout=3).json()
        names = [m.get("name") for m in tags.get("models", [])]
        status["ollama"] = True
        status["ollama_model_ready"] = any(n and n.startswith(config.OLLAMA_MODEL) for n in names)
    except Exception:  # noqa: BLE001
        pass
    return status


# ------------------------------------------------------------------ 가게
class PoiIn(BaseModel):
    poi_id: str = Field(..., max_length=80)
    name: str = Field(..., max_length=120)
    lat: float
    lng: float
    category: str | None = None
    address: str | None = None
    phone: str | None = None
    place_url: str | None = None
    source: str | None = "kakao"


def _normalize_menu(menu, photo_date=None):
    """v1(사진 1장 결과, 정제 전) 형식이면 화면용 v2 형식으로 변환."""
    if isinstance(menu, dict) and menu.get("version") != 2:
        return aggregate_menus([{"id": None, "photo_date": photo_date, "parsed": sanitize_parsed(menu)}])
    return menu


def _menu_summary(menu: dict | None) -> dict | None:
    menu = _normalize_menu(menu)
    if not menu or not menu.get("menu"):
        return None
    items = menu.get("menu") or []
    return {
        "item_count": len(items),
        "price_range": menu.get("price_range"),
        "last_photo_date": menu.get("last_photo_date"),
        "top_items": [{"name": m.get("name"), "price": m.get("price")} for m in items[:3]],
    }


@app.get("/api/pois")
def get_pois_by_bbox(
    sw_lat: float = Query(...), sw_lng: float = Query(...), ne_lat: float = Query(...), ne_lng: float = Query(...)
):
    """지도 화면(BBox) 안의 가게를 최대 500개까지 (마커용 요약 정보만)."""
    rows = db.pois_in_bbox(sw_lat, sw_lng, ne_lat, ne_lng)
    data = [
        {
            "poi_id": r["poi_id"],
            "name": r["name"],
            "category": r["category"],
            "lat": r["lat"],
            "lng": r["lng"],
            "has_menu": bool(_menu_summary(r.get("menu"))),
            "summary": _menu_summary(r.get("menu")),
        }
        for r in rows
    ]
    return {"status": "success", "count": len(data), "data": data}


@app.post("/api/pois")
def upsert_poi(p: PoiIn):
    db.upsert_poi(p.model_dump())
    return db.get_poi(p.poi_id)


@app.get("/api/pois/{poi_id}")
def get_poi_detail(poi_id: str):
    poi = db.get_poi(poi_id)
    if not poi:
        raise HTTPException(404, "가게를 찾을 수 없습니다.")
    poi["menu"] = _normalize_menu(poi.get("menu"), poi.get("last_llm_sync"))
    poi["sources"] = db.list_sources(poi_id)
    poi["active_tasks"] = [{"task_id": t["task_id"], "kind": t["kind"], "progress": t["progress"]} for t in jobs.active_for(poi_id)]
    return poi


@app.post("/api/pois/{poi_id}/collect")
def collect_menu_photos(poi_id: str, max_images: int = Query(None, ge=1, le=15)):
    """리뷰/블로그의 메뉴판 사진을 찾아 OCR 로 읽고 메뉴판을 갱신 (오래 걸리므로 비동기)."""
    poi = db.get_poi(poi_id)
    if not poi:
        raise HTTPException(404, "가게를 찾을 수 없습니다.")
    if not config.naver_keys_ready():
        raise HTTPException(400, "네이버 검색 API 키가 .env 에 없습니다 (NAVER_CLIENT_ID / NAVER_CLIENT_SECRET).")
    running = [t for t in jobs.active_for(poi_id) if t["kind"] == "collect"]
    if running:
        return JSONResponse(status_code=202, content={"task_id": running[0]["task_id"], "status": running[0]["status"], "message": "이미 수집 중입니다."})
    task_id = jobs.submit("collect", menu_pipeline.collect_and_process, poi_id, max_images, poi_id=poi_id, poi_name=poi["name"])
    return JSONResponse(status_code=202, content={"task_id": task_id, "status": "pending"})


# ------------------------------------------------------------------ 사진 제보 (기존 호환)
@app.post("/api/extract")
async def extract_poi_data_async(
    file: UploadFile = File(...),
    poi_id: str = Query(None, description="분석 결과를 귀속할 가게 POI ID"),
    shop_name: str = Query(None, description="가드레일용 상호명"),
    category: str = Query(None, description="가드레일용 업종"),
):
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "사진이 너무 큽니다 (최대 15MB).")
    if not data:
        raise HTTPException(400, "빈 파일입니다.")
    filename = os.path.basename(file.filename or "upload.jpg")
    task_id = jobs.submit(
        "upload", menu_pipeline.process_upload, poi_id, data, filename, shop_name, category,
        poi_id=poi_id, source_file=filename,
    )
    return JSONResponse(status_code=202, content={"message": "Image processing started", "task_id": task_id, "status": "pending"})


@app.get("/api/tasks/{task_id}")
def get_task_status(task_id: str):
    t = jobs.get(task_id)
    if not t:
        return JSONResponse(status_code=404, content={"error": "Task not found"})
    return t


if __name__ == "__main__":
    print("=====================================================")
    print("🍜 Menu Lens 백엔드 시작 (http://127.0.0.1:8000/docs)")
    print("=====================================================")
    uvicorn.run("api_server:app", host="0.0.0.0", port=8000, reload=False)
