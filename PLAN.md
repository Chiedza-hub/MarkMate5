# Cambridge Paper 5 (Statistics) Auto-Grader — Project Outline

## Context

You want an app that lets Cambridge International students scan their handwritten
math working, have it graded against the official Cambridge mark scheme, get the
page annotated with marks/notes at the exact problem, and then get personalized
feedback, study topics, tips, and practice problems. Starting scope: **9709 Paper 5
(Probability & Statistics)**.

The repo already has a scaffold (`src/parsing`, `src/ocr`, `src/grading`, `src/ui`,
`requirements.txt` with pytesseract/opencv/streamlit) but every file is empty except
a small PyPDF2 text-extraction stub — effectively a blank slate. Based on your
answers, this outline replaces the original Streamlit-only assumption with a
**responsive web app + Python backend API** architecture (revised from an earlier
native-mobile-app plan — see below).

**Decisions locked in from clarification:**
- Handwriting/math transcription: **vision-capable LLM** (e.g. Claude with vision), not tesseract.
- MVP target: **one full Paper 5 script, end-to-end** (upload scheme → upload scan → annotated graded PDF + feedback), not a single topic slice.
- Marking scheme input: **official Cambridge mark scheme PDF** (Question | Answer | Marks (M1/A1/B1/B1FT...) | Guidance table format).
- Platform: **responsive web app** (`src/webapp/static`, vanilla JS + fetch against
  the existing JSON API), not a native mobile app. Originally scoped as a native
  app (React Native/Flutter) because in-app scanning (edge detection, deskew, crop)
  needs camera access a browser can't match — revised because a website can still
  get the photo via the browser's own camera (`<input type="file" capture>`), and
  edge-detection/deskew can be done **server-side** on whatever photo comes in,
  instead of live in-app. Trade-off: less polished capture UX for now (student
  photographs with their phone's own camera app/browser prompt rather than a
  guided in-app scan), in exchange for no app-store distribution, instant updates,
  and reusing the FastAPI backend directly with no separate mobile codebase.
  Implemented: `src/ocr/preprocess.py`'s `deskew_page_image` (OpenCV) finds the
  page boundary and perspective-warps it flat before a photo reaches the vision LLM,
  falling back to the original image whenever it can't confidently find one.
- Use is **personal/educational only** — mark schemes and past papers are parsed and stored for the student's own use, never redistributed.
- No per-student cost cap for MVP; the long-term goal is to **own the inference infrastructure** (rather than pay a third-party vision-LLM API indefinitely) to keep per-page transcription cost down at scale.
- When the vision LLM is unsure about a handwritten region, it must **ask the student directly** to clarify rather than silently guessing or just attaching a confidence score.
- MVP includes **student accounts**: login, a progress tracker (papers completed, broken down by year and variant), and student-declared goals with progress shown against them.
- Practice questions are sourced from **PapaCambridge's topical past-paper
  compilations** — one PDF per Paper 5 syllabus topic, which resolves the
  earlier open question about a separate topical-practice-questions site: it
  turned out PapaCambridge already hosts exactly that, so no second source is
  needed.

---

## High-Level Architecture

```
┌─────────────────────────┐        ┌──────────────────────────────────────┐
│  Web App (browser, JS)   │        │        Python Backend (API)          │
│                          │        │                                      │
│  • Login / accounts      │  HTTP  │  • Auth + student accounts           │
│  • Camera/file upload    │───────▶│  • Scheme parser                     │
│    (browser file input,  │        │  • Server-side edge detect/deskew    │
│     capture="environment")│◀──────│    (planned, not yet built)          │
│  • Scheme upload         │        │  • Vision-LLM transcription          │
│  • Results/annotated page│        │    (+ clarification-question loop)   │
│    viewer                │        │  • Grading engine (mark scheme logic)│
│  • Progress dashboard +  │        │  • Annotation renderer (PDF overlay) │
│    goal tracker          │        │  • Feedback + study-topic mapper     │
└─────────────────────────┘        │  • Practice question recommender     │
                                    │  • Student attempt history + goals   │
                                    └──────────────────────────────────────┘
```

The existing `src/parsing`, `src/ocr`, `src/grading` folders map cleanly onto the
backend pieces above. The web app (`src/webapp/static/`) is a static
HTML/CSS/vanilla-JS client served by the same FastAPI app at `/app` (mounted in
`src/main.py`) and calling the JSON API with `fetch` + a bearer token in
`localStorage` — no build step, no separate frontend framework/toolchain.
`src/ui/streamlit_app.py` remains as an internal API-testing harness (now largely
redundant now that the real web app covers the same ground) and `cli.py` is an
obsolete empty stub.

---

## MVP Pipeline (one full script, end-to-end)

0. **Login** (web app + backend auth) — *implemented*
   Student signs in before doing anything else — every attempt, scan, and grade
   gets attached to their account so progress/goals can be tracked over time.

