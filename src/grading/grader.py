"""Grades a transcribed student region against its matching mark-scheme
question part: marks the student actually earned are judged semantically
(semantics.py), cross-checked with a tolerance-aware numeric comparison
(heuristics.py) for question parts with a single final numeric answer, and
scored with Cambridge-style partial credit -- only the mark points for the
method the student actually used count toward the score.
"""

import anthropic
from pydantic import BaseModel

from src.grading import heuristics
from src.grading.rubric import Rubric
from src.grading.semantics import AwardedMark, grade_marks_semantically
from src.ocr.ocr import PageTranscription, TranscribedRegion
from src.parsing.marking_scheme_parser import QuestionPart


class QuestionPartResult(BaseModel):
    question: str
    part: str | None
    label: str
    marks: list[AwardedMark]
    score: int
    max_score: int
    pending_clarification: bool = False


class PendingClarificationError(Exception):
    """Raised when a region still needs a student clarification before grading."""


def _numeric_check_hint(question_part: QuestionPart, region: TranscribedRegion) -> str | None:
    expected = heuristics.extract_final_numeric_answer(question_part.answer)
    actual = heuristics.extract_final_numeric_answer("\n".join(region.lines))
    if expected is None or actual is None:
        return None
    verdict = "matches" if heuristics.numeric_answers_match(actual, expected) else "does NOT match"
    return (
        f"Numeric check (rounding-aware, not exact-match): the student's final "
        f"numeric answer ({actual}) {verdict} the mark scheme's final answer "
        f"({expected})."
    )


def grade_question_part(
    question_part: QuestionPart,
    region: TranscribedRegion,
    client: anthropic.Anthropic | None = None,
) -> QuestionPartResult:
    if region.needs_clarification:
        raise PendingClarificationError(
            f"Region for {question_part.label} still needs clarification: "
            f"{region.clarification_question}"
        )

    hint = _numeric_check_hint(question_part, region)
    result = grade_marks_semantically(question_part, region, numeric_check_hint=hint, client=client)

    awarded_count = sum(1 for mark in result.marks if mark.awarded)
    # Defensive cap: never award more marks than the part is worth, even if
    # the model awards marks from more than one method.
    score = min(awarded_count, question_part.total_marks or awarded_count)

    return QuestionPartResult(
        question=question_part.question,
        part=question_part.part,
        label=question_part.label,
        marks=result.marks,
        score=score,
        max_score=question_part.total_marks or 0,
    )


def grade_page(
    parts: list[QuestionPart],
    transcription: PageTranscription,
    client: anthropic.Anthropic | None = None,
) -> list[QuestionPartResult]:
    rubric = Rubric(parts)
    results = []
    for region in transcription.regions:
        part = rubric.find(region.question, region.part)
        if part is None:
            continue
        try:
            results.append(grade_question_part(part, region, client=client))
        except PendingClarificationError:
            results.append(
                QuestionPartResult(
                    question=part.question,
                    part=part.part,
                    label=part.label,
                    marks=[],
                    score=0,
                    max_score=part.total_marks or 0,
                    pending_clarification=True,
                )
            )
    return results
