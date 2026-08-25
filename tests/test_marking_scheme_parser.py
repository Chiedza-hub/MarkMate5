from pathlib import Path

import pytest

from src.parsing.marking_scheme_parser import parse_marking_scheme

FIXTURE = Path(__file__).resolve().parent.parent / "data" / "samples" / "9709_s24_ms_52.pdf"

pytestmark = pytest.mark.skipif(
    not FIXTURE.exists(), reason="real Cambridge mark scheme fixture not present"
)


@pytest.fixture(scope="module")
def parts():
    return parse_marking_scheme(FIXTURE)


def test_finds_all_question_parts(parts):
    labels = [p.label for p in parts]
    assert labels == [
        "1(a)", "1(b)", "1(c)",
        "2(a)", "2(b)",
        "3(a)", "3(b)",
        "4(a)", "4(b)", "4(c)",
        "5(a)", "5(b)", "5(c)",
        "6(a)", "6(b)", "6(c)",
        "7(a)", "7(b)", "7(c)",
    ]


def test_total_marks_sum_to_paper_maximum(parts):
    assert sum(p.total_marks or 0 for p in parts) == 50


def test_non_alternate_mark_count_matches_total_marks(parts):
    for part in parts:
        non_alternate = sum(1 for m in part.marks if not m.is_alternate_method)
        assert non_alternate == part.total_marks, part.label


def test_question_and_part_split_correctly(parts):
    first = parts[0]
    assert first.question == "1"
    assert first.part == "(a)"


def test_page_spanning_answer_merged_not_duplicated(parts):
    matches = [p for p in parts if p.label == "2(a)"]
    assert len(matches) == 1

    part = matches[0]
    assert part.total_marks == 3
    assert len(part.marks) == 9  # 3 methods x (B1, M1, A1) each
    assert sum(1 for m in part.marks if not m.is_alternate_method) == 3
    assert sum(1 for m in part.marks if m.is_alternate_method) == 6
    assert "Method 3" in part.answer


def test_symbol_font_multiplication_sign_fixed_up(parts):
    part = next(p for p in parts if p.label == "1(a)")
    assert "×" in part.answer
    assert not any(0xF000 <= ord(ch) <= 0xF0FF for ch in part.answer)
