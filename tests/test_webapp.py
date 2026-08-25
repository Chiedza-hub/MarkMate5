from fastapi.testclient import TestClient

from src.main import app


def test_root_redirects_to_webapp():
    with TestClient(app, follow_redirects=False) as client:
        resp = client.get("/")

    assert resp.status_code in (302, 307)
    assert resp.headers["location"] == "/app/"


def test_webapp_serves_index_html():
    with TestClient(app) as client:
        resp = client.get("/app/")

    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    assert "Paper 5 Grader" in resp.text


def test_webapp_serves_static_js_and_css():
    with TestClient(app) as client:
        js_resp = client.get("/app/app.js")
        css_resp = client.get("/app/app.css")

    assert js_resp.status_code == 200
    assert css_resp.status_code == 200
