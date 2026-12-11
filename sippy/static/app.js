"use strict";

const state = { runs: [], tasks: [], attempts: [], events: [], guidance: [], workers: [], selectedRun: null, selectedTask: null };
const COLUMNS = [
  ["ready", "Ready"], ["running", "Running"], ["checking", "Checking"],
  ["done", "Done"], ["blocked", "Blocked"], ["halted", "Halted"], ["failed", "Failed"],
];

const $ = (sel) => document.querySelector(sel);
const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined) n.textContent = text;
  return n;
};

async function api(path, body) {
  const opts = body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {};
  const res = await fetch(path, opts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || res.statusText);
  return data;
}

async function refresh() {
  try {
    const snap = await api("/api/state");
    state.runs = snap.runs || [];
    state.tasks = snap.tasks || [];
    state.attempts = snap.attempts || [];
    state.events = snap.events || [];
    state.guidance = snap.guidance || [];
    state.workers = snap.workers || [];
    if (!state.selectedRun && state.runs.length) state.selectedRun = state.runs[state.runs.length - 1].id;
    render();
    $("#conn-status").textContent = "live";
    $("#conn-status").style.color = "var(--ok)";
  } catch (err) {
    $("#conn-status").textContent = "disconnected";
    $("#conn-status").style.color = "var(--bad)";
  }
}

function badge(status) { return el("span", "badge " + status, status); }

function render() {
  renderRuns();
  renderWorkers();
  renderBoard();
  renderEvents();
  renderDetail();
}

function renderRuns() {
  const list = $("#runs-list");
  list.textContent = "";
  if (!state.runs.length) { list.appendChild(el("div", "muted", "No runs yet.")); return; }
  for (const run of state.runs.slice().reverse()) {
    const item = el("div", "run-item" + (run.id === state.selectedRun ? " selected" : ""));
    const top = el("div", "meta");
    top.appendChild(badge(run.status));
    top.appendChild(el("span", "muted", run.id));
    item.appendChild(top);
    item.appendChild(el("div", "goal", run.goal));
    const meta = el("div", "meta");
    meta.appendChild(el("span", "muted", `$${(run.budget_charged ?? 0).toFixed(2)} / $${(run.cloud_budget ?? 0).toFixed(2)}`));
    meta.appendChild(el("span", "muted", `calls ${run.calls_made}/${run.max_calls}`));
    item.appendChild(meta);
    const bar = el("div", "budget-bar");
    const fill = el("div");
    const budget = run.cloud_budget > 0 ? Math.min(1, run.budget_charged / run.cloud_budget) : 0;
    fill.style.width = (budget * 100) + "%";
    bar.appendChild(fill);
    item.appendChild(bar);
    item.onclick = () => { state.selectedRun = run.id; state.selectedTask = null; render(); };
    list.appendChild(item);
  }
}

function renderWorkers() {
  const list = $("#workers-list");
  list.textContent = "";
  if (!state.workers.length) { list.appendChild(el("div", "muted", "No workers registered.")); return; }
  for (const w of state.workers) {
    const row = el("div", "worker-row");
    const left = el("div");
    left.appendChild(el("strong", null, w.id));
    left.appendChild(el("div", "muted", `${w.kind} · tier ${w.tier}${w.enabled ? "" : " · disabled"}`));
    row.appendChild(left);
    const right = el("div", "muted");
    right.textContent = w.model || w.endpoint || "";
    row.appendChild(right);
    list.appendChild(row);
  }
}

function renderBoard() {
  const header = $("#run-header");
  const columns = $("#columns");
  header.textContent = "";
  columns.textContent = "";
  const run = state.runs.find(r => r.id === state.selectedRun);
  if (!run) { header.appendChild(el("span", "empty", "Select a run")); return; }

  const top = el("div", "meta");
  top.appendChild(badge(run.status));
  top.appendChild(el("strong", null, run.id));
  top.appendChild(el("span", "muted", run.goal));
  const haltBtn = el("button", null, "Halt");
  haltBtn.onclick = async () => { await api("/api/halt", { run_id: run.id }); refresh(); };
  if (run.status === "running") top.appendChild(haltBtn);
  header.appendChild(top);

  const tasks = state.tasks.filter(t => t.run_id === run.id);
  for (const [status, label] of COLUMNS) {
    const col = el("div", "column");
    col.appendChild(el("h3", null, `${label} (${tasks.filter(t => t.status === status).length})`));
    for (const task of tasks.filter(t => t.status === status)) {
      const card = el("div", "task-card" + (task.id === state.selectedTask ? " selected" : ""));
      card.appendChild(el("div", "title", task.title));
      const sub = el("div", "sub");
      const atts = state.attempts.filter(a => a.task_id === task.id);
      sub.textContent = `${atts.length} attempt(s)${task.error ? " · " + task.error : ""}`;
      card.appendChild(sub);
      card.onclick = () => { state.selectedTask = task.id; render(); };
      col.appendChild(card);
    }
    columns.appendChild(col);
  }
}

