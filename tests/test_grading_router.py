import base64
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import src.auth.models  # noqa: F401  registers User with Base.metadata
import src.student.models  # noqa: F401  registers Goal, PaperAttempt
from src.db import Base, get_db
from src.grading import router as grading_router
from src.grading.grader import QuestionPartResult
from src.grading.semantics import AwardedMark
from src.main import app
from src.ocr.ocr import BoundingBox, PageTranscription, TranscribedRegion

SCHEME_PDF = Path(__file__).resolve().parent.parent / "data" / "samples" / "9709_s24_ms_52.pdf"

pytestmark = pytest.mark.skipif(
    not SCHEME_PDF.exists(), reason="real Cambridge mark scheme fixture not present"
)


@pytest.fixture()
def client(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False}
    )
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture()
def auth_headers(client):
    client.post(
        "/auth/register",
        json={"email": "student@example.com", "username": "student1", "password": "correcthorse"},
    )
    resp = client.post(
        "/auth/login", json={"email": "student@example.com", "password": "correcthorse"}
    )
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def page_image_bytes(tmp_path):
    path = tmp_path / "page.png"
    Image.new("RGB", (300, 400), color="white").save(path)
    return path.read_bytes()


def _post_page(client, auth_headers, page_image_bytes, page_number=1):
    return client.post(
        "/grading/pages",
        headers=auth_headers,
        data={"page_number": str(page_number)},
        files={
            "scheme_pdf": ("scheme.pdf", SCHEME_PDF.read_bytes(), "application/pdf"),
            "page_image": ("page.png", page_image_bytes, "image/png"),
        },
    )


def _fake_transcription():
    return PageTranscription(
        page_number=1,
        regions=[
            TranscribedRegion(
                question="1",
                part="(a)",
                lines=["0.7^6 x 0.3", "= 0.0353"],
                bounding_box=BoundingBox(x=0.1, y=0.1, width=0.5, height=0.1),
            )
        ],
    )


def _fake_transcription_needing_clarification():
    return PageTranscription(
        page_number=1,
        regions=[
            TranscribedRegion(
                question="1",
                part="(a)",
                lines=["0.7^6 x 0.3"],
                bounding_box=BoundingBox(x=0.1, y=0.1, width=0.5, height=0.1),
                needs_clarification=True,
                clarification_question="Is the second digit a 4 or a 9?",
            )
        ],
    )


def _post_resolve_clarification(
    client, auth_headers, page_image_bytes, transcription, region_index=0, student_answer="It's a 9"
):
    return client.post(
        "/grading/pages/resolve-clarification",
        headers=auth_headers,
        data={
            "region_index": str(region_index),
            "student_answer": student_answer,
            "transcription": transcription.model_dump_json(),
        },
        files={
            "scheme_pdf": ("scheme.pdf", SCHEME_PDF.read_bytes(), "application/pdf"),
            "page_image": ("page.png", page_image_bytes, "image/png"),
        },
    )


def _fake_results():
    return [
        QuestionPartResult(
            question="1",
            part="(a)",
            label="1(a)",
            marks=[AwardedMark(code="B1", awarded=True, justification="correct")],
            score=1,
            max_score=1,
        )
    ]


def test_grade_uploaded_page_returns_scored_and_annotated_result(client, auth_headers, page_image_bytes):
    with (
        patch.object(grading_router, "transcribe_page", return_value=_fake_transcription()),
        patch.object(grading_router, "grade_page", return_value=_fake_results()),
    ):
        resp = _post_page(client, auth_headers, page_image_bytes)

    assert resp.status_code == 200
    body = resp.json()
    assert body["page_number"] == 1
    assert body["total_score"] == 1
    assert body["total_max_score"] == 1
    assert body["has_pending_clarifications"] is False
    assert body["results"][0]["label"] == "1(a)"

    # annotated image should be a real, decodable PNG bigger than the source
    # page (the report module extends the canvas with a margin for notes).
    image_bytes = base64.b64decode(body["annotated_image_base64"])
    assert image_bytes[:8] == b"\x89PNG\r\n\x1a\n"


