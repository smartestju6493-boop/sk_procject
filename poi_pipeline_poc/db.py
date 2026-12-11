"""PostgreSQL/PostGIS 접근 계층."""
from __future__ import annotations

import json
import os
from datetime import date, datetime

from sqlalchemy import create_engine, text

import config

_url = config.DATABASE_URL
if _url.startswith("postgresql://"):  # SQLAlchemy 2.1+ 는 기본 드라이버가 psycopg3 → requirements 의 psycopg2 명시
    _url = "postgresql+psycopg2://" + _url[len("postgresql://"):]
engine = create_engine(_url, pool_pre_ping=True)

SCHEMA_FILES = ["init_db.sql", "schema_v2.sql"]


def _split_sql(sql: str) -> list[str]:
    lines = [ln for ln in sql.splitlines() if not ln.strip().startswith("--")]
    return [s.strip() for s in "\n".join(lines).split(";") if s.strip()]


def run_migrations() -> None:
    """init_db.sql + schema_v2.sql 을 멱등하게 실행 (이미 있는 테이블/컬럼은 건너뜀)."""
    base = os.path.dirname(os.path.abspath(__file__))
    with engine.begin() as conn:
        for name in SCHEMA_FILES:
            path = os.path.join(base, name)
            if not os.path.exists(path):
                continue
            with open(path, encoding="utf-8") as f:
                for stmt in _split_sql(f.read()):
                    conn.execute(text(stmt))


def _jsonable(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    return v


def _row(r) -> dict:
    return {k: _jsonable(v) for k, v in dict(r._mapping).items()}


# ------------------------------------------------------------------ POI
def upsert_poi(p: dict) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO poi_baseline (poi_id, name, road_address, geom, category, phone, place_url, source)
                VALUES (:poi_id, :name, :address, ST_SetSRID(ST_MakePoint(:lng, :lat), 4326), :category, :phone, :place_url, :source)
                ON CONFLICT (poi_id) DO UPDATE SET
                    name = EXCLUDED.name,
                    road_address = COALESCE(EXCLUDED.road_address, poi_baseline.road_address),
                    geom = EXCLUDED.geom,
                    category = COALESCE(EXCLUDED.category, poi_baseline.category),
                    phone = COALESCE(EXCLUDED.phone, poi_baseline.phone),
                    place_url = COALESCE(EXCLUDED.place_url, poi_baseline.place_url),
                    source = COALESCE(EXCLUDED.source, poi_baseline.source)
                """
            ),
            {
                "poi_id": p["poi_id"],
                "name": p["name"],
                "address": p.get("address"),
                "lng": float(p["lng"]),
                "lat": float(p["lat"]),
                "category": p.get("category"),
                "phone": p.get("phone"),
                "place_url": p.get("place_url"),
                "source": p.get("source"),
            },
        )


def get_poi(poi_id: str) -> dict | None:
    with engine.connect() as conn:
        r = conn.execute(
            text(
                """
                SELECT b.poi_id, b.name, b.category, b.road_address AS address, b.phone, b.place_url,
                       ST_X(b.geom) AS lng, ST_Y(b.geom) AS lat,
                       e.llm_parsed_menu AS menu, e.last_llm_sync
                FROM poi_baseline b
                LEFT JOIN LATERAL (
                    SELECT llm_parsed_menu, last_llm_sync FROM poi_enriched
                    WHERE poi_id = b.poi_id ORDER BY last_llm_sync DESC NULLS LAST LIMIT 1
                ) e ON TRUE
                WHERE b.poi_id = :poi_id
                """
            ),
            {"poi_id": poi_id},
        ).first()
    return _row(r) if r else None


def pois_in_bbox(sw_lat, sw_lng, ne_lat, ne_lng, limit=500) -> list[dict]:
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT b.poi_id, b.name, b.category, ST_X(b.geom) AS lng, ST_Y(b.geom) AS lat,
                       e.llm_parsed_menu AS menu
                FROM poi_baseline b
                LEFT JOIN LATERAL (
                    SELECT llm_parsed_menu FROM poi_enriched
                    WHERE poi_id = b.poi_id ORDER BY last_llm_sync DESC NULLS LAST LIMIT 1
                ) e ON TRUE
                WHERE b.geom && ST_MakeEnvelope(:sw_lng, :sw_lat, :ne_lng, :ne_lat, 4326)
                LIMIT :limit
                """
            ),
            {"sw_lng": sw_lng, "sw_lat": sw_lat, "ne_lng": ne_lng, "ne_lat": ne_lat, "limit": limit},
        ).fetchall()
    return [_row(r) for r in rows]


