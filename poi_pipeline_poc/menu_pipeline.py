"""
가게 1곳의 메뉴 정리 파이프라인.

  [네이버 이미지 검색으로 리뷰/블로그 메뉴판 사진 수집] ┐
  [사용자가 직접 올린 메뉴판 사진]                      ├→ 사진별 OCR+LLM 분석 → menu_images 저장
                                                        ┘          ↓
                                         여러 장 병합(menu_aggregator) → poi_enriched.llm_parsed_menu
"""
from __future__ import annotations

import hashlib
import os
from datetime import date

import config
import db
import local_ocr_llm_agent as agent
import menu_photo_collector as collector
from menu_aggregator import aggregate_menus, sanitize_parsed


def reaggregate(poi_id: str) -> dict | None:
    recs = db.parsed_records(poi_id)
    if not recs:
        return None
    for r in recs:
        r["parsed"] = sanitize_parsed(r["parsed"])
    agg = aggregate_menus(recs)
    db.save_aggregate(poi_id, agg)
    return agg


def _summary(results: list[dict], agg: dict | None) -> dict:
    counts: dict[str, int] = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    return {
        "analyzed": len(results),
        "counts": counts,
        "menu_items": len(agg["menu"]) if agg else 0,
        "last_photo_date": agg.get("last_photo_date") if agg else None,
    }


def collect_and_process(poi_id: str, max_images: int | None = None, progress=lambda *a, **k: None) -> dict:
    """리뷰/블로그 메뉴판 사진을 찾아 분석하고 메뉴판을 갱신한다 (작업 큐에서 실행)."""
    poi = db.get_poi(poi_id)
    if not poi:
        return {"error": f"POI {poi_id} 를 찾을 수 없습니다."}
    if not config.naver_keys_ready():
        return {"error": "네이버 검색 API 키(.env 의 NAVER_CLIENT_ID/SECRET)가 없어 사진을 수집할 수 없습니다."}

    max_images = max_images or config.COLLECT_MAX_IMAGES
    progress(0, 0, "리뷰·블로그에서 메뉴판 사진 찾는 중")
    candidates = collector.find_menu_photo_candidates(poi["name"], poi.get("address"), limit=max_images * 3)

    known = db.known_image_hashes(poi_id)
    todo = [c for c in candidates if c.url_hash not in known][:max_images]
    if not todo:
        agg = reaggregate(poi_id)
        return {**_summary([], agg), "message": "새로 분석할 메뉴판 사진이 없습니다.", "candidates": len(candidates)}

    results = []
    for i, cand in enumerate(todo, start=1):
        progress(i - 1, len(todo), f"사진 {i}/{len(todo)} 분석 중")
        info = {
            "source": cand.source,
            "image_url": cand.image_url,
            "thumbnail_url": cand.thumbnail_url,
            "source_title": cand.source_title,
            "image_hash": cand.url_hash,
            "photo_date": cand.photo_date,
        }
        data = collector.download_image(cand)
        if not data:
            result = {"status": "error", "reason": "이미지를 내려받지 못했습니다.", "confidence": 0}
        else:
            result = agent.analyze_image(data, poi["name"], poi.get("category"))
        db.save_menu_image(poi_id, info, result)
        results.append(result)

    progress(len(todo), len(todo), "메뉴판 정리 중")
    agg = reaggregate(poi_id)
    return {**_summary(results, agg), "candidates": len(candidates)}


def process_upload(poi_id: str, image_bytes: bytes, filename: str, shop_name=None, category=None, progress=lambda *a, **k: None) -> dict:
    """사용자가 올린 사진 1장 분석 → 저장 → 병합."""
    progress(0, 1, "사진 분석 중")
    poi = db.get_poi(poi_id) if poi_id else None
    shop_name = shop_name or (poi or {}).get("name")
    category = category or (poi or {}).get("category")

    result = agent.analyze_image(image_bytes, shop_name, category)
    if poi:
        digest = hashlib.sha1(image_bytes).hexdigest()
        thumb_url = _save_thumbnail(poi_id, digest, image_bytes)
        db.save_menu_image(
            poi_id,
            {
                "source": "user_upload",
                "image_url": thumb_url,
                "thumbnail_url": thumb_url,
                "source_title": f"사용자 제보 ({filename})",
                "image_hash": digest,
                "photo_date": date.today(),
            },
            result,
        )
    progress(1, 1, "메뉴판 정리 중")
    agg = reaggregate(poi_id) if poi and result["status"] == "parsed" else None

    if result["status"] != "parsed":
        return {"error": f"데이터 검증 반려: {result.get('reason')}", "status": result["status"], "source_file": filename}
    out = {"source_file": filename, "image_items": len(result["parsed"]["menu"]), **_summary([result], agg)}
    if not poi:  # 가게 지정 없이 올린 경우: 분석 결과만 돌려줌
        out["parsed"] = result["parsed"]
    return out


def _save_thumbnail(poi_id: str, digest: str, image_bytes: bytes) -> str | None:
    """사용자 제보 사진은 작은 썸네일만 남겨 출처 갤러리에 보여준다."""
    try:
        import cv2

        img = agent.load_image(image_bytes)
        h, w = img.shape[:2]
        scale = 480 / max(h, w)
        if scale < 1:
            img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
        safe_poi = "".join(ch for ch in poi_id if ch.isalnum() or ch in "-_")
        folder = os.path.join(config.UPLOAD_DIR, safe_poi)
        os.makedirs(folder, exist_ok=True)
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if not ok:
            return None
        with open(os.path.join(folder, f"{digest[:16]}.jpg"), "wb") as f:
            f.write(buf.tobytes())
        return f"/uploads/{safe_poi}/{digest[:16]}.jpg"
    except Exception as e:  # noqa: BLE001
        print(f"[!] 썸네일 저장 실패: {e}")
        return None
