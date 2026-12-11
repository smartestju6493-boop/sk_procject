"""
가게별 '메뉴판 사진' 후보 수집기.

지도 앱(구글/네이버/카카오)의 리뷰 사진은 공식 API로 가져올 수 없고, 해당 페이지를 긁는 방식은
각 서비스 약관 위반 소지가 있다. 그래서 공식으로 열려 있는 **네이버 검색 API(이미지 검색)** 를 사용해
블로그·카페 리뷰에 올라온 메뉴판 사진을 찾는다. (기존 .env 의 NAVER_CLIENT_ID/SECRET 그대로 사용)

- 원본 이미지는 저장하지 않고, OCR 로 추출한 텍스트/메뉴 데이터와 원본 링크(출처)만 보관한다.
- 블로그 사진 URL(pstatic.net)에 인코딩된 업로드 날짜를 복원해 '사진이 언제 찍혔는지' 최신성 판단에 쓴다.
"""
from __future__ import annotations

import base64
import hashlib
import html
import re
from dataclasses import asdict, dataclass, field
from datetime import date
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

import requests

import config

try:
    from thefuzz import fuzz
except ImportError:  # pragma: no cover
    fuzz = None

NAVER_IMAGE_API = "https://openapi.naver.com/v1/search/image"
USER_AGENT = "Mozilla/5.0 (compatible; MenuLensBot/0.1; +local-poc)"
MIN_SIDE = 450  # 이보다 작은 사진은 메뉴 글씨를 읽기 어려움


@dataclass
class PhotoCandidate:
    image_url: str
    thumbnail_url: str | None
    source_title: str
    width: int = 0
    height: int = 0
    photo_date: date | None = None
    query: str = ""
    relevance: int = 0
    source: str = "naver_image"
    extra: dict = field(default_factory=dict)

    @property
    def url_hash(self) -> str:
        return hashlib.sha1(self.image_url.encode("utf-8")).hexdigest()

    def to_dict(self):
        d = asdict(self)
        d["photo_date"] = self.photo_date.isoformat() if self.photo_date else None
        d["url_hash"] = self.url_hash
        return d


