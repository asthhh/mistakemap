"use strict";

// ---------- anonymous student id (kept in this browser only) ----------
const studentId = (() => {
  const make = () => (crypto.randomUUID ? crypto.randomUUID() : "s-" + Math.random().toString(36).slice(2) + Date.now().toString(36));
  try {
    let id = localStorage.getItem("mistakemap.student");
    if (!id) { id = make(); localStorage.setItem("mistakemap.student", id); }
    return id;
  } catch { return make(); }
})();

async function api(path, options = {}) {
  const res = await fetch(path, {
    ...options,
    headers: { "Content-Type": "application/json", "X-Student-Id": studentId, ...(options.headers || {}) },
  });
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    let msg = "Something went wrong. Please try again.";
    if (typeof data.detail === "string") msg = data.detail;
    else if (Array.isArray(data.detail) && data.detail.length) msg = data.detail[0].msg.replace(/^Value error, /, "");
    throw new Error(msg);
  }
  return data;
}

const $ = (sel) => document.querySelector(sel);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

let META = null;

// ---------- tabs ----------
const tabs = ["log", "review", "map", "notebook"];
function showTab(name) {
  for (const t of tabs) {
    $(`#tab-${t}`).setAttribute("aria-selected", String(t === name));
    $(`#panel-${t}`).hidden = t !== name;
  }
  if (name === "review") renderReview();
  if (name === "map") renderMap();
  if (name === "notebook") renderNotebook();
}
for (const t of tabs) $(`#tab-${t}`).addEventListener("click", () => showTab(t));
document.querySelector(".tabs").addEventListener("keydown", (e) => {
  if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
  const i = tabs.findIndex((t) => $(`#tab-${t}`).getAttribute("aria-selected") === "true");
  const next = tabs[(i + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length];
  showTab(next); $(`#tab-${next}`).focus();
});

// ---------- header stats ----------
async function refreshStats() {
  const s = await api("/api/stats");
  $("#stat-active").textContent = s.active;
  $("#stat-due").textContent = s.due_today;
  $("#stat-mastered").textContent = s.mastered;
  $("#insight").textContent = s.insight;
  const badge = $("#due-badge");
  badge.textContent = s.due_today;
  badge.hidden = s.due_today === 0;
  return s;
}

// ---------- log form ----------
function fillDomains() {
  const section = new FormData($("#log-form")).get("section");
  const sel = $("#domain-select");
  sel.innerHTML = `<option value="">Not sure, let MistakeMap guess</option>` +
    Object.entries(META.domains).filter(([, d]) => d.section === section)
      .map(([k, d]) => `<option value="${k}">${esc(d.label)}</option>`).join("");
}
document.querySelectorAll('input[name="section"]').forEach((r) => r.addEventListener("change", fillDomains));

function diagnosisHtml(m) {
  const sourceText = m.classified_by === "ai" ? "Diagnosed by AI (Gemini)" : "Diagnosed by built-in rules";
  return `
    <span class="type">${esc(m.error_label)}</span>
    <p class="meta">${esc(m.section_label)} · ${esc(m.domain_label)}</p>
    <p>${esc(m.explanation)}</p>
    <div class="tip"><strong>Next time:</strong> ${esc(m.tip)}</div>`
    + (m.classified_by === "demo" ? "" : `<p class="source">${sourceText}</p>`);
}

$("#log-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = new FormData(e.target);
  const err = $("#form-error");
  err.hidden = true;
  const body = {
    section: f.get("section"),
    domain: f.get("domain") || null,
    question: (f.get("question") || "").trim(),
    my_answer: (f.get("my_answer") || "").trim(),
    correct_answer: (f.get("correct_answer") || "").trim(),
    time_spent_sec: f.get("time_spent_sec") ? Number(f.get("time_spent_sec")) : null,
    confidence: f.get("confidence"),
  };
  if (body.question.length < 3 || !body.my_answer || !body.correct_answer) {
    err.textContent = "Fill in the question, your answer and the correct answer.";
    err.hidden = false;
    return;
  }
  const btn = $("#log-submit");
  btn.disabled = true; btn.textContent = "Diagnosing…";
  try {
    const m = await api("/api/mistakes", { method: "POST", body: JSON.stringify(body) });
    const box = $("#diagnosis");
    box.innerHTML = `<h2>Why you missed it</h2>${diagnosisHtml(m)}
      <p class="source">Saved. It comes back for review tomorrow.</p>`;
    box.hidden = false;
    e.target.reset(); fillDomains();
    await refreshStats();
  } catch (ex) {
    err.textContent = ex.message; err.hidden = false;
  } finally {
    btn.disabled = false; btn.textContent = "Diagnose my mistake";
  }
});

$("#demo-btn").addEventListener("click", async () => {
  await api("/api/demo", { method: "POST" });
  await refreshStats();
  showTab("review");
});

