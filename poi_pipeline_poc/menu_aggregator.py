"""
여러 장의 메뉴판 사진(리뷰 사진, 블로그 사진, 사용자 제보)에서 추출한 결과를
하나의 '정리된 메뉴판'으로 합치는 순수 로직 모듈.  (DB / OCR 의존성 없음 → 단위 테스트 가능)

핵심 규칙
- 가격 파싱: "15,000원", "1만5천", "1.5만", "15"(천원 단위 생략), "8.5" 등 → 정수(원)
- 쓰레기 항목 제거: 이름이 없거나, 숫자/가격뿐이거나, 1글자인 항목
- 같은 메뉴 묶기: 공백/특수문자 제거 후 정확히 같거나 유사도(fuzz) 88 이상
- 가격 결정: '가장 최근 사진'의 가격을 대표가로, 사진마다 다르면 price_changed 표시
"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Iterable

try:
    from thefuzz import fuzz
except ImportError:  # pragma: no cover - thefuzz 미설치 환경 대비
    import difflib

    class _Fuzz:
        @staticmethod
        def ratio(a: str, b: str) -> int:
            return int(round(difflib.SequenceMatcher(None, a, b).ratio() * 100))

    fuzz = _Fuzz()

MIN_PRICE = 100
MAX_PRICE = 2_000_000
MARKET_PRICE_WORDS = ("싯가", "시가", "시세", "변동", "문의", "market")

_PRICE_ONLY_RE = re.compile(r"^[\d\s,.\-~₩원천만+/]*$")
_TRAILING_PRICE_RE = re.compile(r"^(?P<name>.*?\D)\s*[:\-·.]*\s*(?P<price>\d{1,3}(?:[,.]\d{3})+|\d{4,7}|\d{1,3}(?:\.\d)?)\s*원?$")


# ---------------------------------------------------------------- 가격 파싱
def parse_price(value: Any) -> int | None:
    """다양한 표기의 가격을 원 단위 정수로 변환. 해석 불가하면 None."""
    if value is None or isinstance(value, bool):
        return None

    if isinstance(value, (int, float)):
        num = float(value)
        if num <= 0:
            return None
        # 메뉴판에 '15' / '8.5' 처럼 천원 단위를 생략한 표기
        if num < 100:
            num = num * 1000
        price = int(round(num))
        return price if MIN_PRICE <= price <= MAX_PRICE else None

    text = str(value).strip().lower()
    if not text:
        return None
    if any(w in text for w in MARKET_PRICE_WORDS):
        return None
    text = text.replace(" ", "").replace("₩", "").replace("원", "").replace("\\", "")

    # 한글 단위: 1만5천, 1.5만, 3천, 2만
    m = re.fullmatch(r"(?:(\d+(?:\.\d+)?)만)?(?:(\d+(?:\.\d+)?)천)?(\d+)?", text)
    if m and (m.group(1) or m.group(2)):
        total = 0.0
        if m.group(1):
            total += float(m.group(1)) * 10000
        if m.group(2):
            total += float(m.group(2)) * 1000
        if m.group(3):
            total += float(m.group(3))
        price = int(round(total))
        return price if MIN_PRICE <= price <= MAX_PRICE else None

    # "15,000" / "15.000" (천 단위 구분자)
    if re.fullmatch(r"\d{1,3}([,.]\d{3})+", text):
        return parse_price(int(re.sub(r"[,.]", "", text)))
    # "15,0" 처럼 천원 생략 + 쉼표 소수점
    if re.fullmatch(r"\d{1,3},\d", text):
        return parse_price(float(text.replace(",", ".")))
    # 일반 숫자
    if re.fullmatch(r"\d+(\.\d+)?", text):
        return parse_price(float(text))
    return None


def is_market_price(value: Any) -> bool:
    return isinstance(value, str) and any(w in value.lower() for w in MARKET_PRICE_WORDS)


# ---------------------------------------------------------------- 이름 정리
def normalize_name(name: str) -> str:
    """메뉴 비교용 키: 괄호 속 부가설명/공백/특수문자 제거."""
    if not name:
        return ""
    key = re.sub(r"\(.*?\)|\[.*?\]", "", name)
    key = re.sub(r"[^\w가-힣]", "", key)
    key = key.replace("_", "").lower()
    return key


def clean_name(name: Any) -> str | None:
    if name is None:
        return None
    text = str(name).strip()
    text = re.sub(r"\s+", " ", text)
    text = text.strip(" .·:-~|*•")
    if not text:
        return None
    if _PRICE_ONLY_RE.match(text):  # "25,000", "50", "3천원" 같은 가격만 있는 이름
        return None
    key = normalize_name(text)
    if len(key) < 2:
        return None
    # 글자(한글/영문)가 2자 미만이면 OCR 찌꺼기로 판단 ("50소", "3인" 등)
    if len(re.findall(r"[가-힣a-zA-Z]", key)) < 2:
        return None
    # 한글 자모만 있는 OCR 찌꺼기 (ㅁㄴㅇ 등)
    if re.fullmatch(r"[ㄱ-ㅎㅏ-ㅣ]+", key):
        return None
    return text


# ---------------------------------------------------------------- 항목 정제
def sanitize_item(raw: Any) -> dict | None:
    """LLM 이 낸 메뉴 1개를 검증/정제. 쓸모없으면 None."""
    if not isinstance(raw, dict):
        return None
    raw_name = raw.get("name")
    raw_price = raw.get("price")
    note = raw.get("note") or None

    price = parse_price(raw_price)
    if is_market_price(raw_price):
        note = note or "시가"

    # 이름 끝에 가격이 붙어 나온 경우: "된장찌개 8,000"
    if isinstance(raw_name, str) and price is None:
        m = _TRAILING_PRICE_RE.match(raw_name.strip())
        if m:
            parsed = parse_price(m.group("price"))
            if parsed:
                raw_name, price = m.group("name"), parsed

    name = clean_name(raw_name)
    if not name:
        return None
    if isinstance(raw_name, str) and any(w in raw_name for w in ("싯가", "시가")) and price is None:
        note = note or "시가"

    variants = []
    for v in raw.get("variants") or []:
        if not isinstance(v, dict):
            continue
        label = str(v.get("label") or "").strip()
        vprice = parse_price(v.get("price"))
        if label and vprice:
            variants.append({"label": label[:20], "price": vprice})
    if price is None and variants:
        price = min(v["price"] for v in variants)

    section = raw.get("section")
    section = str(section).strip()[:20] if section else None

    return {
        "name": name[:40],
        "price": price,
        "section": section or None,
        "variants": variants,
        "note": (str(note)[:40] if note else None),
    }


def sanitize_parsed(parsed: Any) -> dict:
    """LLM 결과 전체를 정제. 메뉴 리스트, 영업시간, 휴무일만 남긴다."""
    parsed = parsed if isinstance(parsed, dict) else {}
    items, seen = [], set()
    for raw in parsed.get("menu") or []:
        item = sanitize_item(raw)
        if not item:
            continue
        key = (normalize_name(item["name"]), item["price"])
        if key in seen:
            continue
        seen.add(key)
        items.append(item)

    def _clean_str(v):
        if v is None:
            return None
        s = str(v).strip()
        return s if s and s.lower() not in ("null", "none", "없음", "n/a") else None

    try:
        confidence = int(parsed.get("confidence_score", 0) or 0)
    except (TypeError, ValueError):
        confidence = 0

    return {
        "is_valid": bool(parsed.get("is_valid", True)),
        "confidence_score": max(0, min(100, confidence)),
        "reason": _clean_str(parsed.get("reason")),
        "hours": _clean_str(parsed.get("hours")),
        "closed_days": _clean_str(parsed.get("closed_days")),
        "menu": items,
    }


# ---------------------------------------------------------------- 병합
def _to_date(v: Any) -> date | None:
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    try:
        return datetime.fromisoformat(str(v)[:10]).date()
    except ValueError:
        return None


def _record_sort_key(rec: dict):
    d = _to_date(rec.get("photo_date")) or date.min
    return (d, rec.get("confidence") or 0)


_CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
_JUNG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
_JONG = " ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ"


def to_jamo(text: str) -> str:
    """한글 음절을 자모로 분해 ('찌개' vs '찌게' 처럼 OCR 이 한 획 틀린 경우 유사도를 정확히 재기 위함)."""
    out = []
    for ch in text:
        code = ord(ch) - 0xAC00
        if 0 <= code < 11172:
            out.append(_CHO[code // 588])
            out.append(_JUNG[(code % 588) // 28])
            jong = _JONG[code % 28]
            if jong != " ":
                out.append(jong)
        else:
            out.append(ch)
    return "".join(out)


def _find_cluster(clusters: list[dict], key: str) -> dict | None:
    for c in clusters:
        if c["key"] == key:
            return c
    if len(key) <= 3:  # 짧은 이름은 오매칭 위험 → 정확히 같을 때만
        return None
    best, best_score = None, 0
    key_j = to_jamo(key)
    for c in clusters:
        if len(c["key"]) <= 3:
            continue
        score = fuzz.ratio(key_j, to_jamo(c["key"]))
        if score > best_score:
            best, best_score = c, score
    return best if best_score >= 88 else None


def aggregate_menus(records: Iterable[dict]) -> dict:
    """
    records: [{"id": 1, "photo_date": "2024-03-15"|None, "confidence": 90,
               "source": "naver_image", "parsed": sanitize_parsed(...) }, ...]
    반환: 정리된 메뉴판 (poi_enriched.llm_parsed_menu 에 저장되는 v2 포맷)
    """
    recs = [r for r in records if r and isinstance(r.get("parsed"), dict)]
    recs.sort(key=_record_sort_key, reverse=True)  # 최신 사진 우선

    clusters: list[dict] = []
    section_order: list[str] = []
    hours = closed_days = None

    for rank, rec in enumerate(recs):
        parsed = rec["parsed"]
        pdate = _to_date(rec.get("photo_date"))
        hours = hours or parsed.get("hours")
        closed_days = closed_days or parsed.get("closed_days")

        for pos, item in enumerate(parsed.get("menu") or []):
            key = normalize_name(item["name"])
            if not key:
                continue
            if item.get("section") and item["section"] not in section_order:
                section_order.append(item["section"])
            c = _find_cluster(clusters, key)
            if c is None:
                c = {"key": key, "first_rank": rank, "first_pos": pos, "names": {}, "obs": []}
                clusters.append(c)
            c["names"][item["name"]] = c["names"].get(item["name"], 0) + 1
            c["obs"].append({"rank": rank, "date": pdate, "record_id": rec.get("id"), **item})

    menu = []
    for c in clusters:
        obs = c["obs"]  # 이미 최신 → 과거 순서
        name = max(c["names"].items(), key=lambda kv: (kv[1], -list(c["names"]).index(kv[0])))[0]
        priced = [o for o in obs if o.get("price")]
        latest = priced[0] if priced else obs[0]

        prices_seen = []
        for o in priced:
            entry = {"price": o["price"], "date": o["date"].isoformat() if o["date"] else None}
            if entry not in prices_seen:
                prices_seen.append(entry)
        distinct_prices = {p["price"] for p in prices_seen}

        sections = [o["section"] for o in obs if o.get("section")]
        section = max(set(sections), key=sections.count) if sections else None
        variants = next((o["variants"] for o in obs if o.get("variants")), [])
        note = next((o["note"] for o in obs if o.get("note")), None)
        dates = [o["date"] for o in obs if o["date"]]

        menu.append(
            {
                "name": name,
                "price": latest.get("price"),
                "section": section,
                "variants": variants,
                "note": note,
                "seen_count": len({o["record_id"] for o in obs}),
                "last_seen": max(dates).isoformat() if dates else None,
                "price_changed": len(distinct_prices) > 1,
                "prices_seen": prices_seen[:5],
                "source_ids": sorted({o["record_id"] for o in obs if o["record_id"] is not None}),
                "_order": (c["first_rank"], c["first_pos"]),
            }
        )

    def _sort_key(m):
        sec_idx = section_order.index(m["section"]) if m["section"] in section_order else len(section_order)
        return (sec_idx, m["_order"])

    menu.sort(key=_sort_key)
    for m in menu:
        m.pop("_order", None)

    prices = [m["price"] for m in menu if m["price"]]
    photo_dates = [_to_date(r.get("photo_date")) for r in recs if _to_date(r.get("photo_date"))]

    return {
        "version": 2,
        "hours": hours,
        "closed_days": closed_days,
        "menu": menu,
        "sections": [s for s in section_order if any(m["section"] == s for m in menu)],
        "price_range": [min(prices), max(prices)] if prices else None,
        "parsed_image_count": len(recs),
        "last_photo_date": max(photo_dates).isoformat() if photo_dates else None,
        "updated_at": datetime.now().isoformat(timespec="seconds"),
    }


def price_likelihood(ocr_text: str) -> int:
    """OCR 텍스트에 '가격처럼 보이는' 토큰이 몇 개인지 센다 (메뉴판 사전 필터용)."""
    if not ocr_text:
        return 0
    pattern = r"\d{1,3}[,.]\d{3}|\d+\s*원|\d+(?:\.\d)?\s*(?:천|만)\s*원?|(?<![\d.,])\d{1,2}(?:\.\d)?(?![\d.,])"
    strict = re.findall(r"\d{1,3}[,.]\d{3}|\d+\s*원|\d+(?:\.\d)?\s*(?:천|만)", ocr_text)
    loose = re.findall(pattern, ocr_text)
    # 천 단위 표기가 확실한 토큰은 2점, '15' 같은 애매한 숫자는 1점(최대 4점)
    return len(strict) * 2 + min(4, len(loose) - len(strict))
