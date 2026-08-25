from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from src.auth.router import router as auth_router
from src.db import init_db
from src.grading.router import router as grading_router
from src.student.router import router as student_router

_WEBAPP_STATIC_DIR = Path(__file__).resolve().parent / "webapp" / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Cambridge Paper 5 Grader API", lifespan=lifespan)
app.include_router(auth_router)
app.include_router(student_router)
app.include_router(grading_router)

# The responsive web app (PLAN.md: web app + browser camera upload, replacing
# the earlier native-mobile-app plan) is a static JS client calling the JSON
# API above with fetch -- no server-side templating needed. Mounted under
# /app rather than "/" so it can't shadow the API's own root-level routes.
app.mount("/app", StaticFiles(directory=_WEBAPP_STATIC_DIR, html=True), name="webapp")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse(url="/app/")
