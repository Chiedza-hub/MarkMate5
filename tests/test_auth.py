import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import src.auth.models  # noqa: F401  registers User with Base.metadata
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


def register(client, email="student@example.com", username="student1", password="correcthorse"):
    return client.post(
        "/auth/register", json={"email": email, "username": username, "password": password}
    )


def test_register_and_login(client):
    resp = register(client)
    assert resp.status_code == 201
    body = resp.json()
    assert body["email"] == "student@example.com"
    assert body["username"] == "student1"
    assert "password" not in body

    resp = client.post(
        "/auth/login", json={"email": "student@example.com", "password": "correcthorse"}
    )
    assert resp.status_code == 200
    token = resp.json()["access_token"]

    resp = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    assert resp.json()["username"] == "student1"


def test_duplicate_email_rejected(client):
    assert register(client).status_code == 201
    resp = register(client, username="anotheruser")
    assert resp.status_code == 409


def test_duplicate_username_rejected(client):
    assert register(client).status_code == 201
    resp = register(client, email="other@example.com")
    assert resp.status_code == 409


def test_login_wrong_password_rejected(client):
    register(client)
    resp = client.post(
        "/auth/login", json={"email": "student@example.com", "password": "wrongpassword"}
    )
    assert resp.status_code == 401


def test_me_requires_token(client):
    resp = client.get("/auth/me")
    assert resp.status_code == 401


def test_short_password_rejected(client):
    resp = register(client, password="short")
    assert resp.status_code == 422