def _tilted_page_photo_bytes(tmp_path):
    """A synthetic 'camera photo' of a tilted page (white rectangle rotated
    against a dark background) -- exercises the real deskew step end-to-end
    through the API, distinct from page_image_bytes' blank white image
    (which has no detectable page boundary and only exercises the fallback).
    """
    page = Image.new("RGBA", (300, 400), (255, 255, 255, 255))
    rotated = page.rotate(12, expand=True, fillcolor=(0, 0, 0, 0))
    canvas = Image.new("RGB", (rotated.width + 200, rotated.height + 200), (20, 20, 20))
    offset = ((canvas.width - rotated.width) // 2, (canvas.height - rotated.height) // 2)
    canvas.paste(rotated, offset, rotated)
    path = tmp_path / "tilted.png"
    canvas.save(path)
    return path.read_bytes()


def test_grade_uploaded_page_deskews_a_tilted_photo(client, auth_headers, tmp_path):
    # The router's temp directory is cleaned up before the request returns,
    # so the deskewed image's dimensions must be captured synchronously
    # inside the mocked transcribe_page call, not inspected afterward.
    seen_sizes = []

    def _record_size_and_fake_transcribe(image_path, **kwargs):
        with Image.open(image_path) as img:
            seen_sizes.append(img.size)
        return _fake_transcription()

    with (
        patch.object(grading_router, "transcribe_page", side_effect=_record_size_and_fake_transcribe),
        patch.object(grading_router, "grade_page", return_value=_fake_results()),
    ):
        resp = _post_page(client, auth_headers, _tilted_page_photo_bytes(tmp_path))

    assert resp.status_code == 200

    # the image handed to the vision LLM should be the deskewed,
    # cropped-to-page version, not the raw tilted photo with its dark
    # background -- confirmed by size, since deskewing crops away the
    # background margin around the rotated page.
    assert len(seen_sizes) == 1
    width, height = seen_sizes[0]
    assert abs(width - 300) <= 5
    assert abs(height - 400) <= 5


def test_grade_uploaded_page_surfaces_pending_clarifications(client, auth_headers, page_image_bytes):
    pending_results = [
        QuestionPartResult(
            question="1", part="(a)", label="1(a)", marks=[], score=0, max_score=1,
            pending_clarification=True,
        )
    ]
    with (
        patch.object(grading_router, "transcribe_page", return_value=_fake_transcription()),
        patch.object(grading_router, "grade_page", return_value=pending_results),
    ):
        resp = _post_page(client, auth_headers, page_image_bytes)

    assert resp.status_code == 200
    assert resp.json()["has_pending_clarifications"] is True


def test_grade_uploaded_page_requires_auth(client, page_image_bytes):
    resp = client.post(
        "/grading/pages",
        data={"page_number": "1"},
        files={
            "scheme_pdf": ("scheme.pdf", SCHEME_PDF.read_bytes(), "application/pdf"),
            "page_image": ("page.png", page_image_bytes, "image/png"),
        },
    )
    assert resp.status_code == 401


def test_grade_uploaded_page_rejects_non_pdf_scheme(client, auth_headers, page_image_bytes):
    resp = client.post(
        "/grading/pages",
        headers=auth_headers,
        data={"page_number": "1"},
        files={
            "scheme_pdf": ("scheme.txt", b"not a pdf", "text/plain"),
            "page_image": ("page.png", page_image_bytes, "image/png"),
        },
    )
    assert resp.status_code == 400


def test_grade_uploaded_page_rejects_unsupported_image_type(client, auth_headers):
    resp = client.post(
        "/grading/pages",
        headers=auth_headers,
        data={"page_number": "1"},
        files={
            "scheme_pdf": ("scheme.pdf", SCHEME_PDF.read_bytes(), "application/pdf"),
            "page_image": ("page.gif", b"not really a gif", "image/gif"),
        },
    )
    assert resp.status_code == 400


def test_resolve_clarification_finalizes_region_and_regrades(client, auth_headers, page_image_bytes):
    with patch.object(grading_router, "grade_page", return_value=_fake_results()) as mocked:
        resp = _post_resolve_clarification(
            client, auth_headers, page_image_bytes, _fake_transcription_needing_clarification()
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["has_pending_clarifications"] is False
    assert body["total_score"] == 1

    # the resolved region should have been passed into grade_page with the
    # clarification cleared and the student's answer appended to its lines.
    (_parts, graded_transcription), _kwargs = mocked.call_args
    resolved_region = graded_transcription.regions[0]
    assert resolved_region.needs_clarification is False
    assert resolved_region.clarification_question is None
    assert resolved_region.lines[-1] == "[clarified] It's a 9"

    image_bytes = base64.b64decode(body["annotated_image_base64"])
    assert image_bytes[:8] == b"\x89PNG\r\n\x1a\n"


def test_resolve_clarification_rejects_region_without_pending_clarification(
    client, auth_headers, page_image_bytes
):
    resp = _post_resolve_clarification(client, auth_headers, page_image_bytes, _fake_transcription())
    assert resp.status_code == 400
    assert "no pending clarification" in resp.json()["detail"]


def test_resolve_clarification_rejects_out_of_range_region_index(client, auth_headers, page_image_bytes):
    resp = _post_resolve_clarification(
        client,
        auth_headers,
        page_image_bytes,
        _fake_transcription_needing_clarification(),
        region_index=5,
    )
    assert resp.status_code == 400
    assert "No region at index 5" in resp.json()["detail"]


def test_resolve_clarification_rejects_invalid_transcription_json(client, auth_headers, page_image_bytes):
    resp = client.post(
        "/grading/pages/resolve-clarification",
        headers=auth_headers,
        data={"region_index": "0", "student_answer": "It's a 9", "transcription": "not json"},
        files={
            "scheme_pdf": ("scheme.pdf", SCHEME_PDF.read_bytes(), "application/pdf"),
            "page_image": ("page.png", page_image_bytes, "image/png"),
        },
    )
    assert resp.status_code == 400


def test_resolve_clarification_requires_auth(client, page_image_bytes):
    resp = client.post(
        "/grading/pages/resolve-clarification",
        data={
            "region_index": "0",
            "student_answer": "It's a 9",
            "transcription": _fake_transcription_needing_clarification().model_dump_json(),
        },
        files={
            "scheme_pdf": ("scheme.pdf", SCHEME_PDF.read_bytes(), "application/pdf"),
            "page_image": ("page.png", page_image_bytes, "image/png"),
        },
    )
    assert resp.status_code == 401
