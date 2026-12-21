import * as markdownIt from "./markdown-it.min.js";
import { drawTree, topology } from "./tree.js";
export const esc = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const sourceText = (text) => esc(text).replace(/\r/g, "&#13;");
export const money = (value) =>
  value == null ? "Unlimited" : "$" + value.toFixed(2);
export const cap = (text) =>
  text === "needs_test"
    ? "Needs testing"
    : text[0].toUpperCase() + text.slice(1);
const badge = (status, text = cap(status)) =>
  `<span class="badge ${status}">${esc(text)}</span>`;
const demo = (run) =>
  /^csv-\d+$/.test(run.id) && run.title === "Instrument timeline";
const name = (run) => esc(run.title || run.goal.split("\n")[0]);
// Vendored npm markdown-it 14.1.1 browser build. Never load model-supplied
// resources or let a relative link navigate the local controller.
const markdown = (globalThis.markdownit ?? markdownIt.default)({ html: false, breaks: true });
markdown.validateLink = (url) => /^https?:\/\//i.test(url);
// The board's content security policy disallows inline styles.
for (const rule of ["th_open", "td_open"]) {
  markdown.renderer.rules[rule] = (tokens, index, options, env, renderer) => {
    const token = tokens[index];
    const align = /^text-align:(left|right|center)$/.exec(token.attrGet("style"));
    if (align) token.attrs[token.attrIndex("style")] = ["class", "align-" + align[1]];
    return renderer.renderToken(tokens, index, options);
  };
}
markdown.renderer.rules.image = (tokens, index, options, env, renderer) =>
  markdown.utils.escapeHtml(
    renderer.renderInlineAsText(tokens[index].children, options, env),
  );
markdown.renderer.rules.link_open = (tokens, index, options, env, renderer) => {
  tokens[index].attrSet("rel", "noreferrer noopener");
  tokens[index].attrSet("target", "_blank");
  return renderer.renderToken(tokens, index, options);
};
export function formatted(text) {
  return `<div class="prose">${markdown.render(String(text ?? ""))}</div>`;
}
function reviewNote(value) {
  if (!value || value === "Test this page in a browser and record the result.")
    return "This version predates automated browser testing.";
  const report = value.replace(
    / (\d+[.)] (?:PASS|FAIL|PARTIAL|INCOMPLETE)\b)/g,
    "\n$1",
  );
  const gaps = report
    .split("\n")
    .filter((line) => /^\d+[.)] (?:PARTIAL|INCOMPLETE|FAIL)\b/.test(line));
  if (!gaps.length) return formatted(report);
  return (
    formatted(gaps.join("\n")) +
    `<details><summary>All findings</summary>${formatted(report)}</details>`
  );
}
function brief(goal) {
  const [first, ...rest] = goal.split(/\n\s*\n/);
  return `<div class="lead brief">${formatted(first)}</div>${rest.length ? `<details class="instructions"><summary>Instructions</summary>${formatted(rest.join("\n\n"))}</details>` : ""}`;
}
export const runLink = (run, t) =>
  "#run/" +
  encodeURIComponent(run.id) +
  (t ? "/" + encodeURIComponent(t.id) : "");
const opening = `<button class="primary" data-action="new">＋ New run</button>`;
const date = (time) =>
  new Date(time * 1000).toLocaleString([], {
    dateStyle: "medium",
    timeStyle: "short",
  });

function welcome() {
  return `<section class="welcome">
<h2>Start your first run</h2>
<p class="lead">Give a worker a goal, a check and a limit.</p>
<div class="split">
<section class="panel"><h2 class="ribbon">Try the live demo</h2>
<div class="padded"><h2>Feedback triage</h2><p>Which problem should a notes app fix first? Watch workers classify app reviews and support tickets, then rank fixes by the number of users affected.</p>
<div class="sample"><div><small>Read</small>3 weeks</div><strong>→</strong><div><small>Classify</small>12 quotes</div><strong>→</strong><div><small>Rank</small>3 fixes</div></div>
<span>Synthetic data · Offline Python workers · $0</span></div></section>
<section class="panel padded"><h2>Use your own model</h2><p>Connect Ollama, LM Studio or a cloud provider, then submit your own job with text files and an acceptance check.</p>
<div class="actions"><a class="button" href="#workers">Manage workers ↗</a></div></section></div></section>`;
}

export function newerRun(runs, run) {
  const latest = runs.at(-1);
  if (!latest || latest.id === run.id) return "";
  const replay = runs
    .slice(runs.indexOf(run) + 1)
    .findLast((r) => r.goal === run.goal && r.check_spec === run.check_spec);
  const next = replay || latest;
  const label = replay ? "Newer run for this goal" : "Latest run";
  return `<a class="newer" href="${runLink(next)}"><span>${label} · <b>${name(next)}</b></span><span>${esc(cap(next.status))} →</span></a>`;
}

