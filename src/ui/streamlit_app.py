"""Streamlit test harness for the backend API.

This is *not* the product UI -- per PLAN.md the real client is the static
web app at src/webapp/static, served by the backend itself at /app. This
harness exists purely so the backend pipeline (auth, scheme upload,
transcription, grading, annotation, the clarification loop, and the
student/progress endpoints) can be exercised and eyeballed end-to-end over
HTTP, the same way any other API client would call it -- no backend modules
are imported directly.

The "Web app preview" tab embeds the real web app in an iframe so its actual
pages (not a Streamlit re-implementation of them) can be visually reviewed
from inside this same harness -- useful since the web app's own login page
means it can't otherwise be reached without a separate browser tab.

Run the API first (`uvicorn src.main:app --reload`), then:
    streamlit run src/ui/streamlit_app.py
"""

import base64
import json

import httpx
import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(page_title="Grader API Test Harness", layout="wide")

_TIMEOUT = httpx.Timeout(120.0)  # transcription is a slow vision-LLM call


def _auth_headers() -> dict[str, str]:
    token = st.session_state.get("access_token")
    return {"Authorization": f"Bearer {token}"} if token else {}


def _api(method: str, path: str, **kwargs) -> httpx.Response:
    # `_test_client` lets tests point this at an in-process FastAPI app via
    # fastapi.testclient.TestClient instead of a real network connection;
    # unset in normal use, where httpx opens a real connection to backend_url.
    test_client = st.session_state.get("_test_client")
    if test_client is not None:
        return test_client.request(method, path, headers=_auth_headers(), **kwargs)
    with httpx.Client(base_url=st.session_state["backend_url"], timeout=_TIMEOUT) as client:
        return client.request(method, path, headers=_auth_headers(), **kwargs)


def _error_detail(resp: httpx.Response) -> str:
    try:
        return str(resp.json().get("detail", resp.text))
    except json.JSONDecodeError:
        return resp.text


def _logout() -> None:
    for key in ("access_token", "username", "email", "graded_page", "scheme_file", "page_file"):
        st.session_state.pop(key, None)


def _render_auth_sidebar() -> None:
    st.session_state.setdefault("backend_url", "http://localhost:8000")
    st.sidebar.text_input("Backend URL", key="backend_url")

    if st.session_state.get("access_token"):
        st.sidebar.success(f"Logged in as **{st.session_state['username']}**")
        if st.sidebar.button("Log out"):
            _logout()
            st.rerun()
        return

    login_tab, register_tab = st.sidebar.tabs(["Log in", "Register"])

    with login_tab:
        with st.form("login_form"):
            email = st.text_input("Email", key="login_email")
            password = st.text_input("Password", type="password", key="login_password")
            if st.form_submit_button("Log in") and email and password:
                resp = _api("POST", "/auth/login", json={"email": email, "password": password})
                if resp.status_code == 200:
                    st.session_state["access_token"] = resp.json()["access_token"]
                    me = _api("GET", "/auth/me")
                    if me.status_code == 200:
                        st.session_state["username"] = me.json()["username"]
                        st.session_state["email"] = me.json()["email"]
                    st.rerun()
                else:
                    st.error(_error_detail(resp))

    with register_tab:
        with st.form("register_form"):
            email = st.text_input("Email", key="register_email")
            username = st.text_input("Username", key="register_username")
            password = st.text_input("Password", type="password", key="register_password")
            if st.form_submit_button("Register") and email and username and password:
                resp = _api(
                    "POST",
                    "/auth/register",
                    json={"email": email, "username": username, "password": password},
                )
                if resp.status_code == 201:
                    st.success("Registered! Switch to Log in.")
                else:
                    st.error(_error_detail(resp))


