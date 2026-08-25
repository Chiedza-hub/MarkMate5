import pytest

from src.grading.heuristics import extract_final_numeric_answer, numeric_answers_match


@pytest.mark.parametrize(
    "text,expected",
    [
        ("[(0.7)6\n×0.3] = 0.0353", 0.0353),
        ("= 0.832", 0.832),
        ("no numbers here", None),
        ("", None),
        ("first 12 then -3.5 finally 7", 7.0),
        ("answer is -0.25", -0.25),
    ],
)
def test_extract_final_numeric_answer(text, expected):
    assert extract_final_numeric_answer(text) == expected


def test_numeric_answers_match_same_precision_from_real_mark_scheme():
    # 1(a) from the real 9709/52 mark scheme: primary answer 0.0353,
    # guidance accepts 0.03529... to at least 3sf.
    assert numeric_answers_match(0.03529, 0.0353) is True


def test_numeric_answers_match_1b_from_real_mark_scheme():
    # 1(b): primary answer 0.832, guidance accepts 0.83193 to at least 3sf.
    assert numeric_answers_match(0.83193, 0.832) is True


def test_numeric_answers_match_rejects_different_values():
    assert numeric_answers_match(0.832, 0.921) is False


def test_numeric_answers_match_respects_abs_tol():
    assert numeric_answers_match(10.04, 10.0, abs_tol=0.05) is True
    assert numeric_answers_match(10.2, 10.0, abs_tol=0.05) is False


def test_numeric_answers_match_handles_zero():
    assert numeric_answers_match(0.0, 0.0) is True