function breadcrumb(run, t) {
  return `<div class="crumbs label"><button data-action="history">Runs</button> / <a href="${runLink(run)}">${t ? "Run board · " : ""}${esc(run.id)}</a>${t ? " / " + esc(t.role) : ' <button data-action="history" aria-label="Switch runs">⌄</button>'}</div>`;
}
function readEvent(e) {
  try {
    return { ...e, ...JSON.parse(e.detail) };
  } catch {
    return e;
  }
}
export function tasksFor(state, run) {
  const runs = new Map(state.runs.map((r) => [r.id, r]));
  const byTask = (rows, key) => {
    const index = new Map();
    for (const row of rows || []) {
      const id = key(row);
      if (!index.has(id)) index.set(id, []);
      index.get(id).push(row);
    }
    return index;
  };
  const history = byTask(
    state.events,
    (e) => e.task_id || (e.type === "guidance" && run?.root_task_id),
  );
  const calls = byTask(state.attempts, (a) => a.task_id);
  return state.tasks.map((t) => {
    const project = !state.events;
    const current = runs.get(t.run_id) || run;
    const attempts = calls.get(t.id) || [];
    const latest = attempts.findLast((a) => a.started_at);
    const events = (history.get(t.id) || []).map(readEvent);
    const checks = events.filter((e) => e.type === "check");
    if (!project && t.status === "needs_test")
      checks.push(events.findLast((e) => e.type === "test_requested"));
    const published = events
      .filter((e) => e.type === "artifact_published")
      .at(-1);
    const worker = state.workers.find(
      (w) => w.id === (t.last_worker || latest?.worker_id || t.worker_id),
    );
    const scripted = demo(current) && worker?.kind === "scripted";
    const root = !t.parent_id,
      repair = t.id.endsWith("-repair");
    const documentInfo = t.document && JSON.parse(t.document);
    const role = documentInfo
      ? documentInfo.level
        ? "Summary merge"
        : "Document section"
      : root
        ? "Root task"
        : repair
          ? "Repair"
          : demo(current)
            ? t.id.endsWith("read-ms")
              ? "Reader B"
              : "Reader A"
            : t.reply_name === "function.js"
              ? "Function"
              : "Subtask";
    const pending =
      t.last_status === "dispatched" ||
      attempts.some((a) => a.status === "dispatched");
    const status =
      t.status === "repair"
        ? "ready"
        : t.status === "halted" && pending
          ? "halting"
          : t.status;
    const last = checks.at(-1);
    const summary =
      t.status === "waiting"
        ? demo(current) && last && !last.passed
          ? "Waiting for timestamp repair"
          : "Waiting for inputs"
        : status === "halting"
          ? "Waiting for in-flight calls"
          : t.error ||
            {
              running:
                repair && demo(current)
                  ? "Retrying the two-row fixture"
                  : (t.last_kind || latest?.kind) === "repair"
                    ? "Repairing the previous output"
                    : (t.last_kind || latest?.kind) === "plan"
                      ? "Planning the page and its checks"
                      : "Working on the task",
              checking:
                events.findLast((e) => e.type === "browser_step")?.action ||
                "Running acceptance check",
              needs_test: "Review incomplete · Open for evidence and retest",
              ready: "Waiting for a worker",
              done: project
                ? "Output saved"
                : last?.passed
                  ? demo(current) && !root && !repair
                    ? "Reader fixture passed"
                    : "Acceptance check passed"
                  : "Finished without a check",
            }[status] ||
            cap(status);
    return {
      ...t,
      run: current,
      finder: state.finder,
      files:
        t.files || (status === "done" && published?.files) || last?.files || [],
      started: t.started_at || latest?.started_at || t.updated_at,
      count: t.attempts_made ?? attempts.filter((a) => a.started_at).length,
      phase: t.status === "repair" ? "Repair queued" : cap(status),
      status,
      role,
      documentInfo,
      events,
      attempts,
      checks,
      published,
      summary,
      scripted,
      owner: worker?.name || "Unassigned",
      root,
      repair,
    };
  });
}
const working = (t) => ["running", "checking", "halting"].includes(t.status);
const laneFor = (t) =>
  t.status === "done"
    ? "done"
    : working(t)
      ? "running"
      : t.status === "ready" || t.status === "waiting"
        ? "queued"
        : "blocked";

// Bound the DOM on long documents. Keep totals over the entire collection.
const pageSize = 24;
function limited(rows, key, view, render) {
  const limit = view?.limits.get(key) || pageSize;
  const more = rows.length - limit;
  const control =
    more > 0
      ? `<button class="more" data-action="more" data-list="${esc(key)}" data-limit="${limit + pageSize}">Show ${Math.min(more, pageSize)} more · ${more} left</button>`
      : "";
  return rows.slice(0, limit).map(render).join("") + control;
}

function card(t, project) {
  const live = !t.recorded && working(t);
  return `<article class="card ${t.status}" data-task="${esc(t.id)}" data-status="${esc(t.status)}"><a class="open-task" href="${runLink(t.run, t)}">
 <small>${esc(project ? t.run.id : t.role)}<span>${esc(t.phase)}</span></small>
 <h3>${esc(t.title)}</h3><p>${project && !t.root ? name(t.run) : t.root ? "Run owner" : t.document ? t.role : t.scripted ? "Local worker" : "Worker"} · ${esc(t.owner)}</p>
 <div class="summary">${t.documentInfo && t.status === "done" ? (t.documentInfo.level ? "Read merged summary →" : "Read section summary →") : esc(t.summary)}</div>
 ${live ? `<div class="elapsed">Attempt ${t.count || 1} · <time data-start="${t.started}"></time></div>` : ""}</a>${project ? downloads(t, true) : ""}</article>`;
}
function lanes(tasks, grouped, project = false, view) {
  const columns = new Map();
  for (const t of tasks) {
    const key = grouped ? t.owner : laneFor(t);
    if (!columns.has(key)) columns.set(key, []);
    columns.get(key).push(t);
  }
  const groups = grouped
    ? [...columns.keys()]
    : [
        "running",
        "queued",
        ...(columns.has("blocked") ? ["blocked"] : []),
        "done",
      ];
  const headings = {
    running: "Running",
    queued: "Queued",
    blocked: "Needs attention",
    done: "Done",
  };
  const empty = {
    running: "No work in progress",
    queued: "Nothing waiting",
    done: "Completed tasks appear here",
  };
  return `<div class="lanes ${groups.length === 1 ? "one" : groups.length === 4 ? "four" : ""}">${groups
    .map((key) => {
      const items = columns.get(key) || [];
      const title = grouped ? key : headings[key];
      // Show active work and eligible tasks before dependencies that must wait.
      if (grouped)
        items.sort((a, b) => Number(working(b)) - Number(working(a)));
      if (!grouped && key === "queued")
        items.sort(
          (a, b) =>
            Number(a.status === "waiting") - Number(b.status === "waiting"),
        );
      const list = limited(
        items,
        (grouped ? "worker:" : "lane:") + key,
        view,
        (t) => card(t, project),
      );
      return `<section class="lane ${grouped ? "running" : key}">
      <h3>${esc(title)}<span>${items.length}</span></h3>
      <div class="stack">${list || `<p class="empty-lane">${empty[key]}</p>`}</div></section>`;
    })
    .join("")}</div>`;
}
function taskHeading(tasks, grouped, title) {
  const active = tasks.filter(working).length;
  return `<div class="boardtitle"><h2>${title}</h2><div>${active ? `<span class="pulse">${active} active</span> · ` : ""}${tasks.length} task${tasks.length === 1 ? "" : "s"} · <button class="text" data-action="group">Group by ${grouped ? "worker" : "status"} ﹀</button></div></div>`;
}
export function projects(state, grouped, view) {
  const tasks = tasksFor(state);
  const latest = state.runs.at(-1);
  const active = state.runs.filter((r) => r.status === "running");
  const current = active.at(-1) || latest;
  const documentRuns = active.length ? active : latest ? [latest] : [];
  return `<div class="topline"><button class="text" data-action="history">Runs · ${state.runs.length} ⌄</button>
    <div class="actions"><button data-action="find">Search files</button><button data-action="reading" title="Find Dorothy in three Oz excerpts with offline Python workers">▶ Reading Oz</button><button data-action="feedback">▶ Watch live demo</button>${opening}</div></div>
    <h1>Project board</h1>
    <p class="lead">${active.length ? `${active.length} running · ` : ""}${current ? `${active.length ? "" : "Latest run · "}<a class="current-run" href="${runLink(current)}">${name(current)} →</a>` : "Try Reading Oz to follow three books, or watch the Feedback triage demo."}</p>
    ${documentRuns
      .reverse()
      .map((r) => {
        const members = tasks.filter((t) => t.run_id === r.id);
        return (
          (members.some((t) => t.document || t.paged)
            ? traceMap(r, members, view)
            : "") +
          (members.some((t) => t.paged)
            ? ""
            : documentProgress(r, tasks, true, view))
        );
      })
      .join("")}
    ${taskHeading(tasks, grouped, "All tasks")}${lanes(tasks, grouped, true, view)}
    ${!current ? welcome() : ""}`;
}

