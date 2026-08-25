from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import src.auth.models  # noqa: F401  registers User with Base.metadata
import src.student.models  # noqa: F401  registers Goal, PaperAttempt
from src.db import Base, get_db
from src.main import app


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


def test_exam_date_set_get_and_clear(client, auth_headers):
    target = date.today() + timedelta(days=30)
    resp = client.put("/student/exam-date", json={"exam_date": target.isoformat()}, headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["exam_date"] == target.isoformat()
    assert body["days_remaining"] == 30

    resp = client.get("/student/exam-date", headers=auth_headers)
    assert resp.json()["days_remaining"] == 30

    resp = client.put("/student/exam-date", json={"exam_date": None}, headers=auth_headers)
    assert resp.json() == {"exam_date": None, "days_remaining": None}


def test_weekly_goal_progress(client, auth_headers):
    resp = client.post(
        "/student/goals",
        json={"goal_type": "weekly_papers", "weekly_target": 3},
        headers=auth_headers,
    )
    assert resp.status_code == 201
    assert resp.json()["is_active"] is True

    client.post(
        "/student/attempts",
        json={"year": 2024, "variant": 1, "score": 40, "max_score": 50},
        headers=auth_headers,
    )

    resp = client.get("/student/goals", headers=auth_headers)
    assert resp.status_code == 200
    [goal] = resp.json()
    assert goal["papers_this_week"] == 1
    assert goal["weekly_target"] == 3


def test_target_mark_goal_progress(client, auth_headers):
    client.post(
        "/student/goals",
        json={
            "goal_type": "target_mark",
            "target_mark": 80,
            "is_percentage": True,
            "target_paper_count": 2,
        },
        headers=auth_headers,
    )

    client.post(
        "/student/attempts",
        json={"year": 2024, "variant": 1, "score": 40, "max_score": 50},
        headers=auth_headers,
    )
    client.post(
        "/student/attempts",
        json={"year": 2024, "variant": 2, "score": 45, "max_score": 50},
        headers=auth_headers,
    )

    resp = client.get("/student/goals", headers=auth_headers)
    [goal] = resp.json()
    assert goal["papers_logged"] == 2
    assert goal["target_paper_count"] == 2
    assert goal["current_average_mark"] == pytest.approx(85.0)
    assert goal["target_mark"] == 80


def test_new_goal_deactivates_previous_of_same_type(client, auth_headers):
    client.post(
        "/student/goals",
        json={"goal_type": "weekly_papers", "weekly_target": 2},
        headers=auth_headers,
    )
    client.post(
        "/student/goals",
        json={"goal_type": "weekly_papers", "weekly_target": 5},
        headers=auth_headers,
    )

    resp = client.get("/student/goals", headers=auth_headers)
    goals = resp.json()
    assert len(goals) == 1
    assert goals[0]["goal"]["weekly_target"] == 5


def test_weekly_goal_requires_weekly_target(client, auth_headers):
    resp = client.post("/student/goals", json={"goal_type": "weekly_papers"}, headers=auth_headers)
    assert resp.status_code == 422


def test_target_mark_goal_requires_fields(client, auth_headers):
    resp = client.post(
        "/student/goals", json={"goal_type": "target_mark", "target_mark": 80}, headers=auth_headers
    )
    assert resp.status_code == 422


def test_attempt_score_must_be_within_range(client, auth_headers):
    resp = client.post(
        "/student/attempts",
        json={"year": 2024, "variant": 1, "score": 60, "max_score": 50},
        headers=auth_headers,
    )
    assert resp.status_code == 422


def test_goals_and_attempts_require_auth(client):
    assert client.get("/student/goals").status_code == 401
    assert client.get("/student/attempts").status_code == 401
