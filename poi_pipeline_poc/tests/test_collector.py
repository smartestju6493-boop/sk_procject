import base64
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from menu_photo_collector import (  # noqa: E402
    enlarge_naver_thumbnail,
    find_menu_photo_candidates,
    guess_date_from_url,
    name_relevance,
    region_hint,
)


def _pstatic(day: str) -> str:
    seg = base64.b64encode(f"{day}_113".encode()).decode().rstrip("=")
    return f"https://postfiles.pstatic.net/{seg}/MDAxNzEwNDY0/menu.jpg?type=w966"


def test_guess_date_from_naver_blog_url():
    assert guess_date_from_url(_pstatic("20240315")) == date(2024, 3, 15)


def test_guess_date_from_thumbnail_src_param():
    thumb = "https://search.pstatic.net/common/?src=" + _pstatic("20231102") + "&type=b150"
    assert guess_date_from_url(thumb) == date(2023, 11, 2)


def test_guess_date_from_plain_paths():
    assert guess_date_from_url("https://example.com/wp-content/uploads/2022/07/04/menu.jpg") == date(2022, 7, 4)
    assert guess_date_from_url("https://example.com/img/20210930_menu.png") == date(2021, 9, 30)
    assert guess_date_from_url("https://example.com/img/abc.png") is None


def test_region_hint():
    assert region_hint("강원특별자치도 속초시 중앙로 72") == "속초"
    assert region_hint("서울특별시 마포구 와우산로 1") == "마포"
    assert region_hint(None) == ""


def test_name_relevance():
    assert name_relevance("만석닭강정", "[속초] <b>만석닭강정</b> 메뉴판 가격") == 100
    assert name_relevance("만석닭강정", "강릉 초당순두부 후기") < 80


def test_enlarge_thumbnail():
    url = "https://search.pstatic.net/common/?src=http%3A%2F%2Fx.jpg&type=b150"
    assert "type=w966" in enlarge_naver_thumbnail(url)


def test_find_candidates_filters_and_sorts():
    fake_items = [
        {"title": "만석닭강정 메뉴", "link": _pstatic("20220101"), "thumbnail": "", "sizewidth": "900", "sizeheight": "1200"},
        {"title": "만석닭강정 최신 메뉴판", "link": _pstatic("20240501"), "thumbnail": "", "sizewidth": "900", "sizeheight": "1200"},
        {"title": "다른 가게 후기", "link": _pstatic("20240601"), "thumbnail": "", "sizewidth": "900", "sizeheight": "1200"},
        {"title": "만석닭강정 작은 사진", "link": "https://x.com/small.jpg", "thumbnail": "", "sizewidth": "200", "sizeheight": "150"},
    ]
    cands = find_menu_photo_candidates("만석닭강정", "강원 속초시 중앙로 72", search_fn=lambda q: fake_items)
    assert [c.photo_date for c in cands] == [date(2024, 5, 1), date(2022, 1, 1)]
