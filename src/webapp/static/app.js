"use strict";

const TOKEN_KEY = "gt_token";

const state = {
  token: localStorage.getItem(TOKEN_KEY) || null,
  // kept in memory (not localStorage -- these are File objects) so a
  // pending-clarification answer can be resubmitted with the same files,
  // mirroring the resend-everything design of POST /grading/pages/resolve-clarification.
  lastSchemeFile: null,
  lastPageFile: null,
};

function authHeaders() {
  return state.token ? { Authorization: `Bearer ${state.token}` } : {};
}

async function api(method, path, { json, form } = {}) {
  const options = { method, headers: { ...authHeaders() } };
  if (json !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(json);
  } else if (form !== undefined) {
    options.body = form; // browser sets the multipart Content-Type + boundary
  }
  const resp = await fetch(path, options);
  let body = null;
  const text = await resp.text();
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      body = text;
    }
  }
  if (!resp.ok) {
    const detail =
      body && typeof body === "object" && "detail" in body
        ? formatErrorDetail(body.detail)
        : String(body || resp.statusText);
    throw new Error(detail);
  }
  return body;
}

function formatErrorDetail(detail) {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((d) => d.msg || JSON.stringify(d)).join("; ");
  }
  return JSON.stringify(detail);
}

const errorBanner = document.getElementById("errorBanner");
function showError(message) {
  errorBanner.textContent = message;
  errorBanner.classList.remove("hidden");
  window.scrollTo({ top: 0, behavior: "smooth" });
}
function clearError() {
  errorBanner.classList.add("hidden");
}

// ---------- Auth ----------

const authView = document.getElementById("authView");
const appView = document.getElementById("appView");
const whoBox = document.getElementById("who");
const whoName = document.getElementById("whoName");

document.querySelectorAll("[data-authtab]").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("[data-authtab]").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    const target = btn.dataset.authtab;
    document.getElementById("loginForm").classList.toggle("hidden", target !== "login");
    document.getElementById("registerForm").classList.toggle("hidden", target !== "register");
  });
});

document.getElementById("loginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  clearError();
  const form = new FormData(e.target);
  try {
    const { access_token } = await api("POST", "/auth/login", {
      json: { email: form.get("email"), password: form.get("password") },
    });
    state.token = access_token;
    localStorage.setItem(TOKEN_KEY, access_token);
    await enterApp();
  } catch (err) {
    showError(err.message);
  }
});

document.getElementById("registerForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  clearError();
  const form = new FormData(e.target);
  try {
    await api("POST", "/auth/register", {
      json: {
        email: form.get("email"),
        username: form.get("username"),
        password: form.get("password"),
      },
    });
    document.querySelector('[data-authtab="login"]').click();
    e.target.reset();
  } catch (err) {
    showError(err.message);
  }
});

document.getElementById("logoutBtn").addEventListener("click", () => {
  state.token = null;
  localStorage.removeItem(TOKEN_KEY);
  whoBox.classList.add("hidden");
  appView.classList.add("hidden");
  authView.classList.remove("hidden");
});

async function enterApp() {
  const me = await api("GET", "/auth/me");
  whoName.textContent = me.username;
  whoBox.classList.remove("hidden");
  authView.classList.add("hidden");
  appView.classList.remove("hidden");
  await Promise.all([loadExamDate(), loadGoals(), loadAttempts()]);
}

// ---------- Tabs ----------

document.querySelectorAll("[data-tab]").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("[data-tab]").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    document
      .querySelectorAll(".tab-panel")
      .forEach((p) => p.classList.toggle("hidden", p.id !== `${btn.dataset.tab}Tab`));
  });
});

// ---------- Grade a page ----------

const gradeForm = document.getElementById("gradeForm");
const gradeResult = document.getElementById("gradeResult");
const gradeSpinner = document.getElementById("gradeSpinner");
const gradeSubmitBtn = document.getElementById("gradeSubmitBtn");

gradeForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearError();
  const schemeFile = gradeForm.scheme_pdf.files[0];
  const pageFile = gradeForm.page_image.files[0];
  const pageNumber = gradeForm.page_number.value;

  const body = new FormData();
  body.append("page_number", pageNumber);
  body.append("scheme_pdf", schemeFile);
  body.append("page_image", pageFile);

  gradeSpinner.classList.remove("hidden");
  gradeSubmitBtn.disabled = true;
  try {
    const graded = await api("POST", "/grading/pages", { form: body });
    state.lastSchemeFile = schemeFile;
    state.lastPageFile = pageFile;
    renderGradedResult(graded);
  } catch (err) {
    showError(err.message);
  } finally {
    gradeSpinner.classList.add("hidden");
    gradeSubmitBtn.disabled = false;
  }
});