// Reconstruct status changes from recorded events. Never enqueue work during playback.
export function replaySteps(state) {
  const steps = [];
  const byId = new Map(state.tasks.map((t) => [t.id, t]));
  for (const event of state.events.map(readEvent)) {
    const task = byId.get(event.task_id);
    if (!task) continue;
    let status;
    if (event.type === "task_created") status = "ready";
    if (event.type === "task_status") status = event.status;
    if (event.type === "dispatch" && event.attempt?.endsWith("-review"))
      status = "checking";
    if (status)
      steps.push({ id: task.id, status, ts: event.ts, error: event.error });
  }
  return steps;
}
export function replayBoard(run, tasks, playback, grouped, view) {
  const { steps, index, paused } = playback;
  const states = new Map();
  for (const step of steps.slice(0, index + 1)) states.set(step.id, step);
  const cards = tasks
    .filter((t) => states.has(t.id))
    .map((t) => {
      const step = states.get(t.id);
      return {
        ...t,
        status: step.status === "repair" ? "ready" : step.status,
        phase: cap(step.status),
        recorded: true,
        summary: step.error || date(step.ts),
      };
    });
  const elapsed = (steps[index].ts - steps[0].ts).toFixed(1);
  return `<div class="topline">${breadcrumb(run)}<div class="actions">
    <button data-action="pause">${paused ? "Resume" : "Pause"}</button><button class="primary" data-action="stop-replay">Exit replay</button></div></div>
    <h1>${name(run)}</h1><p class="lead">Recorded activity · Step ${index + 1} of ${steps.length} · +${elapsed}s</p>
    <progress aria-label="Replay progress" max="${steps.length}" value="${index + 1}"></progress>
    ${documentProgress(run, cards, false, view)}
    ${taskHeading(cards, grouped, "Task replay")}${lanes(cards, grouped, false, view)}`;
}

function continueButton(run, tasks) {
  if (
    run.status === "running" ||
    tasks.some((t) => t.status === "halting" || t.check_cmd)
  )
    return "";
  return '<button data-action="continue">Continue</button>';
}

function feedbackProgress(run, tasks) {
  const classifiers = tasks.filter((t) => t.digest);
  const owner = tasks.find((t) => t.root);
  if (classifiers.length !== 2 || !owner) return "";
  const result = (t) => {
    const check = t.checks.at(-1);
    if (t.status !== "done" || !check?.passed) return esc(t.phase);
    if (t !== owner) {
      const labels = check.observed.split(", ");
      return `<div class="labels">${labels.map((label) => `<span>${esc(label.replace("=", " · "))}</span>`).join("")}</div>`;
    }
    const [headline, ...rows] = check.observed.trim().split("\n");
    return `<div>${esc(headline)}</div>${rows
      .map((line) => {
        const percent = line.match(/\((\d+)%\)$/)?.[1];
        return `<div class="priority"><progress aria-label="${esc(line)}" max="100" value="${percent}"></progress>${esc(line)}</div>`;
      })
      .join("")}`;
  };
  return `<section class="feedback-track" aria-label="Feedback analysis">
    ${[...classifiers, owner]
      .map(
        (t) => `<a href="${runLink(run, t)}" class="${t.status}">
      <b>${esc(t.title)} ↗</b><div class="outcome">${result(t)}</div>
    </a>`,
      )
      .join("")}
  </section>`;
}

const finished = (items) => items.filter((t) => t.status === "done").length;

function documentRow(run, file, items, view) {
  const done = finished(items);
  const active = items.filter(working);
  const attention = items.find((t) => laneFor(t) === "blocked");
  const next =
    active[0] ||
    attention ||
    items.find((t) => t.status === "ready") ||
    items.find((t) => t.status !== "done") ||
    items.at(-1);
  const label = file || "Collection summary";
  const people = new Set((active.length ? active : items).map((t) => t.owner));
  const worker = people.size === 1 ? esc(next.owner) : people.size + " workers";
  const phase = active.length > 1 ? active.length + " active" : next.phase;
  const key = "doc-" + items[0].id;
  const open = view?.open.has(key);
  const parts = open
    ? limited(items, key, view, (t) => {
        const { start, end, children } = t.documentInfo;
        const title =
          file && t.title.startsWith(file + " · ")
            ? t.title.slice(file.length + 3)
            : t.title;
        const info = end
          ? `Bytes ${start + 1}–${end}`
          : children?.length
            ? `${children.length} inputs`
            : "";
        return `<a class="doc-task" href="${runLink(run, t)}">
      <span><b>${esc(title === "summary" ? "File summary" : title)} ↗</b><span class="doc-meta">${esc(info)}</span></span>
      <span>${esc(t.owner)}</span>
      ${badge(t.status, t.phase)}
    </a>`;
      })
    : "";
  return `<details class="doc-row" data-panel="${esc(key)}" ${open ? "open" : ""}>
    <summary><span class="doc-name">${esc(label)}</span>
      <span class="doc-meter">${done}/${items.length}<progress value="${done}" max="${items.length}" aria-label="${esc(label)} tasks completed"></progress></span>
      <span class="doc-worker">${worker}</span>${badge(next.status, phase)}
    </summary>
    <div class="doc-parts">${parts}</div>
  </details>`;
}