def _resolve_clarification(region_index: int, student_answer: str) -> None:
    graded = st.session_state["graded_page"]
    transcription_json = json.dumps(
        {"page_number": graded["page_number"], "regions": graded["regions"]}
    )
    scheme_file = st.session_state["scheme_file"]
    page_file = st.session_state["page_file"]
    resp = _api(
        "POST",
        "/grading/pages/resolve-clarification",
        data={
            "region_index": str(region_index),
            "student_answer": student_answer,
            "transcription": transcription_json,
        },
        files={
            "scheme_pdf": (scheme_file["name"], scheme_file["bytes"], "application/pdf"),
            "page_image": (page_file["name"], page_file["bytes"], page_file["type"]),
        },
    )
    if resp.status_code == 200:
        st.session_state["graded_page"] = resp.json()
        st.rerun()
    else:
        st.error(_error_detail(resp))


def _render_graded_page() -> None:
    graded = st.session_state["graded_page"]

    st.subheader("Results")
    col1, col2 = st.columns([1, 2])
    col1.metric("Score", f"{graded['total_score']} / {graded['total_max_score']}")
    if graded["has_pending_clarifications"]:
        col2.warning("This page has regions awaiting student clarification.")
    else:
        col2.success("Fully graded, no pending clarifications.")

    st.table(
        [
            {
                "Question": r["label"],
                "Score": f"{r['score']} / {r['max_score']}",
                "Pending clarification": r["pending_clarification"],
                "Marks": ", ".join(
                    f"{m['code']} {'✓' if m['awarded'] else '✗'}" for m in r["marks"]
                ),
            }
            for r in graded["results"]
        ]
    )

    st.image(
        base64.b64decode(graded["annotated_image_base64"]),
        caption=f"Annotated page {graded['page_number']}",
    )

    if graded["feedback"]:
        st.subheader("Feedback")
        for item in graded["feedback"]:
            with st.expander(f"{item['label']} — {item['topic_label']}"):
                for note in item["why_notes"]:
                    st.markdown(f"- {note}")
                st.markdown("**Study tips:**")
                for tip in item["study_tips"]:
                    st.markdown(f"- {tip}")
                st.markdown("**Practice questions:**")
                for resource in item["practice_resources"]:
                    st.markdown(f"- [{resource['label']}]({resource['url']})")

    pending_regions = [
        (i, region) for i, region in enumerate(graded["regions"]) if region["needs_clarification"]
    ]
    if pending_regions:
        st.subheader("Clarifications needed")
        for idx, region in pending_regions:
            label = f"{region['question']}{region['part'] or ''}"
            st.markdown(f"**{label}** — {region['clarification_question']}")
            answer = st.text_input("Your answer", key=f"clarify_answer_{idx}")
            if st.button("Resolve", key=f"resolve_button_{idx}") and answer:
                _resolve_clarification(idx, answer)


def _render_grading_tab() -> None:
    st.subheader("1. Upload scheme + scanned page")
    scheme_upload = st.file_uploader("Mark scheme PDF", type="pdf")
    page_upload = st.file_uploader("Scanned page image", type=["png", "jpg", "jpeg", "webp"])
    page_number = st.number_input("Page number", min_value=1, value=1, step=1)

    if st.button("Grade page", disabled=not (scheme_upload and page_upload)):
        with st.spinner("Transcribing + grading -- this can take a while..."):
            resp = _api(
                "POST",
                "/grading/pages",
                data={"page_number": str(int(page_number))},
                files={
                    "scheme_pdf": (scheme_upload.name, scheme_upload.getvalue(), "application/pdf"),
                    "page_image": (page_upload.name, page_upload.getvalue(), page_upload.type),
                },
            )
        if resp.status_code == 200:
            st.session_state["graded_page"] = resp.json()
            st.session_state["scheme_file"] = {
                "name": scheme_upload.name,
                "bytes": scheme_upload.getvalue(),
            }
            st.session_state["page_file"] = {
                "name": page_upload.name,
                "bytes": page_upload.getvalue(),
                "type": page_upload.type,
            }
        else:
            st.error(_error_detail(resp))

    if "graded_page" in st.session_state:
        _render_graded_page()


