import base64
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import src.auth.models  # noqa: F401  registers User with Base.metadata
import src.student.models  # noqa: F401  registers Goal, PaperAttempt
from src.db import Base, get_db
from src.main import app

# Deliberately not in test_grading_router.py: that module is skipped whenever
# the real (gitignored, copyrighted) mark scheme fixture is missing, but
# split-script-pdf doesn't need a mark scheme at all -- it should always run.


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


def _make_pdf_bytes(page_count=2):
    images = [Image.new("RGB", (200, 300), "white") for _ in range(page_count)]
    buffer = BytesIO()
    images[0].save(buffer, format="PDF", save_all=True, append_images=images[1:])
    return buffer.getvalue()


def test_split_script_pdf_returns_one_page_per_pdf_page(client, auth_headers):
    resp = client.post(
        "/grading/split-script-pdf",
        headers=auth_headers,
        files={"script_pdf": ("script.pdf", _make_pdf_bytes(3), "application/pdf")},
    )

    assert resp.status_code == 200
    pages = resp.json()["pages"]
    assert len(pages) == 3
    for page_b64 in pages:
        assert base64.b64decode(page_b64)[:8] == b"\x89PNG\r\n\x1a\n"


def test_split_script_pdf_requires_auth(client):
    resp = client.post(
        "/grading/split-script-pdf",
        files={"script_pdf": ("script.pdf", _make_pdf_bytes(1), "application/pdf")},
    )
    assert resp.status_code == 401


def test_split_script_pdf_rejects_non_pdf(client, auth_headers):
    resp = client.post(
        "/grading/split-script-pdf",
        headers=auth_headers,
        files={"script_pdf": ("script.txt", b"not a pdf", "text/plain")},
    )
    assert resp.status_code == 400


def test_split_script_pdf_rejects_unreadable_pdf(client, auth_headers):
    resp = client.post(
        "/grading/split-script-pdf",
        headers=auth_headers,
        files={"script_pdf": ("script.pdf", b"not really a pdf", "application/pdf")},
    )
    assert resp.status_code == 422
