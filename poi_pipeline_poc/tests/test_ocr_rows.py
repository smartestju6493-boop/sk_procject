import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from local_ocr_llm_agent import build_prompt, group_lines_into_rows, looks_like_menu  # noqa: E402


def test_rows_join_name_and_price_on_same_line():
    items = [
        ("15,000", 0.9, (300, 102, 360, 122)),
        ("물회", 0.9, (20, 100, 80, 120)),
        ("공기밥", 0.9, (20, 140, 90, 160)),
        ("1,000", 0.9, (300, 141, 350, 161)),
        ("식사", 0.9, (20, 60, 70, 80)),
    ]
    rows = group_lines_into_rows(items)
    assert rows == ["식사", "물회 | 15,000", "공기밥 | 1,000"]
    assert looks_like_menu("\n".join(rows))


def test_rows_empty():
    assert group_lines_into_rows([]) == []


def test_prompt_contains_context():
    p = build_prompt("물회 | 15,000", "봉포머구리집", "음식점 > 한식")
    assert "봉포머구리집" in p and "물회 | 15,000" in p
