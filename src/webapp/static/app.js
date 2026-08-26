"use strict";

const TOKEN_KEY = "gt_token";

const state = {
  token: localStorage.getItem(TOKEN_KEY) || null,
  username: null,
  // cached dashboard data so the Home page can render a summary without a
  // separate round-trip beyond what the Goals/Attempts pages already fetch.
  examData: null,
  goals: [],
  attempts: [],
  // The in-progress multi-page script being built/graded on the Grade page.
  // POST /grading/pages grades one page at a time by design (see grading/router.py's
  // docstring) -- the client is the thing that loops over pages, aggregates
  // scores, and logs the finished PaperAttempt, which is exactly what this
  // state machine does.
  script: {
    schemeFile: null,
    year: null,
    variant: null,
    pages: [], // { file, previewUrl, graded: GradedPageOut|null }
    currentIndex: 0,
    grading: false,
  },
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

function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str ?? "";
  return div.innerHTML;
}

// ---------- Auth ----------

const authView = document.getElementById("authView");
const appShell = document.getElementById("appShell");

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
  appShell.classList.add("hidden");
  authView.classList.remove("hidden");
});

async function enterApp() {
  const me = await api("GET", "/auth/me");
  state.username = me.username;
  document.getElementById("sidebarUsername").textContent = me.username;
  document.getElementById("avatarInitial").textContent = me.username.charAt(0).toUpperCase();
  document.getElementById("homeGreeting").textContent = `Welcome back, ${me.username}`;

  authView.classList.add("hidden");
  appShell.classList.remove("hidden");
  goToPage("home");

  await Promise.all([loadExamDate(), loadGoals(), loadAttempts()]);
}

// ---------- Sidebar navigation ----------

function goToPage(page) {
  document.querySelectorAll(".nav-item[data-page]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.page === page);
  });
  document.querySelectorAll(".page").forEach((section) => {
    section.classList.toggle("hidden", section.id !== `${page}Page`);
  });
}

document.querySelectorAll("[data-page]").forEach((el) => {
  el.addEventListener("click", () => goToPage(el.dataset.page));
});

// ---------- User menu ----------

const sidebarUser = document.getElementById("sidebarUser");
const userMenu = document.getElementById("userMenu");

document.getElementById("sidebarUserBtn").addEventListener("click", (e) => {
  e.stopPropagation();
  userMenu.classList.toggle("hidden");
});

document.addEventListener("click", (e) => {
  if (!sidebarUser.contains(e.target)) userMenu.classList.add("hidden");
});

// ---------- Home dashboard ----------

function renderHome() {
  renderHomeCountdown();
  renderHomeGoalCards();
  renderHomeRecentAttempts();
}

function renderHomeCountdown() {
  const box = document.getElementById("homeCountdown");
  const days = state.examData?.days_remaining;
  if (days === null || days === undefined) {
    box.innerHTML = '<div class="sub">No exam date set yet -- add one in Goals &amp; progress.</div>';
    return;
  }
  const pct = Math.max(0, Math.min(100, 100 - days));
  box.innerHTML = `
    <div class="countdown" style="--pct:${pct}"><span>${days}<br />days</span></div>`;
}

function renderHomeGoalCards() {
  const weeklyCard = document.getElementById("homeWeeklyCard");
  const targetCard = document.getElementById("homeTargetCard");
  const weekly = state.goals.find((g) => g.goal.goal_type === "weekly_papers");
  const target = state.goals.find((g) => g.goal.goal_type === "target_mark");

  weeklyCard.innerHTML = weekly
    ? `<div class="label">This week</div>
       <div class="value">${weekly.papers_this_week} / ${weekly.weekly_target}</div>
       <div class="sub">papers completed</div>
       <div class="progress-bar"><div style="width:${Math.min(100, (weekly.papers_this_week / weekly.weekly_target) * 100)}%"></div></div>`
    : `<div class="label">Weekly goal</div><div class="sub">No weekly goal set yet.</div>`;

  if (target) {
    const unit = target.goal.is_percentage ? "%" : "";
    const avg = target.current_average_mark !== null ? target.current_average_mark.toFixed(1) : "—";
    const pct = target.current_average_mark !== null
      ? Math.min(100, (target.current_average_mark / target.target_mark) * 100)
      : 0;
    targetCard.innerHTML = `
      <div class="label">Target mark</div>
      <div class="value">${avg}${unit}</div>
      <div class="sub">of ${target.target_mark}${unit} target, over ${target.papers_logged}/${target.target_paper_count} papers</div>
      <div class="progress-bar"><div style="width:${pct}%"></div></div>`;
  } else {
    targetCard.innerHTML = `<div class="label">Target mark</div><div class="sub">No target-mark goal set yet.</div>`;
  }
}