function documentProgress(run, tasks, project, view) {
  // Project rows arrive in update order. Node IDs preserve the source order.
  const members = tasks.filter((t) => t.run_id === run.id);
  const nodes = members
    .filter((t) => t.documentInfo)
    .sort((a, b) => a.id.localeCompare(b.id));
  if (!nodes.length) return "";
  const levels = new Map(),
    files = new Map();
  for (const t of nodes) {
    const { level, file } = t.documentInfo;
    if (!levels.has(level)) levels.set(level, []);
    levels.get(level).push(t);
    if (!files.has(file)) files.set(file, []);
    files.get(file).push(t);
  }
  const stages = [...levels.entries()]
    .sort(([a], [b]) => a - b)
    .map(([level, items]) => {
      const count = finished(items);
      const label = level ? "Merge " + level : "Sections";
      return `<div class="${items.some(working) ? "working" : ""}"><b>${label}</b> ${count}/${items.length}<progress aria-label="${label}" max="${items.length}" value="${count}"></progress></div>`;
    })
    .join("");
  const consumers = members.filter((t) => t.digest);
  const done = finished(nodes);
  const root = members.find((t) => t.root);
  const ready = done === nodes.length;
  const summary = ready
    ? consumers.length
      ? `One digest shared by ${consumers.length} tasks`
      : "Summary ready for the final task"
    : "Overlapping sections → ordered summaries → final task";
  const count = files.size - Number(files.has(undefined));
  const overview = project
    ? `<a href="${runLink(run)}">${name(run)} ↗</a>`
    : "";
  const result =
    ready && root && !root.recorded
      ? ` · <a class="doc-result" href="${runLink(run, root)}">${root.status === "done" ? "Review result and sources" : "Final task · " + esc(root.phase)} →</a>`
      : "";
  return `<section class="panel document-progress" aria-label="Document processing · ${name(run)}">
    <div class="doc-heading"><h2>Document processing</h2>${overview}
    <span>${count ? count + (count === 1 ? " file" : " files") + " · " : ""}${done}/${nodes.length} tasks done</span></div>
    <div class="doc-stages">${stages}</div>
    ${limited([...files], "files:" + run.id, view, ([file, items]) => documentRow(run, file, items, view))}
    <p>${summary}${result}</p>
  </section>`;
}

function sourceSpans(t) {
  if (t.reading?.source_error)
    return '<p class="alert">' + esc(t.reading.source_error) + '</p>';
  const list = t.reading?.passages || [];
  return list
    .map(
      (s) =>
        `<details class="trace-source"><summary>${esc(s.file)}${s.reference ? " · via " + esc(s.reference) : ""} · bytes ${s.start.toLocaleString()}–${s.end.toLocaleString()} (end excluded)</summary><div class="reading-text passage">${sourceText(s.text)}</div></details>`,
    )
    .join("");
}

function historyPanel(t) {
  const rows = t.reading?.history;
  if (!rows?.length) return "";
  return `<details class="trace-history"><summary>Evidence history · ${rows.length}${t.reading.more ? "+" : ""} reads</summary>
  ${rows
    .map((r) => {
      const d = r.detail;
      return `<div><small>${esc(r.attempt)} · ${esc(r.kind)}</small>
      ${
        r.version
          ? `<p>${esc(r.producer)} · ${esc(r.version)}</p><div class="reading-text">${formatted(r.summary)}</div>`
          : d.file
            ? `<p>${esc(d.file)} · bytes [${d.start}, ${d.end})</p>`
            : d.query !== undefined
              ? `<p>“${esc(d.query)}” · ${d.hits} matches ${d.shown != null ? " · " + d.shown + " supplied to reader" : ""} ${d.complete === false ? "· incomplete scan" : ""}</p>`
              : esc(r.producer)
      }
    </div>`;
    })
    .join("")}
  ${t.reading.more ? "<p>First 100 reads shown. Use Run.trace to page through the rest.</p>" : ""}
  </details>`;
}

