from unittest.mock import MagicMock

from src.grading.semantics import AwardedMark, SemanticGradeResult, grade_marks_semantically
from src.ocr.ocr import BoundingBox, TranscribedRegion
from src.parsing.marking_scheme_parser import MarkPoint, QuestionPart


def _question_part():
    return QuestionPart(
        question="1",
        part="(a)",
        label="1(a)",
        answer="0.832",
        marks=[
            MarkPoint(code="M1", description="correct method"),
            MarkPoint(code="A1", is_alternate_method=True, description="alt final answer"),
        ],
        total_marks=1,
    )


def _region():
    return TranscribedRegion(
        question="1",
        part="(a)",
        lines=["1 - 0.7^5", "= 0.832"],
        bounding_box=BoundingBox(x=0.1, y=0.1, width=0.5, height=0.1),
    )


def test_grade_marks_semantically_sends_rubric_and_working_and_returns_parsed_output():
    fake_result = SemanticGradeResult(
        marks=[AwardedMark(code="M1", awarded=True, justification="method shown correctly")]
    )
    fake_response = MagicMock()
    fake_response.parsed_output = fake_result

    fake_client = MagicMock()
    fake_client.messages.parse.return_value = fake_response

    result = grade_marks_semantically(
        _question_part(), _region(), numeric_check_hint="hint text", client=fake_client
    )

    assert result is fake_result

    call_kwargs = fake_client.messages.parse.call_args.kwargs
    assert call_kwargs["output_format"] is SemanticGradeResult
    prompt = call_kwargs["messages"][0]["content"]
    assert "0.832" in prompt
    assert "M1" in prompt
    assert "(alternate method)" in prompt  # A1 is flagged as alternate
    assert "1 - 0.7^5" in prompt
    assert "hint text" in prompt