function renderHomeRecentAttempts() {
  const box = document.getElementById("homeRecentAttempts");
  const recent = state.attempts.slice(0, 3);
  if (!recent.length) {
    box.innerHTML = '<p class="spinner">No attempts logged yet.</p>';
    return;
  }
  box.innerHTML = `<table>
    <thead><tr><th>Paper</th><th>Score</th><th>Completed</th></tr></thead>
    <tbody>${recent
      .map(
        (a) => `<tr>
          <td>${a.year} / ${a.variant}</td>
          <td>${a.score} / ${a.max_score}</td>
          <td>${new Date(a.completed_at).toLocaleDateString()}</td>
        </tr>`
      )
      .join("")}</tbody>
  </table>`;
}

// ---------- Grade a script (multi-page) ----------
//
// POST /grading/pages grades exactly one page per call by design -- the
// backend expects the caller to loop over pages, aggregate scores, and log
// the finished PaperAttempt itself (see grading/router.py's module
// docstring). script.currentIndex drives that loop as a small state
// machine: gradeNextPage() advances it automatically, but pauses whenever a
// page comes back with a pending clarification and waits for
// resolveScriptClarification() (triggered by a button click, not something
// you can `await` in a plain loop) before continuing.

const scriptDetailsForm = document.getElementById("scriptDetailsForm");
const pageImageInput = document.getElementById("pageImageInput");
const addPageBtn = document.getElementById("addPageBtn");
const scriptPdfInput = document.getElementById("scriptPdfInput");
const uploadPdfBtn = document.getElementById("uploadPdfBtn");
const pdfUploadSpinner = document.getElementById("pdfUploadSpinner");
const scriptPagesList = document.getElementById("scriptPagesList");
const gradeScriptBtn = document.getElementById("gradeScriptBtn");
const resetScriptBtn = document.getElementById("resetScriptBtn");
const scriptProgress = document.getElementById("scriptProgress");
const scriptSummary = document.getElementById("scriptSummary");
const scriptPageResults = document.getElementById("scriptPageResults");

function base64ToFile(base64, filename, mimeType) {
  const byteChars = atob(base64);
  const bytes = new Uint8Array(byteChars.length);
  for (let i = 0; i < byteChars.length; i++) bytes[i] = byteChars.charCodeAt(i);
  return new File([bytes], filename, { type: mimeType });
}

function scoreClass(score, maxScore) {
  if (score >= maxScore && maxScore > 0) return "";
  if (score > 0) return "partial";
  return "zero";
}

function validateScriptReady() {
  const hasScheme = scriptDetailsForm.scheme_pdf.files.length > 0;
  const hasYearVariant = scriptDetailsForm.year.value && scriptDetailsForm.variant.value;
  gradeScriptBtn.disabled =
    state.script.grading || !hasScheme || !hasYearVariant || state.script.pages.length === 0;
}

scriptDetailsForm.addEventListener("input", validateScriptReady);

addPageBtn.addEventListener("click", () => {
  const file = pageImageInput.files[0];
  if (!file) return;
  state.script.pages.push({ file, previewUrl: URL.createObjectURL(file), graded: null });
  pageImageInput.value = "";
  renderScriptPagesList();
  validateScriptReady();
});

uploadPdfBtn.addEventListener("click", async () => {
  const file = scriptPdfInput.files[0];
  if (!file) return;
  clearError();

  const body = new FormData();
  body.append("script_pdf", file);

  pdfUploadSpinner.classList.remove("hidden");
  uploadPdfBtn.disabled = true;
  try {
    const { pages } = await api("POST", "/grading/split-script-pdf", { form: body });
    pages.forEach((pagePng, i) => {
      const pageFile = base64ToFile(pagePng, `${file.name.replace(/\.pdf$/i, "")}-p${i + 1}.png`, "image/png");
      state.script.pages.push({ file: pageFile, previewUrl: URL.createObjectURL(pageFile), graded: null });
    });
    scriptPdfInput.value = "";
    renderScriptPagesList();
    validateScriptReady();
  } catch (err) {
    showError(err.message);
  } finally {
    pdfUploadSpinner.classList.add("hidden");
    uploadPdfBtn.disabled = false;
  }
});

