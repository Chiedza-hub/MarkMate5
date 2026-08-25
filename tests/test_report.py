from PIL import Image

from src.grading.grader import QuestionPartResult
from src.grading.report import _MARGIN_WIDTH, annotate_page
from src.grading.semantics import AwardedMark
from src.ocr.ocr import BoundingBox, PageTranscription, TranscribedRegion


def _region(question, part, y):
    return TranscribedRegion(
        question=question,
        part=part,
        lines=["some working"],
        bounding_box=BoundingBox(x=0.1, y=y, width=0.5, height=0.1),
    )


def _pending_region(question, part, y, clarification="Is this a 4 or a 9?"):
    return TranscribedRegion(
        question=question,
        part=part,
        lines=["some working"],
        bounding_box=BoundingBox(x=0.1, y=y, width=0.5, height=0.1),
        needs_clarification=True,
        clarification_question=clarification,
    )


def _result(question, part, score, max_score, marks=None, pending=False):
    return QuestionPartResult(
        question=question,
        part=part,
        label=f"{question}{part or ''}",
        marks=marks or [],
        score=score,
        max_score=max_score,
        pending_clarification=pending,
    )


def _most_inked_pixel(image, x0, y0, x1, y1):
    """Returns the pixel in the given box furthest from white -- i.e. actual
    drawn ink rather than background -- so tests don't need to know exact
    font-rendering positions.
    """
    best = (255, 255, 255)
    best_distance = 0
    for x in range(x0, x1):
        for y in range(y0, y1):
            pixel = image.getpixel((x, y))
            distance = sum(255 - c for c in pixel)
            if distance > best_distance:
                best_distance = distance
                best = pixel
    return best


def test_annotate_page_extends_canvas_by_margin_width(tmp_path):
    src = tmp_path / "page.png"
    Image.new("RGB", (200, 300), color="white").save(src)
    out = tmp_path / "annotated.png"

    transcription = PageTranscription(page_number=1, regions=[])
    annotate_page(src, transcription, [], out)

    annotated = Image.open(out)
    assert annotated.size == (200 + _MARGIN_WIDTH, 300)


def test_full_marks_region_gets_green_tick(tmp_path):
    src = tmp_path / "page.png"
    Image.new("RGB", (200, 400), color="white").save(src)
    out = tmp_path / "annotated.png"

    transcription = PageTranscription(page_number=1, regions=[_region("1", "(a)", y=0.1)])
    results = [_result("1", "(a)", score=1, max_score=1)]

    annotate_page(src, transcription, results, out)
    annotated = Image.open(out)

    ink = _most_inked_pixel(annotated, 200, 40, 200 + _MARGIN_WIDTH, 75)
    assert ink[1] > ink[0] and ink[1] > ink[2]  # green channel dominates


def test_zero_marks_region_gets_red_cross(tmp_path):
    src = tmp_path / "page.png"
    Image.new("RGB", (200, 400), color="white").save(src)
    out = tmp_path / "annotated.png"

    transcription = PageTranscription(page_number=1, regions=[_region("2", "(b)", y=0.3)])
    results = [_result("2", "(b)", score=0, max_score=2)]

    annotate_page(src, transcription, results, out)
    annotated = Image.open(out)

    ink = _most_inked_pixel(annotated, 200, 118, 200 + _MARGIN_WIDTH, 153)
    assert ink[0] > ink[1] and ink[0] > ink[2]  # red channel dominates


def test_pending_clarification_region_gets_blue_marker(tmp_path):
    src = tmp_path / "page.png"
    Image.new("RGB", (200, 400), color="white").save(src)
    out = tmp_path / "annotated.png"

    transcription = PageTranscription(
        page_number=1, regions=[_pending_region("3", "(a)", y=0.5)]
    )
    results = [_result("3", "(a)", score=0, max_score=1, pending=True)]

    annotate_page(src, transcription, results, out)
    annotated = Image.open(out)

    ink = _most_inked_pixel(annotated, 200, 198, 200 + _MARGIN_WIDTH, 233)
    assert ink[2] > ink[0] and ink[2] > ink[1]  # blue channel dominates


def test_region_without_matching_result_is_skipped_without_error(tmp_path):
    src = tmp_path / "page.png"
    Image.new("RGB", (200, 400), color="white").save(src)
    out = tmp_path / "annotated.png"

    transcription = PageTranscription(page_number=1, regions=[_region("9", "(z)", y=0.1)])

    # No matching result for 9(z) -- should not raise.
    annotate_page(src, transcription, [], out)

    assert out.exists()


def test_mark_codes_shown_for_partial_credit(tmp_path):
    src = tmp_path / "page.png"
    Image.new("RGB", (200, 400), color="white").save(src)
    out = tmp_path / "annotated.png"

    transcription = PageTranscription(page_number=1, regions=[_region("4", "(a)", y=0.1)])
    results = [
        _result(
            "4",
            "(a)",
            score=1,
            max_score=2,
            marks=[
                AwardedMark(code="M1", awarded=True, justification="method shown"),
                AwardedMark(code="A1", awarded=False, justification="wrong final value"),
            ],
        )
    ]

    annotate_page(src, transcription, results, out)
    annotated = Image.open(out)

    # The mark-codes note line sits just below the symbol; some ink should be there.
    ink = _most_inked_pixel(annotated, 200, 70, 200 + _MARGIN_WIDTH, 95)
    assert ink != (255, 255, 255)