# ------------------------------------------------------------------ 메뉴 사진
def known_image_hashes(poi_id: str) -> set[str]:
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT image_hash FROM menu_images WHERE poi_id = :p AND status <> 'error'"), {"p": poi_id}
        ).fetchall()
    return {r[0] for r in rows}


def save_menu_image(poi_id: str, info: dict, result: dict) -> int:
    """사진 1장 분석 결과 저장 (같은 사진 재분석 시 덮어씀)."""
    with engine.begin() as conn:
        r = conn.execute(
            text(
                """
                INSERT INTO menu_images (poi_id, source, image_url, thumbnail_url, source_title, image_hash,
                                         photo_date, status, ocr_text, parsed, confidence, reason, processed_at)
                VALUES (:poi_id, :source, :image_url, :thumbnail_url, :source_title, :image_hash,
                        :photo_date, :status, :ocr_text, CAST(:parsed AS jsonb), :confidence, :reason, now())
                ON CONFLICT (poi_id, image_hash) DO UPDATE SET
                    status = EXCLUDED.status, ocr_text = EXCLUDED.ocr_text, parsed = EXCLUDED.parsed,
                    confidence = EXCLUDED.confidence, reason = EXCLUDED.reason,
                    photo_date = COALESCE(EXCLUDED.photo_date, menu_images.photo_date),
                    thumbnail_url = COALESCE(EXCLUDED.thumbnail_url, menu_images.thumbnail_url),
                    processed_at = now()
                RETURNING id
                """
            ),
            {
                "poi_id": poi_id,
                "source": info.get("source", "naver_image"),
                "image_url": info.get("image_url"),
                "thumbnail_url": info.get("thumbnail_url"),
                "source_title": info.get("source_title"),
                "image_hash": info["image_hash"],
                "photo_date": info.get("photo_date"),
                "status": result["status"],
                "ocr_text": result.get("ocr_text"),
                "parsed": json.dumps(result.get("parsed"), ensure_ascii=False) if result.get("parsed") else None,
                "confidence": result.get("confidence"),
                "reason": result.get("reason"),
            },
        )
        return r.scalar_one()


def parsed_records(poi_id: str) -> list[dict]:
    """병합 대상: 분석 성공한 사진 + (있다면) v1 시절 저장된 단일 결과."""
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT id, source, photo_date, COALESCE(photo_date, created_at::date) AS eff_date, confidence, parsed
                FROM menu_images WHERE poi_id = :p AND status = 'parsed' AND parsed IS NOT NULL
                """
            ),
            {"p": poi_id},
        ).fetchall()
        recs = [
            {"id": r.id, "source": r.source, "photo_date": r.photo_date or r.eff_date, "confidence": r.confidence, "parsed": r.parsed}
            for r in rows
        ]
        if not recs:
            legacy = conn.execute(
                text(
                    "SELECT llm_parsed_menu, last_llm_sync FROM poi_enriched WHERE poi_id = :p "
                    "AND llm_parsed_menu IS NOT NULL ORDER BY last_llm_sync DESC NULLS LAST LIMIT 1"
                ),
                {"p": poi_id},
            ).first()
            if legacy and isinstance(legacy[0], dict) and legacy[0].get("version") != 2:
                recs.append({"id": None, "source": "legacy", "photo_date": legacy[1], "confidence": 60, "parsed": legacy[0]})
    return recs


def save_aggregate(poi_id: str, agg: dict) -> None:
    payload = json.dumps(agg, ensure_ascii=False)
    now = datetime.now()
    with engine.begin() as conn:
        res = conn.execute(
            text("UPDATE poi_enriched SET llm_parsed_menu = CAST(:m AS jsonb), last_llm_sync = :now WHERE poi_id = :p"),
            {"m": payload, "now": now, "p": poi_id},
        )
        if res.rowcount == 0:
            conn.execute(
                text("INSERT INTO poi_enriched (poi_id, llm_parsed_menu, last_llm_sync) VALUES (:p, CAST(:m AS jsonb), :now)"),
                {"m": payload, "now": now, "p": poi_id},
            )


def list_sources(poi_id: str, limit: int = 40) -> list[dict]:
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT id, source, image_url, thumbnail_url, source_title, photo_date, status, confidence, reason,
                       COALESCE(jsonb_array_length(parsed->'menu'), 0) AS item_count, processed_at
                FROM menu_images WHERE poi_id = :p
                ORDER BY (status = 'parsed') DESC, photo_date DESC NULLS LAST, id DESC
                LIMIT :limit
                """
            ),
            {"p": poi_id, "limit": limit},
        ).fetchall()
    return [_row(r) for r in rows]


def ping() -> bool:
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return True
