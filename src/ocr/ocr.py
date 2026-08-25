"""Transcribes a scanned page of a student's handwritten Cambridge Paper 5
script via a vision-capable Claude model, preserving per-question-part
structure (not flat text) so annotations can later be placed at the right
spot on the page.

When the model is unsure about a handwritten region, it surfaces a direct
clarifying question (needs_clarification / clarification_question) instead of
guessing or attaching a confidence score, per the MVP decision in PLAN.md --
the student answers before that region is finalized and passed to grading.
"""

import base64
from pathlib import Path

import anthropic
from dotenv import load_dotenv
from pydantic import BaseModel

load_dotenv(override=True)

MODEL = "claude-opus-5"

_MEDIA_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}

_SYSTEM_PROMPT = """You transcribe a single scanned page of a student's handwritten
Cambridge International AS & A Level Mathematics 9709 Paper 5 (Probability & Statistics)
script.

For each distinct question/part you can identify on the page, produce one region with:
- question: the question number, e.g. "1"
- part: the sub-part label if present, e.g. "(a)", else null
- lines: the student's working transcribed line by line, in the order written,
  preserving structure -- do not flatten it into a single paragraph
- bounding_box: an approximate location of that region on the page, as fractions
  of the full image (x, y = top-left corner, width, height), each 0.0 to 1.0

If you cannot confidently read a specific word, digit, or symbol in a region, do
not guess and do not just lower a confidence score. Instead set
needs_clarification to true and write a specific clarification_question a
student could answer to resolve it, e.g. "In question 3(b), line 2, is the
second digit a 4 or a 9?". Only ask when you are genuinely unsure -- most
regions should not need clarification."""


class BoundingBox(BaseModel):
    """Approximate region location as fractions (0.0-1.0) of the page image,
    top-left origin. Not pixel-precise -- good enough to place an annotation
    near the right spot, not to draw an exact box.
    """

    x: float
    y: float
    width: float
    height: float


class TranscribedRegion(BaseModel):
    question: str
    part: str | None = None
    lines: list[str]
    bounding_box: BoundingBox
    needs_clarification: bool = False
    clarification_question: str | None = None


class PageTranscription(BaseModel):
    page_number: int
    regions: list[TranscribedRegion]


def _load_image(image_path: str | Path) -> tuple[str, str]:
    path = Path(image_path)
    media_type = _MEDIA_TYPES.get(path.suffix.lower())
    if media_type is None:
        raise ValueError(f"Unsupported image type: {path.suffix}")
    data = base64.standard_b64encode(path.read_bytes()).decode("utf-8")
    return data, media_type


def transcribe_page(
    image_path: str | Path, page_number: int, client: anthropic.Anthropic | None = None
) -> PageTranscription:
    data, media_type = _load_image(image_path)
    client = client or anthropic.Anthropic()

    response = client.messages.parse(
        model=MODEL,
        max_tokens=8000,
        system=_SYSTEM_PROMPT,
        thinking={"type": "adaptive"},
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {"type": "base64", "media_type": media_type, "data": data},
                    },
                    {"type": "text", "text": f"Transcribe page {page_number}."},
                ],
            }
        ],
        output_format=PageTranscription,
    )
    transcription = response.parsed_output
    transcription.page_number = page_number
    return transcription


def resolve_clarification(
    transcription: PageTranscription, region_index: int, student_answer: str
) -> PageTranscription:
    """Finalizes a region flagged as needs_clarification with the student's answer."""
    region = transcription.regions[region_index]
    if not region.needs_clarification:
        raise ValueError(f"Region {region_index} has no pending clarification")
    region.lines.append(f"[clarified] {student_answer}")
    region.needs_clarification = False
    region.clarification_question = None
    return transcription
