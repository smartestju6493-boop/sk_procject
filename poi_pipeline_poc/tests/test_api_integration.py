"""
API 통합 테스트 (실제 PostGIS 필요, OCR/LLM/네이버 호출은 가짜로 대체).
DB 가 없으면 자동으로 skip 된다.
    DATABASE_URL=postgresql://poi_user:poi_password@127.0.0.1:5433/poi_db pytest tests/test_api_integration.py
"""
import base64
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402

config.NAVER_CLIENT_ID = config.NAVER_CLIENT_ID or "test-id"
config.NAVER_CLIENT_SECRET = config.NAVER_CLIENT_SECRET or "test-secret"

import db  # noqa: E402

try:
    db.ping()
except Exception:  # noqa: BLE001
    pytest.skip("PostGIS 에 연결할 수 없어 통합 테스트를 건너뜁니다.", allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402

import api_server  # noqa: E402
import local_ocr_llm_agent as agent  # noqa: E402
import menu_photo_collector as collector  # noqa: E402
from menu_aggregator import sanitize_parsed  # noqa: E402


def _pstatic(day):
    seg = base64.b64encode(f"{day}_1".encode()).decode().rstrip("=")
    return f"https://postfiles.pstatic.net/{seg}/x/{day}.jpg"


FAKE_RESULTS = {
    "20220301": {"menu": [{"section": "닭강정", "name": "닭강정 중", "price": 17000}, {"name": "새우강정", "price": 20000}]},
    "20240710": {"menu": [{"section": "닭강정", "name": "닭강정 중", "price": 19000}, {"name": "콜라", "price": 2000, "section": "음료"}]},
    "20240101": None,  # 메뉴판 아닌 사진
}


@pytest.fixture()
def client(monkeypatch):
    items = [
        {"title": f"만석닭강정 메뉴판 {d}", "link": _pstatic(d), "thumbnail": _pstatic(d), "sizewidth": "1000", "sizeheight": "1000"}
        for d in FAKE_RESULTS
    ]
    monkeypatch.setattr(collector, "search_naver_images", lambda q, **k: items)
    monkeypatch.setattr(collector, "download_image", lambda cand, **k: cand.image_url.encode())

    def fake_analyze(data, shop_name=None, category=None):
        day = data.decode().rsplit("/", 1)[-1][:8] if isinstance(data, bytes) and data.startswith(b"http") else "upload"
        if day == "upload":
            parsed = sanitize_parsed({"confidence_score": 90, "menu": [{"name": "닭강정 중", "price": 21000, "section": "닭강정"}]})
            return {"status": "parsed", "ocr_text": "닭강정 중 | 21,000", "parsed": parsed, "confidence": 90, "reason": None}
        raw = FAKE_RESULTS[day]
        if raw is None:
            return {"status": "not_menu", "ocr_text": "주차금지", "parsed": None, "confidence": 0, "reason": "가격 정보 없음"}
        parsed = sanitize_parsed({"confidence_score": 88, **raw})
        return {"status": "parsed", "ocr_text": "...", "parsed": parsed, "confidence": 88, "reason": None}

    monkeypatch.setattr(agent, "analyze_image", fake_analyze)
    monkeypatch.setattr(api_server.menu_pipeline, "_save_thumbnail", lambda *a: "/uploads/test/x.jpg")
    with TestClient(api_server.app) as c:
        yield c


def _wait(client, task_id, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        t = client.get(f"/api/tasks/{task_id}").json()
        if t["status"] in ("completed", "error"):
            return t
        time.sleep(0.1)
    raise AssertionError("task timeout")


def test_full_flow(client):
    poi = {"poi_id": "kakao_test_1", "name": "만석닭강정", "lat": 38.2045, "lng": 128.5901,
           "category": "음식점 > 치킨", "address": "강원특별자치도 속초시 중앙로 72"}
    with db.engine.begin() as conn:
        conn.exec_driver_sql("DELETE FROM menu_images WHERE poi_id = 'kakao_test_1'")
        conn.exec_driver_sql("DELETE FROM poi_enriched WHERE poi_id = 'kakao_test_1'")
    assert client.post("/api/pois", json=poi).status_code == 200

    r = client.get("/api/pois", params={"sw_lat": 38.1, "sw_lng": 128.5, "ne_lat": 38.3, "ne_lng": 128.7}).json()
    assert any(p["poi_id"] == "kakao_test_1" for p in r["data"])

    res = client.post("/api/pois/kakao_test_1/collect")
    assert res.status_code == 202
    t = _wait(client, res.json()["task_id"])
    assert t["status"] == "completed", t
    assert t["result"]["counts"] == {"parsed": 2, "not_menu": 1}

    detail = client.get("/api/pois/kakao_test_1").json()
    menu = {m["name"]: m for m in detail["menu"]["menu"]}
    assert menu["닭강정 중"]["price"] == 19000  # 최신(2024-07) 사진 가격
    assert menu["닭강정 중"]["price_changed"] is True
    assert detail["menu"]["last_photo_date"] == "2024-07-10"
    assert len(detail["sources"]) == 3

    # 같은 사진은 다시 분석하지 않는다
    t2 = _wait(client, client.post("/api/pois/kakao_test_1/collect").json()["task_id"])
    assert t2["result"]["analyzed"] == 0

    # 사용자 제보 (오늘 날짜 → 가장 최신 가격으로 반영)
    up = client.post("/api/extract", params={"poi_id": "kakao_test_1"}, files={"file": ("메뉴판.jpg", b"fake-bytes", "image/jpeg")})
    t3 = _wait(client, up.json()["task_id"])
    assert t3["status"] == "completed", t3
    detail = client.get("/api/pois/kakao_test_1").json()
    menu = {m["name"]: m for m in detail["menu"]["menu"]}
    assert menu["닭강정 중"]["price"] == 21000

    bbox = client.get("/api/pois", params={"sw_lat": 38.1, "sw_lng": 128.5, "ne_lat": 38.3, "ne_lng": 128.7}).json()
    mine = next(p for p in bbox["data"] if p["poi_id"] == "kakao_test_1")
    assert mine["has_menu"] and mine["summary"]["item_count"] == 3


def test_legacy_v1_menu_is_still_readable(client):
    detail = client.get("/api/pois/pub_001")
    if detail.status_code == 404:
        pytest.skip("레거시 샘플 데이터 없음")
    menu = detail.json()["menu"]
    assert menu["version"] == 2
    assert all(m["name"] and m["name"] != "25,000" for m in menu["menu"])