// ---------- review ----------
async function renderReview() {
  const area = $("#review-area");
  const due = await api("/api/reviews/due");
  if (!due.length) {
    area.innerHTML = `<div class="card empty"><div class="big" aria-hidden="true">✓</div>
      <h2>Nothing to review today</h2><p class="muted">New mistakes come back the day after you log them.</p></div>`;
    return;
  }
  const m = due[0];
  area.innerHTML = `
    <article class="card review-card" aria-labelledby="rq">
      <p class="review-progress">${due.length} left today · ${esc(m.section_label)} · ${esc(m.domain_label)}</p>
      <h2 id="rq">Try this one again</h2>
      <p class="q">${esc(m.question)}</p>
      <p class="muted">Last time you answered <strong>${esc(m.my_answer)}</strong>. Solve it on paper, then reveal.</p>
      <button class="primary" id="reveal-btn">Reveal answer &amp; diagnosis</button>
      <div class="reveal" id="reveal" hidden>
        <p>Correct answer: <strong>${esc(m.correct_answer)}</strong></p>
        ${diagnosisHtml(m)}
        <div class="actions">
          <button class="good" data-got="true">I got it right</button>
          <button class="bad" data-got="false">Still tricky</button>
        </div>
      </div>
    </article>`;
  $("#reveal-btn").addEventListener("click", () => {
    $("#reveal").hidden = false; $("#reveal-btn").hidden = true;
    area.querySelector("button.good").focus();
  });
  area.querySelectorAll("[data-got]").forEach((b) => b.addEventListener("click", async () => {
    await api(`/api/reviews/${m.id}`, { method: "POST", body: JSON.stringify({ got_it: b.dataset.got === "true" }) });
    await refreshStats();
    renderReview();
  }));
}

// ---------- map ----------
async function renderMap() {
  const s = await refreshStats();
  const max = Math.max(1, ...s.by_domain.map((d) => d.weakness));
  const heat = (w) => (w === 0 ? 0 : Math.min(4, Math.ceil((w / max) * 4)));
  $("#domain-map").innerHTML = Object.entries(META.sections).map(([sec, label]) => `
    <div class="map-section"><h3>${esc(label)}</h3><div class="tiles">
      ${s.by_domain.filter((d) => d.section === sec).map((d) => `
        <div class="tile heat-${heat(d.weakness)}" aria-label="${esc(d.label)}: ${d.active} open, ${d.lapses} repeat misses">
          <span class="name">${esc(d.label)}</span>
          <span class="num">${d.active} open${d.lapses ? ` · ${d.lapses} repeat` : ""}</span>
        </div>`).join("")}
    </div></div>`).join("");
  const tmax = Math.max(1, ...s.by_type.map((t) => t.count));
  $("#type-bars").innerHTML = s.by_type.map((t) => `
    <div class="bar" title="${esc(META.error_types[t.type].meaning)}">
      <span>${esc(t.label)}</span>
      <span class="track" role="img" aria-label="${t.count} ${esc(t.label)}"><span class="fill" style="width:${(t.count / tmax) * 100}%"></span></span>
      <span class="n">${t.count}</span>
    </div>`).join("");
}

// ---------- notebook ----------
async function renderNotebook() {
  const status = $("#notebook-filter").value;
  const items = await api(`/api/mistakes?status=${status}`);
  const list = $("#notebook");
  if (!items.length) { list.innerHTML = `<li class="empty"><p class="muted">No mistakes here yet.</p></li>`; return; }
  list.innerHTML = items.map((m) => `
    <li>
      <div>
        <span class="chip">${esc(m.error_label)}</span><span class="chip">${esc(m.domain_label)}</span>
        ${m.mastered ? `<span class="chip done">Mastered</span>`
          : m.due_date <= new Date().toLocaleDateString("en-CA") ? `<span class="chip">Due now</span>`
          : `<span class="chip">Next review ${esc(m.due_date)}</span>`}
        <p class="q">${esc(m.question)}</p>
        <p class="muted">You: ${esc(m.my_answer)} · Correct: ${esc(m.correct_answer)}${m.lapses ? ` · missed again ${m.lapses}×` : ""}</p>
      </div>
      <button class="del" data-id="${m.id}" aria-label="Delete this mistake">Delete</button>
    </li>`).join("");
  list.querySelectorAll(".del").forEach((b) => b.addEventListener("click", async () => {
    await api(`/api/mistakes/${b.dataset.id}`, { method: "DELETE" });
    await refreshStats();
    renderNotebook();
  }));
}
$("#notebook-filter").addEventListener("change", renderNotebook);

// ---------- start ----------
(async () => {
  META = await api("/api/meta");
  fillDomains();
  await refreshStats();
})();