# ------------------------------------------------------------------ 유틸
def strip_tags(text: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", text or "")).strip()


def _valid_date(y: int, m: int, d: int) -> date | None:
    try:
        dt = date(y, m, d)
    except ValueError:
        return None
    if 2005 <= dt.year <= date.today().year + 1:
        return dt
    return None


def guess_date_from_url(url: str) -> date | None:
    """
    사진 URL 에서 업로드 날짜 추정.
    - 네이버 블로그/카페: https://postfiles.pstatic.net/MjAyNDAzMTVfMTEz/... 의 첫 경로가 base64("20240315_113")
    - 일반 CMS: /2024/03/15/ 또는 20240315 패턴
    """
    if not url:
        return None
    parsed = urlparse(url)
    # search.pstatic.net 썸네일은 ?src=원본URL 형태
    if "src" in parse_qs(parsed.query):
        inner = guess_date_from_url(parse_qs(parsed.query)["src"][0])
        if inner:
            return inner

    for seg in [s for s in parsed.path.split("/") if s][:3]:
        if 8 <= len(seg) <= 24 and re.fullmatch(r"[A-Za-z0-9+/=_-]+", seg):
            try:
                padded = seg + "=" * (-len(seg) % 4)
                decoded = base64.b64decode(padded.replace("-", "+").replace("_", "/"), validate=False).decode("ascii", "ignore")
            except Exception:
                decoded = ""
            m = re.match(r"(20\d{2})(\d{2})(\d{2})", decoded)
            if m:
                dt = _valid_date(*map(int, m.groups()))
                if dt:
                    return dt

    m = re.search(r"/(20\d{2})/(\d{1,2})/(\d{1,2})/", parsed.path)
    if m:
        dt = _valid_date(*map(int, m.groups()))
        if dt:
            return dt
    m = re.search(r"(?<!\d)(20\d{2})(0[1-9]|1[0-2])([0-2]\d|3[01])(?!\d)", parsed.path)
    if m:
        return _valid_date(*map(int, m.groups()))
    return None


def region_hint(address: str | None) -> str:
    """'강원특별자치도 속초시 중앙로 72' → '속초' (검색어 정확도 향상용)."""
    if not address:
        return ""
    for tok in address.split():
        m = re.match(r"(.+?)(시|군|구)$", tok)
        if m and not tok.endswith("특별시") and not tok.endswith("광역시") and len(m.group(1)) >= 2:
            return m.group(1)
    return ""


def name_relevance(shop_name: str, title: str) -> int:
    """이미지 출처 글 제목과 가게명이 얼마나 관련 있는지 (0~100)."""
    a = re.sub(r"\s+|\(.*?\)", "", shop_name or "")
    b = re.sub(r"\s+", "", strip_tags(title))
    if not a or not b:
        return 0
    if a in b:
        return 100
    if fuzz is None:
        return 0
    return fuzz.partial_ratio(a, b)


def enlarge_naver_thumbnail(url: str | None) -> str | None:
    """search.pstatic.net 썸네일의 type 파라미터를 큰 사이즈로 변경."""
    if not url or "pstatic.net" not in url:
        return url
    p = urlparse(url)
    q = parse_qs(p.query)
    if "type" in q:
        q["type"] = ["w966"]
        return urlunparse(p._replace(query=urlencode({k: v[0] for k, v in q.items()})))
    return url


# ------------------------------------------------------------------ 수집
def search_naver_images(query: str, display: int = 30, session: requests.Session | None = None) -> list[dict]:
    if not config.naver_keys_ready():
        raise RuntimeError("NAVER_CLIENT_ID / NAVER_CLIENT_SECRET 이 .env 에 설정되어 있지 않습니다.")
    s = session or requests
    resp = s.get(
        NAVER_IMAGE_API,
        params={"query": query, "display": display, "sort": "sim", "filter": "large"},
        headers={"X-Naver-Client-Id": config.NAVER_CLIENT_ID, "X-Naver-Client-Secret": config.NAVER_CLIENT_SECRET},
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json().get("items", [])


def build_queries(shop_name: str, address: str | None = None) -> list[str]:
    region = region_hint(address)
    base = f"{region} {shop_name}".strip()
    return [f"{base} 메뉴판", f"{base} 메뉴 가격", f"{shop_name} 메뉴"]


def find_menu_photo_candidates(
    shop_name: str,
    address: str | None = None,
    limit: int = 12,
    min_relevance: int = 80,
    search_fn=None,
) -> list[PhotoCandidate]:
    """검색어 여러 개로 후보를 모아 중복 제거 → 관련도/최신순 정렬."""
    search_fn = search_fn or search_naver_images
    seen: set[str] = set()
    out: list[PhotoCandidate] = []
    for q in build_queries(shop_name, address):
        try:
            items = search_fn(q)
        except requests.RequestException as e:
            print(f"[collector] 네이버 검색 실패 ({q}): {e}")
            continue
        for it in items:
            link = it.get("link")
            if not link or link in seen:
                continue
            seen.add(link)
            w, h = int(it.get("sizewidth") or 0), int(it.get("sizeheight") or 0)
            if w and h and min(w, h) < MIN_SIDE:
                continue
            rel = name_relevance(shop_name, it.get("title", ""))
            if rel < min_relevance:
                continue
            out.append(
                PhotoCandidate(
                    image_url=link,
                    thumbnail_url=it.get("thumbnail"),
                    source_title=strip_tags(it.get("title", ""))[:200],
                    width=w,
                    height=h,
                    photo_date=guess_date_from_url(link) or guess_date_from_url(it.get("thumbnail") or ""),
                    query=q,
                    relevance=rel,
                )
            )
    # 최신 사진 우선 (날짜 모르면 뒤로), 같은 날짜면 관련도 높은 순
    out.sort(key=lambda c: (c.photo_date or date.min, c.relevance), reverse=True)
    return out[:limit]


def download_image(cand: PhotoCandidate, session: requests.Session | None = None) -> bytes | None:
    """원본 → 큰 썸네일 순으로 시도. 크기/타입 제한을 지켜 안전하게 내려받는다."""
    s = session or requests
    for url in [cand.image_url, enlarge_naver_thumbnail(cand.thumbnail_url)]:
        if not url or not url.startswith(("http://", "https://")):
            continue
        try:
            with s.get(url, headers={"User-Agent": USER_AGENT}, timeout=config.DOWNLOAD_TIMEOUT, stream=True) as r:
                if r.status_code != 200:
                    continue
                ctype = r.headers.get("Content-Type", "")
                if ctype and not ctype.startswith("image/"):
                    continue
                buf = bytearray()
                for chunk in r.iter_content(64 * 1024):
                    buf.extend(chunk)
                    if len(buf) > config.DOWNLOAD_MAX_BYTES:
                        buf = None
                        break
                if buf:
                    return bytes(buf)
        except requests.RequestException:
            continue
    return None


if __name__ == "__main__":
    import json
    import sys

    name = sys.argv[1] if len(sys.argv) > 1 else "만석닭강정"
    addr = sys.argv[2] if len(sys.argv) > 2 else "강원 속초시 중앙로 72"
    cands = find_menu_photo_candidates(name, addr)
    print(json.dumps([c.to_dict() for c in cands], ensure_ascii=False, indent=2))
