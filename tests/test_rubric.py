from src.grading.rubric import Rubric
from src.parsing.marking_scheme_parser import QuestionPart


def _part(label, question, part):
    return QuestionPart(question=question, part=part, label=label, answer="x", marks=[], total_marks=1)


def test_find_matches_question_and_part():
    parts = [_part("1(a)", "1", "(a)"), _part("1(b)", "1", "(b)"), _part("2(a)", "2", "(a)")]
    rubric = Rubric(parts)

    assert rubric.find("1", "(a)").label == "1(a)"
    assert rubric.find("1", "(b)").label == "1(b)"
    assert rubric.find("2", "(a)").label == "2(a)"


def test_find_returns_none_for_unknown_label():
    rubric = Rubric([_part("1(a)", "1", "(a)")])
    assert rubric.find("9", "(z)") is None


def test_find_normalizes_whitespace():
    rubric = Rubric([_part("1(a)", "1", "(a)")])
    assert rubric.find(" 1 ", " (a) ").label == "1(a)"


def test_find_handles_question_with_no_part():
    parts = [_part("3", "3", None)]
    rubric = Rubric(parts)
    assert rubric.find("3", None).label == "3"
