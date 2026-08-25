"""Judges which marking-scheme mark points a student earned for a question
part, using a text-only Claude call over the transcribed working. Whether a
method step or accuracy mark was actually demonstrated in free-form working
is a judgment call a fixed rule or regex can't reliably make -- this is the
LLM-assisted half of the grading pipeline described in PLAN.md.
"""

import anthropic
from dotenv import load_dotenv
from pydantic import BaseModel

from src.ocr.ocr import TranscribedRegion
from src.parsing.marking_scheme_parser import QuestionPart

load_dotenv(override=True)

MODEL = "claude-opus-5"

_SYSTEM_PROMPT = """You are applying an official Cambridge International AS & A
Level Mathematics mark scheme to one student's handwritten working for a single
question part.

You will be given:
- The mark scheme's model answer, mark codes with descriptions, and guidance
  for this question part.
- The student's transcribed working for that same question part, line by line.

Cambridge mark schemes often show multiple valid methods (Method 1, Method 2,
...), each with its own set of mark codes; only one method's marks should be
awarded for a given student -- award marks from whichever method the
student's own working actually follows, not every method listed.

Follow-through (FT) marks and marks that depend on an earlier step (e.g. an
accuracy mark following a method mark) must be judged against the student's
own prior working, not just the model answer -- if an earlier step had a
genuine slip but the student then correctly followed their own (incorrect)
number through, award the follow-through mark.

For every mark code listed in the mark scheme for this part, decide whether it
was earned, and give a one-sentence justification pointing to what the
student wrote (or didn't write)."""


class AwardedMark(BaseModel):
    code: str
    awarded: bool
    justification: str


class SemanticGradeResult(BaseModel):
    marks: list[AwardedMark]


def _format_marks(question_part: QuestionPart) -> str:
    lines = []
    for mark in question_part.marks:
        tag = " (alternate method)" if mark.is_alternate_method else ""
        lines.append(f"- {mark.code}{tag}: {mark.description}".strip())
    return "\n".join(lines)


def grade_marks_semantically(
    question_part: QuestionPart,
    region: TranscribedRegion,
    numeric_check_hint: str | None = None,
    client: anthropic.Anthropic | None = None,
) -> SemanticGradeResult:
    client = client or anthropic.Anthropic()

    prompt_parts = [
        f"Question {question_part.label}",
        "",
        "Mark scheme model answer:",
        question_part.answer or "(none transcribed)",
        "",
        "Mark codes:",
        _format_marks(question_part),
        "",
        "Student's working:",
        "\n".join(region.lines) or "(no working transcribed)",
    ]
    if numeric_check_hint:
        prompt_parts += ["", numeric_check_hint]

    response = client.messages.parse(
        model=MODEL,
        max_tokens=4000,
        system=_SYSTEM_PROMPT,
        thinking={"type": "adaptive"},
        messages=[{"role": "user", "content": "\n".join(prompt_parts)}],
        output_format=SemanticGradeResult,
    )
    return response.parsed_output