function scoreClass(score, maxScore) {
  if (score >= maxScore && maxScore > 0) return "";
  if (score > 0) return "partial";
  return "zero";
}

function renderGradedResult(graded) {
  const rows = graded.results
    .map(
      (r) => `
    <tr>
      <td>${r.label}</td>
      <td><span class="score-pill ${scoreClass(r.score, r.max_score)}">${r.score} / ${r.max_score}</span></td>
      <td>${r.pending_clarification ? "Awaiting clarification" : r.marks.map((m) => `${m.code} ${m.awarded ? "✓" : "✗"}`).join(", ")}</td>
    </tr>`
    )
    .join("");

  const feedbackHtml = graded.feedback
    .map(
      (f) => `
    <details class="feedback-item">
      <summary>${f.label} — ${f.topic_label}</summary>
      <p><strong>Why marks were lost:</strong></p>
      <ul>${f.why_notes.map((n) => `<li>${escapeHtml(n)}</li>`).join("")}</ul>
      <p><strong>Study tips:</strong></p>
      <ul>${f.study_tips.map((t) => `<li>${escapeHtml(t)}</li>`).join("")}</ul>
      <p><strong>Practice questions:</strong></p>
      <ul>${f.practice_resources
        .map((p) => `<li><a href="${p.url}" target="_blank" rel="noopener">${escapeHtml(p.label)}</a></li>`)
        .join("")}</ul>
    </details>`
    )
    .join("");

  const pendingRegions = graded.regions
    .map((region, i) => ({ region, i }))
    .filter(({ region }) => region.needs_clarification);

  const clarifyHtml = pendingRegions
    .map(
      ({ region, i }) => `
    <div class="clarify-item" data-region-index="${i}">
      <strong>${region.question}${region.part || ""}</strong> — ${escapeHtml(region.clarification_question)}
      <div class="row">
        <input type="text" class="clarify-answer" placeholder="Your answer" />
        <button type="button" class="clarify-resolve">Resolve</button>
      </div>
    </div>`
    )
    .join("");

  gradeResult.innerHTML = `
    <div class="card">
      <h2>Results — ${graded.total_score} / ${graded.total_max_score}</h2>
      ${
        graded.has_pending_clarifications
          ? '<p class="banner error" style="margin:0 0 0.75rem">This page has regions awaiting clarification.</p>'
          : '<p class="banner success" style="margin:0 0 0.75rem">Fully graded, no pending clarifications.</p>'
      }
      <table>
        <thead><tr><th>Question</th><th>Score</th><th>Marks</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
      <img class="annotated-page" src="data:image/png;base64,${graded.annotated_image_base64}" alt="Annotated page ${graded.page_number}" />
    </div>
    ${feedbackHtml ? `<div class="card"><h2>Feedback</h2>${feedbackHtml}</div>` : ""}
    ${clarifyHtml ? `<div class="card"><h2>Clarifications needed</h2>${clarifyHtml}</div>` : ""}
  `;
  gradeResult.classList.remove("hidden");

  gradeResult.querySelectorAll(".clarify-resolve").forEach((btn) => {
    btn.addEventListener("click", () => {
      const item = btn.closest(".clarify-item");
      const index = Number(item.dataset.regionIndex);
      const answer = item.querySelector(".clarify-answer").value.trim();
      if (answer) resolveClarification(index, answer, graded);
    });
  });
}

async function resolveClarification(regionIndex, studentAnswer, graded) {
  clearError();
  const body = new FormData();
  body.append("region_index", String(regionIndex));
  body.append("student_answer", studentAnswer);
  body.append(
    "transcription",
    JSON.stringify({ page_number: graded.page_number, regions: graded.regions })
  );
  body.append("scheme_pdf", state.lastSchemeFile);
  body.append("page_image", state.lastPageFile);

  try {
    const updated = await api("POST", "/grading/pages/resolve-clarification", { form: body });
    renderGradedResult(updated);
  } catch (err) {
    showError(err.message);
  }
}

function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str ?? "";
  return div.innerHTML;
}

// ---------- Goals & progress ----------

const examCountdown = document.getElementById("examCountdown");