def _render_goals_tab() -> None:
    st.subheader("Exam countdown")
    current = _api("GET", "/student/exam-date")
    existing_date = current.json().get("exam_date") if current.status_code == 200 else None
    exam_date = st.date_input("Exam date", value=existing_date)
    if st.button("Save exam date"):
        resp = _api("PUT", "/student/exam-date", json={"exam_date": exam_date.isoformat()})
        if resp.status_code == 200:
            days = resp.json()["days_remaining"]
            st.success(f"Saved. {days} days remaining.")
        else:
            st.error(_error_detail(resp))

    st.subheader("Set a goal")
    goal_type = st.selectbox("Goal type", ["weekly_papers", "target_mark"])
    payload = {"goal_type": goal_type}
    if goal_type == "weekly_papers":
        payload["weekly_target"] = st.number_input("Papers per week", min_value=1, value=3, step=1)
    else:
        payload["target_mark"] = st.number_input("Target mark", min_value=0.0, value=70.0)
        payload["is_percentage"] = st.checkbox("Percentage", value=True)
        payload["target_paper_count"] = st.number_input(
            "Averaged over next N papers", min_value=1, value=5, step=1
        )
    if st.button("Save goal"):
        resp = _api("POST", "/student/goals", json=payload)
        if resp.status_code == 201:
            st.success("Goal saved.")
        else:
            st.error(_error_detail(resp))

    st.subheader("Active goals")
    resp = _api("GET", "/student/goals")
    if resp.status_code == 200 and resp.json():
        st.table(resp.json())
    else:
        st.caption("No active goals yet.")


def _render_attempts_tab() -> None:
    st.subheader("Log a completed paper")
    year = st.number_input("Year", min_value=2000, max_value=2100, value=2024, step=1)
    variant = st.number_input("Variant", min_value=1, value=2, step=1)
    score = st.number_input("Score", min_value=0.0, value=0.0)
    max_score = st.number_input("Max score", min_value=0.0, value=50.0)
    if st.button("Log attempt"):
        resp = _api(
            "POST",
            "/student/attempts",
            json={
                "year": int(year),
                "variant": int(variant),
                "score": score,
                "max_score": max_score,
            },
        )
        if resp.status_code == 201:
            st.success("Attempt logged.")
        else:
            st.error(_error_detail(resp))

    st.subheader("History")
    resp = _api("GET", "/student/attempts")
    if resp.status_code == 200 and resp.json():
        st.table(resp.json())
    else:
        st.caption("No attempts logged yet.")


_PREVIEW_WIDTHS = {"Mobile (390px)": 390, "Tablet (768px)": 768, "Desktop (1200px)": 1200}


def _render_webapp_preview_tab() -> None:
    st.caption(
        "Live embed of the real web app (src/webapp/static) at /app -- this is "
        "the actual product UI rendering, not a Streamlit re-implementation of "
        "it. It has its own separate login (a browser session against the same "
        "backend), independent of the harness login in the sidebar."
    )
    width_label = st.radio(
        "Viewport width", list(_PREVIEW_WIDTHS), horizontal=True, key="preview_width_label"
    )
    if st.button("Reload preview"):
        st.session_state["preview_reload"] = st.session_state.get("preview_reload", 0) + 1

    reload_token = st.session_state.get("preview_reload", 0)
    preview_url = f"{st.session_state['backend_url']}/app/?_preview={reload_token}"
    components.iframe(preview_url, width=_PREVIEW_WIDTHS[width_label], height=850, scrolling=True)


def main() -> None:
    st.title("Grader API Test Harness")
    _render_auth_sidebar()

    if not st.session_state.get("access_token"):
        st.info("Log in or register from the sidebar to exercise the backend pipeline.")
        st.divider()
        _render_webapp_preview_tab()
        return

    grading_tab, goals_tab, attempts_tab, preview_tab = st.tabs(
        ["Grade a page", "Goals & progress", "Attempt history", "Web app preview"]
    )
    with grading_tab:
        _render_grading_tab()
    with goals_tab:
        _render_goals_tab()
    with attempts_tab:
        _render_attempts_tab()
    with preview_tab:
        _render_webapp_preview_tab()


main()