function traceMap(run, tasks, view) {
  const index = new Map(tasks.map((t) => [t.id, t]));

  const selected = tasks.find(
    (t) => encodeURIComponent(t.id) === view?.selected,
  );
  const current = selected || tasks.find(working) || tasks.find((t) => t.root);
  if (!current || !tasks.some((t) => t.root)) return "";
  const path = (t) => runLink(run) + "//" + encodeURIComponent(t.id);
  const graph = topology(tasks);
  const here = graph.nodes.get(current.id);
  const groups = new Map();
  for (const t of tasks.slice().sort((a, b) => a.id.localeCompare(b.id))) {
    const d = t.documentInfo;
    const label = t.root
      ? "Answer"
      : d?.stage === "Merge"
        ? d.pass === 2
          ? "Reconcile"
          : "Combine"
        : d?.stage || (d ? (d.level ? "Merge" : "Read") : "Subtasks");
    if (!groups.has(label)) groups.set(label, []);
    groups.get(label).push(t);
  }
  const strip = [...groups]
    .map(([label, items]) => {
      const target =
        items.find(working) ||
        items.find((t) => t.status !== "done") ||
        items[0];
      return `<a href="${path(target)}" class="${items.includes(current) ? "picked" : ""}"><b>${esc(label)}</b> ${finished(items)}/${items.length}
      <progress value="${finished(items)}" max="${items.length}" aria-label="${esc(label)} completed"></progress></a>`;
    })
    .join("");
  const neighbors = (label, list, side, children = false) =>
    list.length
      ? `<div class="trace-side ${side}"><small>${label} · ${list.length}</small>
    ${limited(list, "trace:" + current.id + label, view, ({ t, reason }) => `<div><a href="${path(t)}" class="trace-node ${t.status}"><b>${esc(t.title)} ↗</b><span>${esc(reason || t.phase)}</span></a>${children && t.summary_text != null ? summaryText(t) : ""}</div>`)}
    </div>`
      : "";
  const packed = current.events.findLast((e) => e.type === "evidence_packed");
  const earlier = index.get(current.reading?.earlier);
  const calls = tasks.flatMap((t) =>
    t.events.filter((e) => e.type === "document_call"),
  );
  const tokens = calls.every(
    (e) =>
      Number.isFinite(e.prompt_tokens) && Number.isFinite(e.completion_tokens),
  )
    ? calls.reduce((sum, e) => sum + e.prompt_tokens + e.completion_tokens, 0)
    : null;
  const usage = calls.length
    ? ` · ${calls.length} model call${calls.length === 1 ? "" : "s"}${tokens === null ? "" : " · " + tokens.toLocaleString() + " total tokens"}`
    : "";
  const scans = current.events.filter((e) => e.type === "document_scan");

  const activity = tasks
    .flatMap((t) =>
      t.events
        .filter((e) => e.type === "evidence_packed")
        .map((e) => ({ e, t })),
    )
    .sort((a, b) => a.e.id - b.e.id);
  const chart = activity.length
    ? `<div class="trace-activity">
    <small>Evidence per attempt · ${activity.length > 48 ? "last 48 of " : ""}${activity.length}</small>
    <div class="trace-bars">${activity
      .slice(-48)
      .map(({ t, e }) => {
        const description =
          t.title +
          " · " +
          e.evidence.toLocaleString() +
          " / " +
          e.ceiling.toLocaleString() +
          (e.tokenizer === "bytes" ? " estimated tokens" : " tokens");
        return `<a title="${esc(description)}" aria-label="${esc(description)}" href="${path(t)}" class="${current.id === t.id ? "picked" : ""}">
       <svg viewBox="0 0 10 30" preserveAspectRatio="none" aria-hidden="true"><rect x="0" width="10" y="${30 - (30 * e.evidence) / e.ceiling}" height="${(30 * e.evidence) / e.ceiling}" rx="1"/></svg></a>`;
      })
      .join("")}</div>
    <small>Share of evidence allowance</small></div>`
    : "";
  const meter = packed
    ? `<div class="trace-meter"><span>Evidence · ${packed.evidence.toLocaleString()} / ${packed.ceiling.toLocaleString()} ${packed.tokenizer === "bytes" ? "estimated tokens" : "tokens"}</span>
    <meter min="0" max="${packed.window}" value="${packed.evidence}" aria-label="Evidence in context"></meter><small>${packed.window.toLocaleString()} context window</small></div>`
    : "";
  return `<section class="panel trace-map" aria-label="Reading trace">
    <div class="doc-heading"><h2>Reading trace</h2><button data-action="find" data-run="${esc(run.id)}">Find exact text</button><span aria-live="polite">${run.status === "running" ? "Live · " : ""}${finished(tasks)} of ${tasks.length} tasks done${usage}</span></div>
    ${current.worker_id === "freight-reader" ? `<p>Offline Python rules · Change only part 8 to compare decisions. <button data-action="freight" data-category="${run.title.endsWith("A") ? "B" : "A"}">Run class ${run.title.endsWith("A") ? "B" : "A"} ↗</button></p>` : ""}
    <div class="trace-workspace">
      <div class="tree-panel">
        ${drawTree(graph, current, path, esc)}
        <div class="trace-strip">${strip}</div>${chart}
      </div>
      <div class="tree-inspector">
      <div class="trace-center"><small>${selected ? "Selected node" : "Following activity"}</small><a href="${runLink(run, current)}" class="trace-node selected ${current.status}"><b>${esc(current.title)} ↗</b><span>${esc(current.phase)}</span></a>
      ${meter}</div>
      <div class="trace-actions"><a href="${path(current)}">${selected ? "Selected" : "Inspect this task"} · ${esc(current.role)}</a>
       ${selected ? `<a href="${runLink(run)}">Follow activity ↗</a>` : ""}
       <a href="${runLink(run, current)}">Open card →</a></div>
    <div class="trace-detail">
    ${
      selected
        ? `<div class="trace-answer">
       ${earlier?.summary_text != null ? `<div class="trace-comparison"><div><a href="${path(earlier)}">First reading ↗</a>${summaryText(earlier)}</div><div><b>Rereading</b>` : ""}
       ${current.summary_text != null ? summaryText(current) : current.status === "done" ? formatted(current.checks.at(-1)?.observed || "") : esc(current.summary)}
       ${earlier?.summary_text != null ? "</div></div>" : ""}
       </div>`
        : ""
    }
      ${neighbors("Children", here.children, "from", true)}
      ${neighbors("Parent", here.parent ? [here.parent] : [], "to")}
      ${neighbors(
        "Additional inputs",
        here.incoming.map((e) => ({
          t: e.source.t,
          reason: [...e.labels].join(", "),
        })),
        "from",
      )}
      ${neighbors(
        "Also used by",
        here.outgoing.map((e) => ({
          t: e.target.t,
          reason: [...e.labels].join(", "),
        })),
        "to",
      )}
     ${
       selected
         ? `<div class="trace-evidence">
       ${sourceSpans(current)}${historyPanel(current)}${current.reading?.passage != null ? `<details><summary>Original passage</summary><div class="reading-text passage">${sourceText(current.reading.passage)}</div></details>` : ""}
       ${scans.map((s) => `<p>“${esc(s.query)}” · ${s.hits} matches · ${s.complete ? "scan complete" : "more pages available"}</p>`).join("")}
     </div>`
         : ""
     }
     </div></div></div>
  </section>`;
}

export function board(run, tasks, grouped, view) {
  const active = run.status === "running";
  const halting = tasks.some((t) => t.status === "halting");
  return `<div class="topline">${breadcrumb(run)}<div class="actions">${continueButton(run, tasks)}${active ? '<button class="text" data-action="halt">Halt run</button>' : '<button data-action="replay">▶ Replay activity</button>'}${opening}</div></div>
 <h1>${name(run)}</h1>${brief(run.title || run.goal.includes("\n") ? run.goal : run.check_spec || "Run overview")}
 <div class="run-totals">
 ${downloads(tasks.find((t) => t.root))}
 <section class="panel metrics">
 ${
   run.cloud_budget === null
     ? `<div><small>Provider billing</small>Cost unknown</div><div><small>Dollar cap</small>None</div>`
     : `<div><small>Cloud spent / cap</small>${money(run.budget_charged)} / ${money(run.cloud_budget)}</div>
 <div><small>Reserved</small>${money(run.budget_reserved)}</div>`
 }
 <div><small>Calls used</small>${run.calls_made}${run.max_calls === null ? " · Unlimited" : " of " + run.max_calls}</div>
 <div><small>${active ? "Time left" : "Run status"}</small>${active ? '<span id="timer">—</span>' : halting ? "Halting" : cap(run.status)}</div>
 </section></div>
 ${run.error ? `<p class="alert">${esc(run.error)}</p>` : ""}
 ${tasks.some((t) => t.document || t.paged) ? traceMap(run, tasks, view) : ""}
 ${!tasks.some((t) => t.paged) ? documentProgress(run, tasks, false, view) : ""}
 ${run.id.startsWith("feedback-") ? feedbackProgress(run, tasks) : ""}
 ${taskHeading(tasks, grouped, "Task board")}${lanes(tasks, grouped, false, view)}`;
}

function resultLabel(file) {
  const parts = file.split("/");
  if (["versions", "artifacts"].includes(parts[0]) && parts.length > 2)
    return parts.slice(2).join("/");
  return parts.at(-1);
}

function downloads(task, compact = false) {
  if (
    !task?.files.length ||
    task.recorded ||
    !["done", "needs_test", "failed", "blocked"].includes(task.status)
  )
    return "";
  const ready = task.status === "done";
  return `<div class="downloads ${compact ? "compact" : "panel"}">
    ${compact ? "" : `<b>${ready ? "Result" : "Candidate · not verified"}</b>`}
    ${task.files
      .map((file) => {
        const query = new URLSearchParams({
          run_id: task.run.id,
          path: file,
          download: "1",
        });
        const raw = file.split("/").at(-1);
        const filename = esc(resultLabel(file));
        const url =
          "/api/artifact/" + encodeURIComponent(raw) + "?" + esc(query);
        if (task.finder) {
          const args = `data-run="${esc(task.run.id)}" data-file="${esc(file)}"`;
          return `<div class="file-actions">
            <button class="primary" data-action="download" ${args} title="Save to ~/Downloads/Myrmia">↓ Download ${filename}</button>
            <button class="text" data-action="reveal" ${args} aria-label="Show ${filename} in Finder">Show in Finder</button>
          </div>`;
        }
        return `<a class="button primary" download="${esc(raw)}" href="${url}">↓ Download ${filename}</a>`;
      })
      .join("")}
    ${!compact && task.status === "needs_test" ? link(task.run, task.files[0], "View source") : ""}
    ${compact && !ready ? "<small>Candidate</small>" : ""}
  </div>`;
}