async function loadExamDate() {
  try {
    const data = await api("GET", "/student/exam-date");
    document.getElementById("examDateForm").exam_date.value = data.exam_date || "";
    renderCountdown(data.days_remaining);
  } catch (err) {
    showError(err.message);
  }
}

function renderCountdown(daysRemaining) {
  if (daysRemaining === null || daysRemaining === undefined) {
    examCountdown.innerHTML = '<p class="spinner">No exam date set yet.</p>';
    return;
  }
  const pct = Math.max(0, Math.min(100, 100 - daysRemaining));
  examCountdown.innerHTML = `
    <div class="countdown" style="--pct:${pct}">
      <span>${daysRemaining}<br />days</span>
    </div>`;
}

document.getElementById("examDateForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  clearError();
  const examDate = e.target.exam_date.value || null;
  try {
    const data = await api("PUT", "/student/exam-date", { json: { exam_date: examDate } });
    renderCountdown(data.days_remaining);
  } catch (err) {
    showError(err.message);
  }
});

const goalTypeSelect = document.querySelector('#goalForm [name="goal_type"]');
goalTypeSelect.addEventListener("change", () => {
  const isWeekly = goalTypeSelect.value === "weekly_papers";
  document.getElementById("weeklyFields").classList.toggle("hidden", !isWeekly);
  document.getElementById("targetMarkFields").classList.toggle("hidden", isWeekly);
});

document.getElementById("goalForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  clearError();
  const form = new FormData(e.target);
  const goalType = form.get("goal_type");
  const payload = { goal_type: goalType };
  if (goalType === "weekly_papers") {
    payload.weekly_target = Number(form.get("weekly_target"));
  } else {
    payload.target_mark = Number(form.get("target_mark"));
    payload.is_percentage = form.get("is_percentage") === "on";
    payload.target_paper_count = Number(form.get("target_paper_count"));
  }
  try {
    await api("POST", "/student/goals", { json: payload });
    await loadGoals();
  } catch (err) {
    showError(err.message);
  }
});

async function loadGoals() {
  try {
    const goals = await api("GET", "/student/goals");
    renderGoals(goals);
  } catch (err) {
    showError(err.message);
  }
}

function renderGoals(goals) {
  const list = document.getElementById("goalsList");
  if (!goals.length) {
    list.innerHTML = '<p class="spinner">No active goals yet.</p>';
    return;
  }
  list.innerHTML = goals
    .map((g) => {
      if (g.goal.goal_type === "weekly_papers") {
        return `<div class="card" style="margin-bottom:0.5rem">
          <strong>Weekly papers</strong>: ${g.papers_this_week} / ${g.weekly_target} this week
        </div>`;
      }
      const avg = g.current_average_mark !== null ? g.current_average_mark.toFixed(1) : "—";
      const unit = g.goal.is_percentage ? "%" : "";
      return `<div class="card" style="margin-bottom:0.5rem">
        <strong>Target mark</strong>: ${avg}${unit} avg over ${g.papers_logged} / ${g.target_paper_count} papers
        (target ${g.target_mark}${unit})
      </div>`;
    })
    .join("");
}

// ---------- Attempt history ----------

document.getElementById("attemptForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  clearError();
  const form = new FormData(e.target);
  const payload = {
    year: Number(form.get("year")),
    variant: Number(form.get("variant")),
    score: Number(form.get("score")),
    max_score: Number(form.get("max_score")),
  };
  try {
    await api("POST", "/student/attempts", { json: payload });
    await loadAttempts();
  } catch (err) {
    showError(err.message);
  }
});

async function loadAttempts() {
  try {
    const attempts = await api("GET", "/student/attempts");
    renderAttempts(attempts);
  } catch (err) {
    showError(err.message);
  }
}

function renderAttempts(attempts) {
  const list = document.getElementById("attemptsList");
  if (!attempts.length) {
    list.innerHTML = '<p class="spinner">No attempts logged yet.</p>';
    return;
  }
  const rows = attempts
    .map(
      (a) => `
    <tr>
      <td>${a.year} / ${a.variant}</td>
      <td>${a.score} / ${a.max_score}</td>
      <td>${new Date(a.completed_at).toLocaleDateString()}</td>
    </tr>`
    )
    .join("");
  list.innerHTML = `<table>
    <thead><tr><th>Paper</th><th>Score</th><th>Completed</th></tr></thead>
    <tbody>${rows}</tbody>
  </table>`;
}

// ---------- Boot ----------

if (state.token) {
  enterApp().catch(() => {
    state.token = null;
    localStorage.removeItem(TOKEN_KEY);
  });
}