function renderScriptPagesList() {
  scriptPagesList.innerHTML = state.script.pages
    .map((page, i) => {
      const status = page.graded
        ? page.graded.has_pending_clarifications
          ? '<span class="status-badge pending">?</span>'
          : '<span class="status-badge">✓</span>'
        : "";
      const removeBtn = state.script.grading
        ? ""
        : `<button type="button" class="remove-btn" data-remove-index="${i}">×</button>`;
      return `
        <div class="script-page-thumb ${page.graded ? "graded" : ""}">
          ${removeBtn}
          <img src="${page.previewUrl}" alt="Page ${i + 1}" />
          <div class="page-num">Page ${i + 1}</div>
          ${status}
        </div>`;
    })
    .join("");

  scriptPagesList.querySelectorAll(".remove-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const i = Number(btn.dataset.removeIndex);
      URL.revokeObjectURL(state.script.pages[i].previewUrl);
      state.script.pages.splice(i, 1);
      renderScriptPagesList();
      validateScriptReady();
    });
  });
}

resetScriptBtn.addEventListener("click", () => resetScript());

function resetScript() {
  state.script.pages.forEach((p) => URL.revokeObjectURL(p.previewUrl));
  state.script.pages = [];
  state.script.currentIndex = 0;
  state.script.grading = false;
  state.script.schemeFile = null;
  state.script.year = null;
  state.script.variant = null;
  scriptDetailsForm.reset();
  scriptDetailsForm.classList.remove("hidden");
  pageImageInput.disabled = false;
  addPageBtn.disabled = false;
  scriptPdfInput.value = "";
  scriptPdfInput.disabled = false;
  uploadPdfBtn.disabled = false;
  renderScriptPagesList();
  scriptSummary.classList.add("hidden");
  scriptSummary.innerHTML = "";
  scriptPageResults.innerHTML = "";
  scriptProgress.classList.add("hidden");
  resetScriptBtn.classList.add("hidden");
  validateScriptReady();
}

gradeScriptBtn.addEventListener("click", () => {
  clearError();
  state.script.schemeFile = scriptDetailsForm.scheme_pdf.files[0];
  state.script.year = Number(scriptDetailsForm.year.value);
  state.script.variant = Number(scriptDetailsForm.variant.value);
  state.script.currentIndex = 0;
  state.script.grading = true;

  gradeScriptBtn.disabled = true;
  pageImageInput.disabled = true;
  addPageBtn.disabled = true;
  scriptPdfInput.disabled = true;
  uploadPdfBtn.disabled = true;
  resetScriptBtn.classList.remove("hidden");
  scriptPageResults.innerHTML = "";
  scriptSummary.classList.add("hidden");
  renderScriptPagesList();

  gradeNextPage();
});

async function gradeNextPage() {
  const { pages, currentIndex } = state.script;
  if (currentIndex >= pages.length) {
    finishScript();
    return;
  }

  scriptProgress.textContent = `Grading page ${currentIndex + 1} of ${pages.length} — this can take a while…`;
  scriptProgress.classList.remove("hidden");

  const page = pages[currentIndex];
  const body = new FormData();
  body.append("page_number", String(currentIndex + 1));
  body.append("scheme_pdf", state.script.schemeFile);
  body.append("page_image", page.file);

  try {
    page.graded = await api("POST", "/grading/pages", { form: body });
    renderScriptPagesList();
    renderPageResultCard(currentIndex);

    if (page.graded.has_pending_clarifications) {
      scriptProgress.classList.add("hidden");
      // Wait here -- resolveScriptClarification() advances the loop once
      // every region on this page is resolved.
    } else {
      state.script.currentIndex++;
      gradeNextPage();
    }
  } catch (err) {
    scriptProgress.classList.add("hidden");
    state.script.grading = false;
    showError(err.message);
  }
}

