from unittest.mock import patch

import pytest

from src.grading import grader
from src.grading.grader import PendingClarificationError, grade_page, grade_question_part
from src.grading.semantics import AwardedMark, SemanticGradeResult
from src.ocr.ocr import BoundingBox, PageTranscription, TranscribedRegion
from src.parsing.marking_scheme_parser import MarkPoint, QuestionPart


def _question_part(total_marks=2):
    return QuestionPart(
        question="1",
        part="(a)",
        label="1(a)",
        answer="P(X<6) = 1 - 0.7^5 = 0.832",
        marks=[
            MarkPoint(code="M1", description="correct method"),
            MarkPoint(code="A1", description="correct final answer"),
        ],
        total_marks=total_marks,
    )


def _region(lines=None, needs_clarification=False):
    return TranscribedRegion(
        question="1",
        part="(a)",
        lines=lines if lines is not None else ["1 - 0.7^5", "= 0.832"],
        bounding_box=BoundingBox(x=0.1, y=0.1, width=0.5, height=0.1),
        needs_clarification=needs_clarification,
        clarification_question="Is this a 5 or a 6?" if needs_clarification else None,
    )


def test_grade_question_part_scores_awarded_marks():
    fake_result = SemanticGradeResult(
        marks=[
            AwardedMark(code="M1", awarded=True, justification="correct method shown"),
            AwardedMark(code="A1", awarded=True, justification="correct final answer"),
        ]
    )
    with patch.object(grader, "grade_marks_semantically", return_value=fake_result) as mocked:
        result = grade_question_part(_question_part(), _region())

    assert result.score == 2
    assert result.max_score == 2
    assert result.pending_clarification is False
    mocked.assert_called_once()


def test_grade_question_part_caps_score_at_total_marks():
    # Defensive cap: never award more than the part is worth, even if the
    # model awards marks from more than one method.
    fake_result = SemanticGradeResult(
        marks=[
            AwardedMark(code="M1", awarded=True, justification="x"),
            AwardedMark(code="A1", awarded=True, justification="x"),
            AwardedMark(code="M1", awarded=True, justification="alternate method also awarded"),
        ]
    )
    with patch.object(grader, "grade_marks_semantically", return_value=fake_result):
        result = grade_question_part(_question_part(total_marks=2), _region())

    assert result.score == 2


def test_grade_question_part_raises_on_pending_clarification():
    with pytest.raises(PendingClarificationError):
        grade_question_part(_question_part(), _region(needs_clarification=True))


def test_numeric_check_hint_passed_through_to_semantics():
    with patch.object(
        grader, "grade_marks_semantically", return_value=SemanticGradeResult(marks=[])
    ) as mocked:
        grade_question_part(_question_part(), _region(lines=["= 0.832"]))

    kwargs = mocked.call_args.kwargs
    assert "0.832" in kwargs["numeric_check_hint"]
    assert "matches" in kwargs["numeric_check_hint"]


def test_grade_page_skips_regions_with_no_matching_rubric_part():
    parts = [_question_part()]
    transcription = PageTranscription(
        page_number=1,
        regions=[
            _region(),
            TranscribedRegion(
                question="9",
                part="(z)",
                lines=["nothing to match"],
                bounding_box=BoundingBox(x=0, y=0, width=0.1, height=0.1),
            ),
        ],
    )
    fake_result = SemanticGradeResult(marks=[AwardedMark(code="M1", awarded=True, justification="x")])

    with patch.object(grader, "grade_marks_semantically", return_value=fake_result):
        results = grade_page(parts, transcription)

    assert len(results) == 1
    assert results[0].label == "1(a)"


def test_grade_page_flags_pending_clarification_instead_of_raising():
    parts = [_question_part()]
    transcription = PageTranscription(page_number=1, regions=[_region(needs_clarification=True)])

    results = grade_page(parts, transcription)

    assert len(results) == 1
    assert results[0].pending_clarification is True
    assert results[0].score == 0
