"""Renders graded results back onto the original scanned page: a tick, cross,
or partial-credit mark plus mark-code annotations in the margin next to each
question part, positioned using the bounding boxes captured during
transcription (ocr.py), the way an examiner annotates a paper by hand.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from src.grading.grader import QuestionPartResult
from src.ocr.ocr import PageTranscription

_TICK_COLOR = (0, 128, 0)  # green
_CROSS_COLOR = (200, 0, 0)  # red
_PARTIAL_COLOR = (200, 120, 0)  # amber
_PENDING_COLOR = (60, 60, 220)  # blue
_TEXT_COLOR = (0, 0, 0)
_MARGIN_WIDTH = 160
_SYMBOL_SIZE = 26


def _region_key(question: str, part: str | None) -> str:
    return f"{question}{part or ''}"


def _color_for(result: QuestionPartResult) -> tuple[int, int, int]:
    if result.pending_clarification:
        return _PENDING_COLOR
    if result.max_score == 0 or result.score == 0:
        return _CROSS_COLOR if result.max_score > 0 else _PARTIAL_COLOR
    if result.score == result.max_score:
        return _TICK_COLOR
    return _PARTIAL_COLOR


def _draw_tick(draw: ImageDraw.ImageDraw, x: int, y: int, color: tuple[int, int, int]) -> None:
    """Draws a checkmark as two line segments rather than a Unicode glyph --
    PIL's default bitmap font has no ✓ glyph and silently renders a tofu box
    instead, so the shape is drawn directly.
    """
    size = _SYMBOL_SIZE
    p1 = (x, y + size * 0.5)
    p2 = (x + size * 0.35, y + size * 0.85)
    p3 = (x + size, y + size * 0.1)
    draw.line([p1, p2], fill=color, width=4)
    draw.line([p2, p3], fill=color, width=4)


def _draw_cross(draw: ImageDraw.ImageDraw, x: int, y: int, color: tuple[int, int, int]) -> None:
    size = _SYMBOL_SIZE
    draw.line([(x, y), (x + size, y + size)], fill=color, width=4)
    draw.line([(x + size, y), (x, y + size)], fill=color, width=4)


def _mark_codes_line(result: QuestionPartResult) -> str:
    if not result.marks:
        return ""
    codes = []
    for mark in result.marks:
        codes.append(f"{mark.code}{'+' if mark.awarded else '-'}")
    return " ".join(codes)


def annotate_page(
    image_path: str | Path,
    transcription: PageTranscription,
    results: list[QuestionPartResult],
    output_path: str | Path,
) -> Path:
    """Draws a mark and margin note next to each graded region, plus a page
    total, and saves the annotated page to output_path. Regions with no
    matching result (e.g. rubric had no entry for them) are left unmarked.
    """
    image = Image.open(image_path).convert("RGB")
    width, height = image.size

    # Extend the canvas with a blank margin on the right for annotations,
    # since a scanned page's own margin is usually too narrow to write in.
    canvas = Image.new("RGB", (width + _MARGIN_WIDTH, height), color="white")
    canvas.paste(image, (0, 0))
    draw = ImageDraw.Draw(canvas)
    symbol_font = ImageFont.load_default(size=_SYMBOL_SIZE)
    note_font = ImageFont.load_default(size=15)

    results_by_key = {_region_key(r.question, r.part): r for r in results}

    total_score = 0
    total_max = 0
    for region in transcription.regions:
        result = results_by_key.get(_region_key(region.question, region.part))
        if result is None:
            continue

        total_score += result.score
        total_max += result.max_score

        anchor_y = int(region.bounding_box.y * height)
        margin_x = width + 8
        color = _color_for(result)

        if result.pending_clarification:
            draw.text((margin_x, anchor_y), "?", fill=color, font=symbol_font)
        elif result.max_score > 0 and result.score == result.max_score:
            _draw_tick(draw, margin_x, anchor_y, color)
        elif result.score == 0:
            _draw_cross(draw, margin_x, anchor_y, color)
        else:
            draw.text(
                (margin_x, anchor_y), f"{result.score}/{result.max_score}", fill=color, font=symbol_font
            )

        note_y = anchor_y + 30
        if result.pending_clarification and region.clarification_question:
            draw.text(
                (margin_x, note_y),
                region.clarification_question[:40],
                fill=_PENDING_COLOR,
                font=note_font,
            )
        else:
            draw.text((margin_x, note_y), _mark_codes_line(result), fill=_TEXT_COLOR, font=note_font)

    draw.text((10, 10), f"Total: {total_score}/{total_max}", fill=_TEXT_COLOR, font=symbol_font)

    output_path = Path(output_path)
    canvas.save(output_path)
    return output_path
