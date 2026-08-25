"""Exercises the Streamlit test harness's own UI wiring (auth sidebar, tab
gating) against a real in-process FastAPI app via fastapi.testclient.TestClient
-- the app's `_test_client` hook exists for exactly this. Streamlit's
AppTest (as of streamlit==1.38) doesn't support driving file_uploader
widgets, so the grading-pipeline tab itself (upload -> grade ->
resolve-clarification) is exercised manually / by the backend's own tests
(test_grading_router.py) rather than here.
"""

import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from streamlit.testing.v1 import AppTest

import src.auth.models  # noqa: F401  registers User with Base.metadata
import src.student.models  # noqa: F401  registers Goal, PaperAttempt
from src.db import Base, get_db
from src.main import app

APP_PATH = Path(__file__).resolve().parent.parent / "src" / "ui" / "streamlit_app.py"


@pytest.fixture()
def test_client():
    # A file-backed sqlite DB, not ":memory:" -- an in-memory DB is scoped
    # per-connection, and the TestClient/app machinery opens more than one
    # connection, so tables created on one connection wouldn't be visible
    # on another.
    tmpdir = tempfile.mkdtemp()
    engine = create_engine(
        f"sqlite:///{tmpdir}/test.db", connect_args={"check_same_thread": False}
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


def _at(test_client) -> AppTest:
    at = AppTest.from_file(str(APP_PATH))
    at.session_state["_test_client"] = test_client
    return at


def _register(at: AppTest, email="student@example.com", username="student1", password="correcthorse"):
    reg_tab = at.sidebar.tabs[1]
    reg_tab.text_input(key="register_email").set_value(email)
    reg_tab.text_input(key="register_username").set_value(username)
    reg_tab.text_input(key="register_password").set_value(password)
    reg_tab.button[0].click().run()


def _login(at: AppTest, email="student@example.com", password="correcthorse"):
    login_tab = at.sidebar.tabs[0]
    login_tab.text_input(key="login_email").set_value(email)
    login_tab.text_input(key="login_password").set_value(password)
    login_tab.button[0].click().run()


def test_app_loads_and_shows_login_form_when_logged_out(test_client):
    at = _at(test_client)
    at.run()

    assert not at.exception
    assert [t.label for t in at.sidebar.tabs] == ["Log in", "Register"]
    assert "Log in or register" in at.info[0].value


def test_register_then_login_reveals_pipeline_tabs(test_client):
    at = _at(test_client)
    at.run()

    _register(at)
    assert not at.exception
    assert "Registered" in at.success[0].value

    _login(at)
    assert not at.exception
    assert at.session_state["access_token"]
    assert [t.label for t in at.tabs] == [
        "Grade a page",
        "Goals & progress",
        "Attempt history",
        "Web app preview",
    ]


def test_login_with_wrong_password_shows_error_and_stays_logged_out(test_client):
    at = _at(test_client)
    at.run()

    _register(at)
    _login(at, password="wrong-password")

    assert not at.exception
    assert at.error[0].value == "Incorrect email or password"
    assert "access_token" not in at.session_state


def test_log_out_clears_session_and_shows_login_form_again(test_client):
    at = _at(test_client)
    at.run()

    _register(at)
    _login(at)
    assert at.tabs  # logged in, pipeline tabs visible

    at.sidebar.button[0].click().run()  # "Log out"

    assert not at.exception
    assert "access_token" not in at.session_state
    assert [t.label for t in at.sidebar.tabs] == ["Log in", "Register"]
