"""API endpoint wiring the full grading pipeline together: parse the uploaded
mark scheme, deskew + transcribe the uploaded page image, grade it against
the rubric, render the annotated page, and build per-question feedback --
steps 1, 3, 4, 5, and 6 of the MVP pipeline in PLAN.md, composed into a
single request.

The main endpoint grades one page at a time and does not itself log a
PaperAttempt -- a full script can span many pages, so the client aggregates
scores across page calls and logs the finished attempt via the existing
POST /student/attempts endpoint once every page has been graded.
POST /split-script-pdf is a companion endpoint for students who scan/export
their whole script as one PDF instead of photographing pages individually --
it only rasterizes PDF pages to images, so the client can feed each one into
POST /pages exactly as it would a camera photo.
"""

import base64
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, ValidationError

from src.auth.models import User
from src.auth.router import get_current_user
from src.feedback.mapper import QuestionFeedback, generate_page_feedback
from src.grading.grader import QuestionPartResult, grade_page
from src.grading.report import annotate_page
from src.ocr.ocr import PageTranscription, TranscribedRegion, resolve_clarification, transcribe_page
from src.ocr.preprocess import deskew_page_image, split_pdf_to_page_images
from src.parsing.marking_scheme_parser import QuestionPart, parse_marking_scheme

router = APIRouter(prefix="/grading", tags=["grading"])

_IMAGE_SUFFIXES = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class SplitPdfOut(BaseModel):
    pages: list[str]  # one base64-encoded PNG per PDF page, in page order


class GradedPageOut(BaseModel):
    page_number: int
    regions: list[TranscribedRegion]
    results: list[QuestionPartResult]
    feedback: list[QuestionFeedback]
    total_score: int
    total_max_score: int
    has_pending_clarifications: bool
    annotated_image_base64: str


def _require_scheme_pdf(scheme_pdf: UploadFile) -> None:
    if scheme_pdf.content_type != "application/pdf":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "scheme_pdf must be a PDF")


def _require_page_image(page_image: UploadFile) -> str:
    if page_image.content_type not in _IMAGE_SUFFIXES:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"page_image must be one of {sorted(_IMAGE_SUFFIXES)}",
        )
    return _IMAGE_SUFFIXES[page_image.content_type]


def _prepare_page_image(page_image: UploadFile, tmp: Path, image_suffix: str) -> Path:
    """Writes the uploaded page image to disk and deskews it -- called
    identically from POST /pages and POST /pages/resolve-clarification (same
    input bytes in, deterministic transform) so both endpoints annotate onto
    the same corrected image whose geometry matches the bounding boxes the
    transcription step saw. deskew_page_image's fallback can return the
    original bytes verbatim in a different format than a successful warp (PNG
    only on an actual transform), so the file extension tracks the real
    encoded content rather than assuming PNG.
    """
    raw_path = tmp / f"page_raw{image_suffix}"
    raw_path.write_bytes(page_image.file.read())

    processed = deskew_page_image(raw_path)
    suffix = ".png" if processed.startswith(_PNG_MAGIC) else image_suffix
    image_path = tmp / f"page{suffix}"
    image_path.write_bytes(processed)
    return image_path


def _parse_scheme(scheme_path: Path) -> list[QuestionPart]:
    parts = parse_marking_scheme(scheme_path)
    if not parts:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Could not find any question parts in the uploaded mark scheme",
        )
    return parts


def _grade_and_annotate(
    parts: list[QuestionPart], transcription: PageTranscription, image_path: Path, tmp: Path
) -> GradedPageOut:
    results = grade_page(parts, transcription)
    feedback = generate_page_feedback(parts, results)

    annotated_path = tmp / "annotated.png"
    annotate_page(image_path, transcription, results, annotated_path)
    annotated_b64 = base64.standard_b64encode(annotated_path.read_bytes()).decode("utf-8")

    return GradedPageOut(
        page_number=transcription.page_number,
        regions=transcription.regions,
        results=results,
        feedback=feedback,
        total_score=sum(r.score for r in results),
        total_max_score=sum(r.max_score for r in results),
        has_pending_clarifications=any(r.pending_clarification for r in results),
        annotated_image_base64=annotated_b64,
    )


@router.post("/pages", response_model=GradedPageOut)
def grade_uploaded_page(
    page_number: int = Form(...),
    scheme_pdf: UploadFile = File(...),
    page_image: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
) -> GradedPageOut:
    _require_scheme_pdf(scheme_pdf)
    image_suffix = _require_page_image(page_image)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)

        scheme_path = tmp / "scheme.pdf"
        scheme_path.write_bytes(scheme_pdf.file.read())

        image_path = _prepare_page_image(page_image, tmp, image_suffix)

        parts = _parse_scheme(scheme_path)
        transcription = transcribe_page(image_path, page_number=page_number)
        return _grade_and_annotate(parts, transcription, image_path, tmp)


@router.post("/split-script-pdf", response_model=SplitPdfOut)
def split_script_pdf(
    script_pdf: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
) -> SplitPdfOut:
    """Rasterizes an uploaded PDF of a student's handwritten script into one
    PNG page image per PDF page, so a scanned/exported PDF can feed into the
    same per-page pipeline (POST /pages) built for camera photos -- the
    client treats each returned page exactly like a camera-captured image.
    """
    if script_pdf.content_type != "application/pdf":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "script_pdf must be a PDF")

    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_path = Path(tmpdir) / "script.pdf"
        pdf_path.write_bytes(script_pdf.file.read())

        try:
            page_images = split_pdf_to_page_images(pdf_path)
        except Exception as exc:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY, f"Could not read script_pdf: {exc}"
            ) from exc

    if not page_images:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "script_pdf has no pages")

    return SplitPdfOut(pages=[base64.standard_b64encode(img).decode("utf-8") for img in page_images])


@router.post("/pages/resolve-clarification", response_model=GradedPageOut)
def resolve_page_clarification(
    region_index: int = Form(...),
    student_answer: str = Form(...),
    transcription: str = Form(...),
    scheme_pdf: UploadFile = File(...),
    page_image: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
) -> GradedPageOut:
    """Finalizes one clarification-flagged region with the student's answer
    and re-runs grading + annotation. Mirrors the stateless design of
    POST /pages: the caller re-sends the scheme PDF, page image, and the
    transcription it got back from /pages (with the student's answer for one
    region) rather than the server holding any in-progress page state.
    """
    _require_scheme_pdf(scheme_pdf)
    image_suffix = _require_page_image(page_image)

    try:
        parsed_transcription = PageTranscription.model_validate_json(transcription)
    except ValidationError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Invalid transcription: {exc}") from exc

    if not 0 <= region_index < len(parsed_transcription.regions):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"No region at index {region_index}")

    try:
        resolve_clarification(parsed_transcription, region_index, student_answer)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)

        scheme_path = tmp / "scheme.pdf"
        scheme_path.write_bytes(scheme_pdf.file.read())

        image_path = _prepare_page_image(page_image, tmp, image_suffix)

        parts = _parse_scheme(scheme_path)
        return _grade_and_annotate(parts, parsed_transcription, image_path, tmp)
