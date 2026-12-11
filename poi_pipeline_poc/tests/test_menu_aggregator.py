import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from menu_aggregator import (  # noqa: E402
    aggregate_menus,
    clean_name,
    parse_price,
    price_likelihood,
    sanitize_item,
    sanitize_parsed,
)


def test_parse_price_variants():
    assert parse_price(15000) == 15000
    assert parse_price("15,000원") == 15000
    assert parse_price("15.000") == 15000
    assert parse_price("1만5천원") == 15000
    assert parse_price("1.5만") == 15000
    assert parse_price("3천원") == 3000
    assert parse_price("15") == 15000  # 천원 단위 생략 표기
    assert parse_price(8.5) == 8500
    assert parse_price("8,5") == 8500
    assert parse_price("싯가") is None
    assert parse_price(None) is None
    assert parse_price(0) is None
    assert parse_price("abc") is None
    assert parse_price(99_000_000) is None


def test_clean_name_drops_garbage():
    assert clean_name("25,000") is None
    assert clean_name("주") is None
    assert clean_name(None) is None
    assert clean_name("50소") is None
    assert clean_name("ㅁㄴ") is None
    assert clean_name("  된장찌개 ") == "된장찌개"
    assert clean_name("생선구이 정식") == "생선구이 정식"


def test_sanitize_item_splits_trailing_price_and_market_price():
    item = sanitize_item({"name": "된장찌개 8,000", "price": None})
    assert item["name"] == "된장찌개" and item["price"] == 8000

    item = sanitize_item({"name": "모듬회", "price": "싯가"})
    assert item["price"] is None and item["note"] == "시가"

    item = sanitize_item({"name": "닭강정", "price": None, "variants": [{"label": "중", "price": "18,000"}, {"label": "대", "price": 25000}]})
    assert item["price"] == 18000 and len(item["variants"]) == 2


def test_sanitize_parsed_on_real_noisy_sample():
    noisy = {
        "menu": [
            {"name": "생선구이 정식", "price": 15000},
            {"name": "25,000", "price": None},
            {"name": None, "price": 35000},
            {"name": "주", "price": None},
            {"name": "공기밥", "price": 1000},
            {"name": "공기밥", "price": 1000},
        ]
    }
    out = sanitize_parsed(noisy)
    assert [m["name"] for m in out["menu"]] == ["생선구이 정식", "공기밥"]


def _rec(rid, date, items, hours=None):
    return {"id": rid, "photo_date": date, "confidence": 90, "parsed": sanitize_parsed({"menu": items, "hours": hours})}


def test_aggregate_prefers_latest_price_and_flags_change():
    old = _rec(1, "2022-05-01", [{"name": "물회", "price": 15000, "section": "식사"}, {"name": "공기밥", "price": 1000}], hours="10:00 - 21:00")
    new = _rec(2, "2024-08-10", [{"name": "물회", "price": 18000, "section": "식사"}, {"name": "오징어순대", "price": 13000, "section": "식사"}])
    out = aggregate_menus([old, new])
    byname = {m["name"]: m for m in out["menu"]}
    assert byname["물회"]["price"] == 18000
    assert byname["물회"]["price_changed"] is True
    assert byname["물회"]["seen_count"] == 2
    assert byname["물회"]["last_seen"] == "2024-08-10"
    assert byname["공기밥"]["price"] == 1000
    assert out["hours"] == "10:00 - 21:00"
    assert out["last_photo_date"] == "2024-08-10"
    assert out["price_range"] == [1000, 18000]


def test_aggregate_fuzzy_merges_ocr_typos():
    a = _rec(1, "2024-01-01", [{"name": "생선모듬찌개", "price": 45000}])
    b = _rec(2, "2023-01-01", [{"name": "생선모듬찌게", "price": 45000}])
    out = aggregate_menus([a, b])
    assert len(out["menu"]) == 1
    assert out["menu"][0]["name"] == "생선모듬찌개"  # 최신 사진 표기 우선 (동률일 때)
    assert out["menu"][0]["price_changed"] is False


def test_short_names_do_not_fuzzy_merge():
    a = _rec(1, "2024-01-01", [{"name": "라면", "price": 4000}, {"name": "라떼", "price": 5000}])
    out = aggregate_menus([a])
    assert len(out["menu"]) == 2


def test_price_likelihood():
    assert price_likelihood("물회 | 15,000\n공기밥 | 1,000원") >= 4
    assert price_likelihood("주차금지 차량 견인 조치합니다") == 0