1. **Scheme ingestion** (`src/parsing/marking_scheme_parser.py`)
   Parse the official Cambridge mark scheme PDF into a structured rubric per
   question/part: `{question, part, answer, marks: [{code: "M1", desc}, ...], guidance}`.
   PDF table layout varies by session, so a pure pdfplumber table extraction likely
   needs an LLM-assisted fallback for messy layouts.

2. **Script capture** (web app) — *implemented*
   The Grade page is a multi-page script builder: student enters year/variant once,
   then adds pages either by photographing/picking them one at a time
   (`capture="environment"` opens the phone's camera directly) or by uploading a
   single PDF of the whole script (scanned/exported some other way) — `POST
   /grading/split-script-pdf` rasterizes each PDF page into a PNG server-side
   (`src/ocr/preprocess.py`, via pdfplumber/pypdfium2) and the client adds each one
   to the same staged page list as if it were a camera photo, indistinguishable to
   the rest of the flow. The staged list is reorderable-by-removal, then the whole
   script grades in one action.
   Every page (camera photo or PDF-derived) is deskewed **server-side** before
   transcription: `deskew_page_image` (`src/ocr/preprocess.py`, OpenCV) finds the
   page's boundary in the photo and perspective-warps it flat, correcting rotation
   and keystone distortion together (the same technique document-scanner apps use),
   rather than a live in-app scan UI, per the web-app architecture decision above.
   It falls back to passing the image through unmodified whenever it can't
   confidently find a 4-corner boundary (poor contrast, clutter, or a PDF-derived
   page with no visible border) — skipping the correction beats risking a botched
   crop. The same deskew runs identically in `POST /pages` and
   `POST /pages/resolve-clarification` so annotation coordinates always match the
   image actually shown to the student.
   `POST /grading/pages` still grades one page per request by design — the web app
   (`src/webapp/static/app.js`) is the client that loops over staged pages, pausing
   on any page that comes back needing a clarification and resuming once the
   student answers, then aggregates the total score across all pages once done.

3. **Handwriting transcription** (`src/ocr/ocr.py`)
   Each page image goes to a vision-capable LLM to transcribe handwritten work,
   preserving structure (question number, sub-part, line-by-line working) rather
   than flat text — this matters for locating *where* on the page each answer lives
   so annotations land in the right place later. When the model is unsure about a
   region, it surfaces a direct clarifying question to the student (e.g. "is this a
   4 or a 9?") instead of guessing or silently flagging low confidence — the student
   answers before that region is finalized and passed to grading.

4. **Answer-to-scheme mapping + grading** (`src/grading/grader.py`, `rubric.py`,
   `heuristics.py`, `semantics.py`)
   Match transcribed working against the parsed rubric per question/part, apply
   Cambridge-style partial credit (M1 method, A1 accuracy, B1 independent, follow-
   through marks so one earlier slip doesn't zero out later correct method). Numeric
   answers need tolerance/rounding-aware comparison, not exact string match.

5. **Annotation rendering** (`src/grading/report.py`)
   Draw tick/cross/partial-credit marks and margin notes onto the original page
   image/PDF at the coordinates of each problem, using the region info captured in
   step 3.

6. **Feedback + study mapping** — *implemented*
   For each wrong/partial question, map to a Paper 5 (Probability & Statistics 1)
   syllabus topic (representation of data, permutations & combinations, probability,
   discrete random variables, normal distribution — the five topics Paper 5 actually
   covers), generate a note on *why* it was marked down (tied to the specific mark
   points missed), and surface study tips + practice questions tagged to that topic,
   sourced from PapaCambridge's topical past-paper compilations
   (`src/feedback/topics.py`, `src/feedback/practice.py`, `src/feedback/mapper.py`).

7. **Results delivery + progress update** — *implemented*
   The web app displays the annotated page and feedback/study-topics for every page
   in the script, plus a combined score summary. Once every page is fully graded
   (no pages left needing clarification), the finished attempt (year, variant, total
   score) is logged to the progress tracker automatically — no separate manual entry
   step. The one exception: if no page matched any mark-scheme question (e.g. a
   blank/cover page), nothing is logged rather than recording a meaningless 0/0.

---

## Resolved in Round 2

- **LLM cost**: no per-student/per-paper cap for MVP. Long-term, the goal is to
  build owned inference infrastructure instead of depending indefinitely on a
  third-party vision-LLM API — tracked as a Later roadmap item, not an MVP blocker.
- **Copyright**: confirmed personal/educational use only — no redistribution of
  parsed mark schemes or past papers.
- **Practice question sourcing**: past papers pulled from
  [PapaCambridge](https://pastpapers.papacambridge.com/papers/caie/as-and-a-level-mathematics-9709)
  (9709 AS/A Level Maths, which covers Paper 5). Checked robots.txt (only blocks
  `/wp-admin/` and WooCommerce paths, not the papers content) and looked for a
  Terms of Use page — the site's footer "Terms of use" link is a dead placeholder
  (`href="#"`), so there's no published ToS to actually check. No explicit
  license grant either way; the underlying papers/mark schemes are copyrighted by
  CAIE regardless of PapaCambridge's own (nonexistent) terms. Gray area — proceed
  under the existing personal/educational-use-only, no-redistribution constraint,
  since that's the safest posture available and matches how the app already
  handles official mark schemes. *Implemented*: `src/feedback/practice.py` links
  directly to PapaCambridge's own hosted PDFs (their per-topic "topical past
  papers" compilations, one per Paper 5 syllabus topic) rather than downloading
  or mirroring a copy — the backend never stores or redistributes the papers
  themselves, only a URL back to PapaCambridge, surfaced to the student who
  requested it.
- **Goal shape**: two declared goals per student, both optional/opt-in:
  1. **Weekly practice cadence** — a target number of papers to complete per week;
     progress tracker shows papers-done vs. papers-target for the current week.
  2. **Target mark over N papers** — student declares a mark (raw score or %) they
     want to hit, averaged/tracked across the next N papers they submit; progress
     tracker shows current trend vs. target as those N papers are completed.
- **Low-confidence transcription**: the vision LLM asks the student directly when
  unsure about a region, rather than guessing or just flagging a confidence score.
- **Accounts/progress**: MVP includes student login, a progress tracker (papers
  completed, by year + variant), and student-declared goals with progress shown
  against them.
- **Auth method**: email/password, not third-party sign-in. Each student account
  has three fields: email (used to sign in + for account recovery/notifications),
  a chosen username (public-ish display handle, shown on things like a shared
  annotated paper in the "Later" roadmap item), and a password. Passwords must be
  hashed (e.g. bcrypt/argon2) — never stored in plaintext — and email uniqueness
  enforced at the DB layer.
- **Exam countdown**: opt-in feature — student can enter their exam date, and the
  app shows a circular/donut countdown widget (e.g. days-remaining as the filled
  arc) on the dashboard. Optional because not every student has a fixed date set
  yet; stored as a nullable `exam_date` on the student/goal record, widget only
  renders when set.
- **Backend hosting**: local/self-hosted for now — you're the sole user while the
  MVP is being built. SQLite is fine at this stage; local disk for uploaded scans
  and generated PDFs. Friends will test it at a later stage, at which point this
  migrates to a cheap cloud VPS with a real DB (Postgres), object storage, HTTPS,
  and secrets management — revisit before opening access beyond you. The
  vision-LLM transcription step (slow, seconds not ms) should run as a normal
  long-running server process/worker, not a short-timeout serverless function, so
  this constraint carries forward into the eventual cloud choice too.

## Open Questions Still Worth Resolving Before Building

- **Owned inference infrastructure**: what does "own infrastructure" mean in
  practice for vision transcription — self-hosting an open-weights vision model,
  fine-tuning one on handwritten math, or something else? Worth scoping once the
  MVP (using a third-party API) is validated, not before.

---

## Feature Roadmap (making a student's life easier)

**Now (MVP):**
- Scan → grade → annotate → basic per-question feedback notes.
- Student login/accounts.
- Progress tracker: papers completed, broken down by year and variant.
- Student-declared goals: weekly papers-completed target, and target mark over the
  next N papers, each shown with progress against it.
- Opt-in exam countdown: donut/circle widget showing days remaining to a
  student-entered exam date.
- Clarification loop: vision LLM asks the student directly when a handwritten
  region is unclear, instead of guessing.

**Next (high value, natural extensions):**
- Weak-topic dashboard: track performance by syllabus topic across multiple
  attempts/papers over time.
- "Why was this wrong" explainer tied to the specific mark scheme point missed,
  not just a generic note.
- Practice recommendations targeted at weak topics, ideally with light spaced
  repetition so old weak spots resurface before they're forgotten.
- Common-mistake pattern library (e.g. wrong tail in a hypothesis test, missing
  continuity correction, P(X<x) vs P(X≤x) confusion) so feedback names the *type*
  of error, not just "wrong."

**Later (expansion):**
- Timed mock-exam mode with auto-grading at submission.
- Grade-boundary tracking (map raw score to likely grade using published boundaries).
- Export/share the annotated paper with a teacher or tutor.
- Expand beyond Paper 5 to other Cambridge papers/subjects using the same pipeline.
- Curated explainer video/resource links per topic; in-app formula glossary/flashcards.
- Optional teacher/parent view for oversight.
- Owned inference infrastructure for handwriting transcription, to reduce
  per-page cost versus a third-party vision-LLM API at scale.

---

## Verification Approach

Since this phase is architecture/outline, not code, "verification" means validating
the plan against reality before building:
- Pull one real Cambridge Paper 5 mark scheme + one handwritten (or synthetically
  handwritten) student script, and manually walk the pipeline steps above by hand
  (or with a quick LLM prompt) to confirm the mark-scheme structure and
  transcription approach actually work before writing the pipeline code.
- Once the backend pipeline exists, test it as a standalone script/API against that
  same real script pair before wiring up the web app, so OCR + grading logic is
  validated independently of the UI.