function renderEvents() {
  const box = $("#events");
  box.textContent = "";
  const runFilter = state.selectedRun;
  const events = state.events.filter(e => !runFilter || e.run_id === runFilter || !e.run_id).slice(-60);
  for (const ev of events.reverse()) {
    const row = el("div", "ev");
    const t = new Date((ev.ts || 0) * 1000).toLocaleTimeString();
    row.appendChild(el("span", "t", t));
    row.appendChild(document.createTextNode(` ${ev.type}${ev.task_id ? " [" + ev.task_id + "]" : ""} ${ev.detail || ""}`));
    box.appendChild(row);
  }
}

function renderDetail() {
  const panel = $("#detail-panel");
  const task = state.tasks.find(t => t.id === state.selectedTask);
  if (!task) { panel.classList.add("hidden"); return; }
  panel.classList.remove("hidden");
  $("#detail-title").textContent = task.title;
  const body = $("#detail-body");
  body.textContent = "";

  const addSection = (title, node) => {
    const sec = el("div", "section");
    sec.appendChild(el("h2", null, title));
    sec.appendChild(node);
    body.appendChild(sec);
  };

  const goal = el("pre", null, task.goal);
  addSection("Goal", goal);

  const check = el("pre", null, task.check_spec || task.check_cmd || "(none defined)");
  addSection("Acceptance check", check);

  const statusNode = el("div");
  statusNode.appendChild(badge(task.status));
  if (task.error) statusNode.appendChild(el("div", "error", task.error));
  addSection("Status", statusNode);

  const atts = state.attempts.filter(a => a.task_id === task.id);
  const attBox = el("div");
  if (!atts.length) attBox.appendChild(el("div", "muted", "No attempts yet."));
  for (const a of atts) {
    const row = el("div", "attempt-row");
    row.appendChild(el("span", "t", a.kind));
    row.appendChild(badge(a.status));
    row.appendChild(el("span", "muted", `est $${a.est_cost ?? 0}${a.actual_cost != null ? " · actual $" + a.actual_cost : ""}`));
    row.appendChild(el("span", "muted", a.error || ""));
    attBox.appendChild(row);
  }
  addSection(`Attempts (${atts.length})`, attBox);

  const lastCharged = atts.filter(a => a.status === "charged").pop();
  if (lastCharged) {
    fetch(`/api/artifact?run_id=${encodeURIComponent(task.run_id)}&path=`).catch(() => {});
  }
  const receiptBox = el("div");
  const receiptLink = el("div", "muted");
  receiptLink.textContent = lastCharged ? `receipt for attempt ${lastCharged.id} stored in SQLite` : "no charged attempt yet";
  receiptBox.appendChild(receiptLink);
  addSection("Output", receiptBox);

  const notes = state.guidance.filter(g => g.run_id === task.run_id && (!g.task_id || g.task_id === task.id));
  const noteBox = el("div");
  for (const g of notes) {
    const item = el("div", "guide-item");
    item.appendChild(el("span", "rev", `rev ${g.revision}${g.acked_at ? " · acknowledged" : " · pending"}`));
    item.appendChild(el("div", null, g.note));
    noteBox.appendChild(item);
  }
  const form = el("form", "guide-form");
  const input = el("input");
  input.placeholder = "Leave guidance…";
  const btn = el("button", null, "Guide");
  form.onsubmit = async (e) => {
    e.preventDefault();
    if (!input.value.trim()) return;
    await api("/api/guide", { run_id: task.run_id, note: input.value.trim(), task_id: task.id });
    input.value = "";
    refresh();
  };
  form.appendChild(input);
  form.appendChild(btn);
  noteBox.appendChild(form);
  addSection("Guidance", noteBox);
}

// -- SSE -------------------------------------------------------------------
let es = null;
let refreshTimer = null;
function connectSSE() {
  if (es) es.close();
  es = new EventSource("/api/stream");
  es.onmessage = () => {
    clearTimeout(refreshTimer);
    refreshTimer = setTimeout(refresh, 60);
  };
  es.onerror = () => {
    $("#conn-status").textContent = "reconnecting…";
    $("#conn-status").style.color = "var(--warn)";
    setTimeout(connectSSE, 2000);
  };
}

// -- new run modal -----------------------------------------------------------------
$("#btn-new-run").onclick = () => { $("#modal").classList.remove("hidden"); $("#f-error").textContent = ""; };
$("#f-cancel").onclick = () => $("#modal").classList.add("hidden");
$("#f-submit").onclick = async () => {
  try {
    const body = {
      goal: $("#f-goal").value,
      check: $("#f-check").value || null,
      check_cmd: $("#f-check-cmd").value || null,
      cloud_budget: parseFloat($("#f-budget").value || "0"),
      max_calls: parseInt($("#f-calls").value || "8", 10),
      deadline: $("#f-deadline").value || null,
    };
    const res = await api("/api/submit", body);
    $("#modal").classList.add("hidden");
    state.selectedRun = res.run_id;
    refresh();
  } catch (err) {
    $("#f-error").textContent = String(err.message || err);
  }
};
$("#detail-close").onclick = () => { state.selectedTask = null; render(); };

refresh();
connectSSE();