function link(run, file, label) {
  if (!file) return "";
  const query = new URLSearchParams({ run_id: run.id, path: file });
  return `<a target="_blank" rel="noopener" href="/api/artifact?${esc(query)}">${esc(label || resultLabel(file))} ↗</a>`;
}

function timeline(t, example) {
  const entries = [];
  function add(title, subtitle, status = "running") {
    entries.push(
      `<li class="${status}"><b>${esc(title)}</b><p>${esc(subtitle)}</p></li>`,
    );
  }
  let version = 0;
  for (const event of t.events) {
    if (event.type === "continued")
      add("Continued", "Previous status · " + cap(event.previous));
    if (event.type === "document_lookup") {
      const indexed = /^(doc-\d+)-(\d+)$/.exec(event.node);
      const target = indexed?.[1] === "doc-000000"
        ? t.run.root_task_id
        : t.run.id + ":" + (indexed?.[1] || event.node);
      const link = indexed
        ? runLink(t.run) + "//" + encodeURIComponent(target) + "/" + indexed[2]
        : runLink(t.run, { id: target });
      entries.push(
        `<li class="checking"><b>Read ${esc(event.kind)} · ${esc(event.bytes)} bytes</b><p><a href="${link}">${esc(event.source)} ↗</a></p></li>`,
      );
    }
    if (event.type === "openjev")
      add(
        "OpenJev Flash",
        (event.planning_allowed ? "Asked the planner" : "One writer") +
          (event.score == null
            ? " · no score"
            : " · " + event.label + " " + event.score.toFixed(3)),
      );
    if (event.type === "routing") {
      const score =
        event.score == null ? "" : " · score " + event.score.toFixed(3);
      const plan = event.planning_allowed ? "Planning allowed" : "One author";
      add(
        event.reason === "accepted"
          ? "Routed to " + event.worker
          : "Fallback to " + event.worker,
        (event.label || "Unrecognized") +
          score +
          " · " +
          event.reason +
          " · " +
          plan,
      );
    }
    if (event.type === "plan_fallback")
      add("Using original brief", event.reason);
    if (event.type === "function_repair")
      add("Revising " + event.signature, event.reason);
    if (event.type === "page_plan") {
      const parts = event.functions.map((f) => f.signature);
      add(
        "Page plan",
        parts.length
          ? "Split · " + parts.join(" · ")
          : event.decision === "fallback"
            ? "Invalid plan · Falling back to one author."
            : "One author owns the page.",
      );
      if (event.reason) add("Why this plan", event.reason);
      if (event.design) add("First view", event.design);
      if (event.checks) add("Suggested browser checks", event.checks);
    }
    if (event.type === "browser_step")
      entries.push(
        `<li class="checking"><details><summary>${esc(event.action)}</summary><p>${esc(event.observation)}</p></details></li>`,
      );
    if (event.type === "test_observation")
      add("Browser test observation", event.note);
    if (event.type === "test_requested")
      add(
        "Browser test incomplete",
        event.evidence === "Test this page in a browser and record the result."
          ? "Waiting for a browser review."
          : event.evidence,
        "blocked",
      );
    if (event.type === "check") {
      version++;
      if (event.verdict === "NO VERDICT")
        add("No verdict on v" + version, event.evidence, "blocked");
      else if (event.passed === null)
        add("Output saved", "No acceptance check defined");
      else if (!event.passed)
        add(
          "Check failed on v" + version,
          example && event.observed
            ? "Observed " + event.observed.replace(" → ", " before ") + "."
            : event.evidence,
          "blocked",
        );
      else
        add(
          t.root ? "Root check passed" : "Check passed",
          example
            ? "Run owner published report v" + version + "."
            : event.evidence,
          "done",
        );
    }
    if (
      event.type === "dispatch" &&
      t.attempts.find((a) => a.id === event.attempt)?.kind === "repair"
    )
      add("Repair started", "The worker received the failed check.");
    if (event.type === "ack")
      add("Guidance acknowledged", `Rev ${event.revision} · ${event.note}`);
    if (
      event.type === "guidance" &&
      !t.events.some((e) => e.type === "ack" && e.revision === event.revision)
    )
      add("Guidance pending", event.note);
    if (event.type === "blocked") add("Task blocked", event.reason, "blocked");
    if (event.type === "attempt_failed")
      add("Attempt failed", event.error, "blocked");
    if (event.type === "late_return")
      add("Late result ignored", "The branch was closed.", "halted");
    if (
      event.type === "dispatch" &&
      version > 0 &&
      t.checks[version - 1]?.passed === false &&
      t.attempts.find((a) => a.id === event.attempt)?.kind === "integrate"
    )
      add(
        "Repair returned",
        example && t.scripted
          ? "Worker converted 2 s to 2,000 ms."
          : "Checking the revised output.",
      );
  }
  if (
    !entries.length ||
    (["running", "checking", "halted", "halting"].includes(t.status) &&
      !(
        t.status === "checking" &&
        t.events.some((e) => e.type === "browser_step")
      ))
  )
    add(cap(t.status), t.summary, t.status);
  return entries.join("");
}

function summaryText(t, repeated = new Set()) {
  if (t.summary_text == null)
    return `<p>${t.status === "done" ? "Saved summary unavailable." : "No published summary yet."}</p>`;
  if (!t.oz) return `<div class="reading-text">${formatted(t.summary_text)}</div>`;
  return t.oz
    .map(
      ({ file, offsets, story }) =>
        `<div class="reading-matches">
      ${t.oz.length > 1 ? `<strong>${esc(file)}</strong>` : ""}
      <div class="reading-text">${esc(story)}</div>
      ${
        offsets.length
          ? `<details ${repeated.size ? "open" : ""}>
        <summary>${offsets.length} ${offsets.length === 1 ? "mention" : "mentions"} of Dorothy</summary>
        <p>Byte offsets from 0 · ${offsets.map((n) => (repeated.has(file + ":" + n) ? `<mark title="Repeated in another input">${esc(n)}</mark>` : esc(n))).join(", ")}</p>
      </details>`
          : "<p>0 mentions of Dorothy</p>"
      }
    </div>`,
    )
    .join("");
}