function renderPageResultCard(pageIndex) {
  const graded = state.script.pages[pageIndex].graded;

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

  const clarifyHtml = graded.regions
    .map((region, i) => ({ region, i }))
    .filter(({ region }) => region.needs_clarification)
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

  let card = document.getElementById(`pageResult-${pageIndex}`);
  if (!card) {
    card = document.createElement("div");
    card.id = `pageResult-${pageIndex}`;
    card.className = "page-result-card";
    scriptPageResults.appendChild(card);
  }

  card.innerHTML = `
    <div class="card">
      <h3>Page ${pageIndex + 1}</h3>
      <h2>${graded.total_score} / ${graded.total_max_score}</h2>
      ${
        graded.has_pending_clarifications
          ? '<p class="banner error" style="margin:0 0 0.75rem">This page has regions awaiting clarification.</p>'
          : '<p class="banner success" style="margin:0 0 0.75rem">Fully graded.</p>'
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

  card.querySelectorAll(".clarify-resolve").forEach((btn) => {
    btn.addEventListener("click", () => {
      const item = btn.closest(".clarify-item");
      const regionIndex = Number(item.dataset.regionIndex);
      const answer = item.querySelector(".clarify-answer").value.trim();
      if (answer) resolveScriptClarification(pageIndex, regionIndex, answer);
    });
  });
}

async function resolveScriptClarification(pageIndex, regionIndex, studentAnswer) {
  clearError();
  const page = state.script.pages[pageIndex];
  const body = new FormData();
  body.append("region_index", String(regionIndex));
  body.append("student_answer", studentAnswer);
  body.append(
    "transcription",
    JSON.stringify({ page_number: page.graded.page_number, regions: page.graded.regions })
  );
  body.append("scheme_pdf", state.script.schemeFile);
  body.append("page_image", page.file);

  try {
    page.graded = await api("POST", "/grading/pages/resolve-clarification", { form: body });
    renderScriptPagesList();
    renderPageResultCard(pageIndex);

    if (!page.graded.has_pending_clarifications) {
      state.script.currentIndex++;
      gradeNextPage();
    }
  } catch (err) {
    showError(err.message);
  }
}

async function finishScript() {
  scriptProgress.classList.add("hidden");
  state.script.grading = false;

  const totalScore = state.script.pages.reduce((sum, p) => sum + p.graded.total_score, 0);
  const totalMaxScore = state.script.pages.reduce((sum, p) => sum + p.graded.total_max_score, 0);
  const { year, variant } = state.script;

  scriptSummary.classList.remove("hidden");

  if (totalMaxScore <= 0) {
    // Nothing on any page matched the mark scheme (e.g. a blank/cover page) --
    // logging an attempt with max_score 0 would fail PaperAttemptCreate's
    // validation anyway, so skip it rather than surfacing a confusing 422.
    scriptSummary.innerHTML = `
      <div class="card script-summary-card">
        <h2>Script graded — no scoreable questions found</h2>
        <p>Nothing matched the mark scheme, so this wasn't logged to your attempt history.</p>
      </div>`;
    return;
  }

  try {
    await api("POST", "/student/attempts", {
      json: { year, variant, score: totalScore, max_score: totalMaxScore },
    });
    scriptSummary.innerHTML = `
      <div class="card script-summary-card">
        <h2>${totalScore} / ${totalMaxScore}</h2>
        <p>Script fully graded and logged to your attempt history (${year} / variant ${variant}).</p>
      </div>`;
    await Promise.all([loadAttempts(), loadGoals()]);
  } catch (err) {
    scriptSummary.innerHTML = `
      <div class="card script-summary-card">
        <h2>${totalScore} / ${totalMaxScore}</h2>
        <p>Script fully graded, but logging the attempt failed: ${escapeHtml(err.message)}</p>
      </div>`;
  }
}

// ---------- Goals & progress ----------

async function loadExamDate() {
  try {
    const data = await api("GET", "/student/exam-date");
    state.examData = data;
    document.getElementById("examDateForm").exam_date.value = data.exam_date || "";
    renderHomeCountdown();
  } catch (err) {
    showError(err.message);
  }
}

document.getElementById("examDateForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  clearError();
  const examDate = e.target.exam_date.value || null;
  try {
    state.examData = await api("PUT", "/student/exam-date", { json: { exam_date: examDate } });
    renderHomeCountdown();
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
    state.goals = await api("GET", "/student/goals");
    renderGoals(state.goals);
    renderHomeGoalCards();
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
    state.attempts = await api("GET", "/student/attempts");
    renderAttempts(state.attempts);
    renderHomeRecentAttempts();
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
