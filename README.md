# MarkMate

MarkMate grades a photographed or scanned Cambridge International **9709 Paper 5
(Probability & Statistics 1)** script against the official Cambridge mark scheme,
annotates the page with marks and notes at each question, and gives the student
personalized feedback, study topics, and practice questions.

A student photographs (or uploads a PDF of) their handwritten script, uploads the
official mark scheme, and gets back a graded, annotated paper plus feedback —
end to end, with no manual marking.

## How it works

1. **Mark scheme ingestion** — the official Cambridge mark scheme PDF is parsed
   into a structured rubric per question/part (answer, mark codes such as
   M1/A1/B1, guidance).
2. **Script capture** — pages are added by camera photo or by uploading a single
   PDF of the whole script, which is rasterized page-by-page server-side.
3. **Deskew** — each page is straightened server-side (OpenCV edge detection +
   perspective warp) before transcription, correcting rotation and keystone
   distortion from a handheld photo.
4. **Handwriting transcription** — each page image is sent to a vision-capable
   LLM (Claude) to transcribe the handwritten working. When the model is unsure
   about a region, it asks the student directly to clarify rather than guessing.
5. **Grading** — transcribed working is matched against the parsed rubric,
   applying Cambridge-style partial credit (method/accuracy/follow-through marks)
   with tolerance-aware numeric comparison.
6. **Annotation** — ticks, crosses, and margin notes are drawn onto the original
   page at the location of each answer.
7. **Feedback** — each wrong or partial answer is mapped to a Paper 5 syllabus
   topic, with a note on why marks were lost, plus study tips and practice
   questions sourced from PapaCambridge's topical past-paper compilations.
8. **Progress tracking** — completed attempts are logged automatically (by year
   and variant) against the student's account, alongside any goals they've set.

See [`PLAN.md`](PLAN.md) for the full design rationale, architecture decisions,
and feature roadmap.

## Tech stack

- **Backend**: FastAPI + SQLAlchemy (SQLite by default), JWT auth (argon2 password
  hashing)
- **Web app**: static HTML/CSS/vanilla JS (`src/webapp/static`), served by the
  backend itself — no build step, no frontend framework
- **Transcription**: Anthropic Claude (vision)
- **Image processing**: OpenCV (deskew), pdfplumber/pypdfium2 (PDF parsing and
  rasterization), Pillow
- **Tests**: pytest

## Prerequisites

- Python 3.11+
- An [Anthropic API key](https://console.anthropic.com/) for handwriting
  transcription

## Setup

```bash
# 1. Clone the repo
git clone https://github.com/Chiedza-hub/MarkMate5.git
cd MarkMate5

# 2. Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment variables
cp .env.example .env
# then edit .env and fill in ANTHROPIC_API_KEY (see below)
```

### Environment variables

Create a `.env` file in the project root (or copy `.env.example` if present):

| Variable | Required | Default | Description |
|---|---|---|---|
| `ANTHROPIC_API_KEY` | Yes | — | Claude API key, used for vision-based handwriting transcription |
| `DATABASE_URL` | No | `sqlite:///./data/grader.db` | SQLAlchemy database URL |
| `JWT_SECRET_KEY` | No | `dev-secret-change-me` | Secret used to sign auth tokens — **set a real value outside local dev** |
| `JWT_ALGORITHM` | No | `HS256` | JWT signing algorithm |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | No | `60` | Access token lifetime in minutes |

## Running the app

Start the backend (which also serves the web app):

```bash
uvicorn src.main:app --reload
```

- Web app: [http://localhost:8000/app](http://localhost:8000/app)
- API docs (Swagger UI): [http://localhost:8000/docs](http://localhost:8000/docs)
- Health check: [http://localhost:8000/health](http://localhost:8000/health)

Register a student account from the web app's sign-up page, then use the Grade
page to add pages (camera photo or PDF upload) and mark scheme, and grade a
script.

### API test harness (optional)

A Streamlit harness is included for exercising the API directly (register,
upload scheme, grade, view progress) without the web app UI — useful for
debugging the backend in isolation. Start the API first, then:

```bash
streamlit run src/ui/streamlit_app.py
```

## Running tests

```bash
pytest
```

## Project structure

```
src/
  auth/         # Registration, login, JWT auth
  student/      # Student accounts, progress, goals, exam countdown
  parsing/      # Mark scheme PDF/DOCX parsing
  ocr/          # Deskew/preprocessing + vision-LLM transcription
  grading/      # Rubric matching, partial-credit grading, annotation, API routes
  feedback/     # Topic mapping, study tips, practice question recommendations
  webapp/static/ # Web app (HTML/CSS/JS), served at /app
  ui/           # Streamlit API test harness (not the product UI)
  main.py       # FastAPI app entrypoint
tests/          # pytest suite, mirrors the src/ layout
data/           # SQLite DB (gitignored) and sample files
```

## Usage scope

Built for personal/educational use. Mark schemes and past papers are parsed and
stored for the student's own use and are never redistributed; practice
questions link out to PapaCambridge's own hosted PDFs rather than mirroring
them.