function readingPanel(run, t, tasks) {
  if (!t.reading) return "";
  const { children, passage, source_error } = t.reading;
  const byId = new Map(tasks.map((child) => [child.id, child]));
  const parent = byId.get(t.parent_id);
  const inputs = children.map((key) => byId.get(key)).filter(Boolean);
  const meta = t.documentInfo;
  const oz = t.oz;
  let context = "";
  if (t.reading.passages?.length || (t.paged && source_error)) {
    context = `<div class="reading-context"><h3>Original evidence</h3>${sourceSpans(t)}${inputs.map((child) => `<h3><a href="${runLink(run, child)}">Input summary ↗</a></h3>${summaryText(child)}`).join("")}</div>`;
  } else if (meta && !meta.level && meta.start != null && meta.end != null) {
    const text = sourceText(passage);
    context = `<div class="reading-context">
      <div class="doc-heading"><h3>Original passage</h3><span>Bytes ${meta.start + 1}–${meta.end}</span></div>
      ${
        passage == null
          ? `<p>${esc(source_error || "Passage unavailable.")}</p>`
          : `<div class="reading-text passage">${oz ? text.replace(/\bDorothy\b/g, "<mark>Dorothy</mark>") : text}</div>`
      }
    </div>`;
  } else if (inputs.length || meta) {
    const repeated = new Set();
    let explanation = "";
    if (meta) {
      explanation =
        "The worker was asked to combine these summaries in order and remove overlap.";
      const matches = inputs.map((child) => child.oz);
      if (oz && matches.length && matches.every(Boolean)) {
        const seen = new Set();
        for (const { file, offsets } of matches.flat()) {
          for (const n of offsets) {
            const key = file + ":" + n;
            if (seen.has(key)) repeated.add(key);
            seen.add(key);
          }
        }
        const count = (matches) =>
          matches.reduce((total, { offsets }) => total + offsets.length, 0);
        const counts = matches.map(count);
        const repeats = counts.reduce((a, b) => a + b, 0) - count(oz);
        explanation = `${counts.join(" + ")} matches${repeats ? " − " + repeats + " repeated" : ""} = ${count(oz)} distinct mentions. The reader counts each byte offset once per book. ${meta.file ? "It joins the scene notes in order." : "It keeps the opening sentence from each book."}`;
      } else if (
        t.worker_id === "feedback-demo" ||
        t.worker_id === "feedback-live"
      ) {
        explanation =
          "The reader keeps one record per cohort ID, even when a comment appears in overlapping sections.";
      }
    }
    const label = (child) => {
      const prefix = meta?.file && meta.file + " · ";
      return prefix && child.title.startsWith(prefix)
        ? child.title.slice(prefix.length)
        : child.title;
    };
    context = `<div class="reading-context">
      <h3>${meta ? (t.status === "done" ? "How the summaries were combined" : "Summaries to combine") : "Document summary"}</h3>
      ${explanation ? `<p>${esc(explanation)}</p>` : ""}
      <div class="reading-inputs">${inputs
        .map(
          (child, i) => `
        <div class="reading-input">
          <div class="doc-heading"><a href="${runLink(run, child)}">${meta ? i + 1 + ". " : ""}${esc(label(child))}&nbsp;→</a>
          ${child.status === "done" ? "" : badge(child.status, child.phase)}</div>
          ${summaryText(child, repeated)}
        </div>`,
        )
        .join("")}</div>
    </div>`;
  }
  return `<section class="panel reading" aria-label="Document reader">
     ${
       meta || t.summary_text != null
         ? `<div class="reading-output"><div class="doc-heading">
       <h2>${!meta ? "Answer" : meta.level ? "Merged summary" : "Section summary"}</h2>
       ${parent ? `<a href="${runLink(run, parent)}">${parent.document ? "Open next merge" : "Open final task"} →</a>` : ""}
     </div>${summaryText(t)}</div>`
         : ""
     }
     ${context}
     ${oz ? '<p class="reading-credit">Offline demo · Reviewed scene notes accompany the passages. Python counts mentions and combines the notes.</p>' : ""}
  </section>`;
}

export function detail(run, t, tasks) {
  const example = demo(run) && t.root;
  const expected = t.expected && JSON.parse(t.expected);
  const checks = t.checks
    .map(
      (c, i) => `<tr>
 <td>${link(run, c.files?.[0], (example ? "report" : "output") + " v" + (i + 1)) || "v" + (i + 1)}</td>
 <td>${c.browser || c.type === "test_requested" ? "See browser activity" : (t.document || t.summary_text != null) && c.passed ? esc(c.evidence) : !expected && !t.check_cmd && !example && c.observed ? formatted(c.observed) : esc(c.observed || c.evidence)}</td>
 <td>${c.verdict === "NO VERDICT" ? badge("blocked", "No verdict") : c.passed === null ? badge("ready", "Unchecked") : c.passed ? badge("done", "Passed") : badge("blocked", c.type === "test_requested" ? "Needs testing" : "Failed")}</td></tr>`,
    )
    .join("");
  const last = t.checks.at(-1),
    done = t.status === "done";
  const files = (done ? t.published?.files : null) || last?.files || [];
  const inputs = t.events.find((e) => e.type === "inputs")?.files || [];
  const related = tasks.filter(
    (o) => o.id === t.parent_id || o.parent_id === t.id || o.id === t.digest,
  );
  const calls =
    t.attempts.filter((a) => a.started_at).length +
    t.events.filter((e) => e.type === "tool_round" || e.type === "review_round").length -
    t.events.filter((e) => e.type === "dispatch_cancelled" && e.first === false).length;
  const total = (key, filter) =>
    money(t.attempts.filter(filter).reduce((s, a) => s + (a[key] || 0), 0));
  const controls =
    run.status === "running" ||
    (run.status === "completed" &&
      run.cloud_budget !== null &&
      !tasks.some((t) => t.check_cmd) &&
      (run.max_calls === null || run.calls_reserved < run.max_calls) &&
      (!run.deadline || run.deadline > Date.now() / 1000));
  return `<div class="topline">${breadcrumb(run, t)}<div class="actions">
 ${continueButton(run, tasks)}
 ${t.root && run.status === "failed" && !inputs.length && tasks.length === 1 && t.worker_id && !t.check_cmd && t.check_spec ? '<button data-action="retry">Try again</button>' : ""}
 ${(controls && !["blocked", "halting", "halted"].includes(t.status)) || (t.status === "blocked" && run.status === "running") ? '<button data-action="guide">Guide</button>' : ""}
 ${run.status === "running" && !["done", "halting", "halted", "failed"].includes(t.status) ? '<button class="danger" data-action="halt">Halt</button>' : ""}</div></div>
 <div class="heading"><h1>${esc(t.title)}</h1>${badge(t.status)}</div>
 ${t.document || t.paged ? `<a class="doc-result" href="${runLink(run)}//${encodeURIComponent(t.id)}">Trace inputs and uses →</a>` : ""}
 ${readingPanel(run, t, tasks)}
 ${historyPanel(t)}
 ${downloads(t)}
 ${
   t.status === "needs_test"
     ? `<div class="actions review-actions"><button class="primary" data-action="browser-test">Run browser agent</button><button class="text" data-action="result">Manual review</button></div>
 <div class="alert review-note"><b>Browser review pending</b> ${reviewNote(last?.evidence)}${t.exports?.length ? `<br>Expected files · ${t.exports.map(esc).join(", ")}` : ""}</div>`
     : ""
 }
 <p class="lead"><a href="${runLink(run)}">${name(run)}</a> / Owner: ${esc(t.owner)}</p>
 ${t.status === "blocked" && last ? `<p class="alert">${esc(t.summary)}</p>` : ""}
 <div class="split">
 <section class="panel check"><h3 class="ribbon">Acceptance check</h3>
 <div class="padded">${(t.check_spec || t.goal).includes("\n") ? formatted(t.check_spec || t.goal) : `<h2>${esc(t.check_spec || t.goal)}</h2>`}
 ${brief(example ? "Fixture: A records 2 s. B records 1,500 ms." : t.check_spec ? t.goal : expected ? "Exact file contents" : t.check_cmd ? "Executable check" : t.document ? `Summary must contain text and fit within ${JSON.parse(t.document).limit} UTF-8 bytes.` : "No check defined")}
 ${checks ? `<table class="${example ? "fixture" : ""}"><thead><tr><th>Artifact</th><th>${example ? "Observed order" : "Observed output"}</th><th>Check</th></tr></thead><tbody>${checks}</tbody></table>` : `<p class="alert">${esc(t.summary)}</p>`}
 ${example ? '<p class="expected">Expected order</p><h3>B (1,500 ms), then A (2,000 ms)</h3>' : expected ? `<p class="expected">Expected · ${esc(expected.name)}</p><pre>${esc(expected.content)}</pre>` : ""}</div></section>
 <section class="panel padded activity"><h3>Activity</h3><ol>${timeline(t, example)}</ol></section>
 </div>
 ${
   last && t.status !== "needs_test"
     ? `<section class="artifacts"><b>${done && last.passed ? (last.manual || last.browser ? "Browser-tested artifacts" : t.document ? "Summary · length checked" : t.check_spec && !t.expected && !t.check_cmd ? "Model-reviewed artifacts" : "Verified artifacts") : done ? "Artifacts" : "Latest candidate"}</b>
 ${files.map((f) => link(run, f)).join("")}${link(run, last.check, `check-v${t.checks.length}.txt`)}
 <span>${run.cloud_budget === null ? "Provider billed · cost unknown" : "Cloud spent " + total("actual_cost", () => true)}</span></section>`
     : ""
 }
 <div class="row under"><a href="${runLink(run)}">← Task board</a>
 <span>${calls} ${calls === 1 ? "call" : "calls"} · ${run.cloud_budget === null ? "No dollar cap" : total("est_cost", (a) => ["dispatched", "reserved"].includes(a.status)) + " reserved"}</span></div>
 ${
   t.source_notes
     ? `<details class="panel padded source-notes"><summary>Compare with source excerpts</summary>
 <p>Selected passages from the original files. Check important claims against the full text.</p>
 <pre>${esc(t.source_notes)}</pre>${inputs.map((f) => link(run, f)).join(" ")}</details>`
     : ""
 }
 <details class="panel padded"><summary>Inputs, dependencies and check history</summary>
 ${formatted(t.goal)}
 ${inputs.map((f) => link(run, f)).join(" ")}
 ${related.map((o) => `<p>${o.id === t.parent_id ? "Parent" : o.id === t.digest ? "Shared digest" : "Dependency"} · <a href="${runLink(run, o)}">${esc(o.title)} →</a></p>`).join("")}
 ${t.checks.map((c, i) => `<p>v${i + 1} · ${(c.files || []).map((f) => link(run, f)).join(" ")} ${link(run, c.check, "Evidence")} · ${esc(c.evidence)}</p>`).join("")}
 </details>`;
}

export function workers(state) {
  const list = state.workers.filter((w) => w.kind !== "scripted");
  return `<div class="topline"><div class="label">Local controller</div><div class="actions"><button data-action="server">＋ External server</button><button data-action="cloud">＋ Add cloud worker</button><button data-action="add" class="primary">＋ Local model</button></div></div>
 <h1>Workers</h1><p class="lead">Local models run in LM Studio or Ollama. Connect OpenAI, Anthropic or Hugging Face, or add a server over SSH. Remote workers require explicit selection.</p>
 <div class="registry">${
   list
     .map((w) => {
       const test = w.last_test && JSON.parse(w.last_test);
       return `<section class="panel padded"><div class="row"><h3>${esc(w.name)}</h3>${badge(w.enabled ? "done" : "ready", w.enabled ? "Enabled" : "Disabled")}</div>
 <p>${esc(w.endpoint || w.kind)} · ${w.provider ? esc(w.provider === "ssh" ? "SSH agent" : { keychain: "Myrmia Keychain", existing: "Existing Keychain", env: "Environment" }[w.credential_source]) + " · " : ""} ${w.est_cost_per_call === null ? "Unknown cost" : money(w.est_cost_per_call) + " per call"}</p>
 <div class="row"><div class="actions">
 <button data-action="tier" data-id="${esc(w.id)}">Tier ${w.tier} ⌄</button>
 <button data-action="enable" data-id="${esc(w.id)}">${w.enabled ? "Disable" : "Enable"}</button>
 ${w.local || w.provider ? `<button class="primary" data-action="test" data-id="${esc(w.id)}">Test · ${w.provider === "ssh" ? "SSH" : w.provider ? "cloud" : "$0"}</button>` : ""}</div>
 <span>${test ? `${test.ok ? "Passed" : "Failed"} · ${esc(test.latency_s)}s · ${date(w.last_tested_at)}` : "Untested"}</span></div>
 ${test && !test.ok ? `<p class="alert">${esc(test.error || test.content)}</p>` : ""}</section>`;
     })
     .join("") ||
   `<section class="panel padded"><h2>Connect your first worker</h2><p>Start Ollama or LM Studio on this computer to discover available models.</p><button data-action="add">Discover models →</button></section>`
 }</div>`;
}
