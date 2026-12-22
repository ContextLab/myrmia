import { offerWalkthrough } from "./walkthrough.js";
import { resizeTrees } from "./tree.js";
window.addEventListener("resize", resizeTrees);
import { modelSearch, searchPanel, sshPanel, sshConnection } from "./models.js";
import {
  esc,
  cap,
  newerRun,
  board,
  detail,
  workers,
  projects,
  replaySteps,
  replayBoard,
  tasksFor,
  runLink,
} from "./views.js";
const $ = (selector) => document.querySelector(selector);
const modal = $("dialog");
let state,
  run,
  task,
  grouped = false,
  serial = 0,
  timer;
const toast = (text) => {
  const notice = $("#notice");
  notice.textContent = text;
  notice.hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => (notice.hidden = true), 4500);
};

async function api(path, body) {
  const response = await fetch(
    "/api/" + path,
    body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : {},
  );
  const data = await response.json();
  if (!response.ok) {
    const error = Error(data.error || "Request failed");
    error.submission = data.submission_id;
    error.planningCalls = data.planning_calls;
    error.terminalDraft = data.terminal_draft;
    throw error;
  }
  return data;
}
function countdown() {
  for (const clock of document.querySelectorAll("[data-start]")) {
    const seconds = Math.max(
      0,
      Math.floor(Date.now() / 1000 - Number(clock.dataset.start)),
    );
    clock.textContent =
      Math.floor(seconds / 60) +
      "m " +
      String(seconds % 60).padStart(2, "0") +
      "s";
  }
  if (!$("#timer")) return;
  let left = Math.max(0, Math.ceil(run.deadline - Date.now() / 1000));
  const pad = (n) => String(n).padStart(2, "0");
  $("#timer").textContent = run.deadline
    ? `${pad(Math.floor(left / 60))}m ${pad(left % 60)}s`
    : "No deadline";
}
let playback, stepTimer;
function advanceReplay() {
  clearTimeout(stepTimer);
  if (!playback || playback.paused) return;
  stepTimer = setTimeout(() => {
    if (++playback.index >= playback.steps.length) playback = null;
    render();
    advanceReplay();
  }, 1100);
}
let renderedRoute, renderedMarkup;
const limits = new Map();
function updateMain(html) {
  if (renderedMarkup === html && renderedRoute === location.hash) return;
  const motion =
    renderedRoute === location.hash &&
    !matchMedia("(prefers-reduced-motion: reduce)").matches;
  const positions = new Map();
  if (renderedRoute === location.hash)
    for (const card of document.querySelectorAll("[data-task]")) {
      positions.set(card.dataset.task, {
        rect: card.getBoundingClientRect(),
        status: card.dataset.status,
      });
    }
  renderedRoute = location.hash;
  renderedMarkup = html;
  $("main").innerHTML = html;
  if (!positions.size && !motion) return;
  const movements = [];
  for (const card of document.querySelectorAll("[data-task]")) {
    const old = positions.get(card.dataset.task);
    const rect = card.getBoundingClientRect();
    if (!old) {
      if (motion)
        card.animate(
          [
            { opacity: 0, transform: "translateY(-12px)" },
            { opacity: 1, transform: "none" },
          ],
          300,
        );
    } else {
      const dx = old.rect.x - rect.x,
        dy = old.rect.y - rect.y;
      if (motion && (dx || dy))
        card.animate(
          [
            { transform: `translate(${dx}px,${dy}px)`, zIndex: 2 },
            { transform: "translate(0,0)", zIndex: 2 },
          ],
          { duration: 460, easing: "cubic-bezier(.2,.75,.25,1)" },
        );
      if (old.status === card.dataset.status) continue;
      if (motion)
        card.animate(
          [
            { backgroundColor: "var(--color)" },
            { backgroundColor: "var(--paper)" },
          ],
          950,
        );
    }
    movements.push(
      card.querySelector("h3").textContent + " · " + cap(card.dataset.status),
    );
  }
  if (movements.length) $("#changes").textContent = movements.join(". ");
}
function openPassage() {
  const passage = Number(location.hash.split("/")[4]);
  if (passage) {
    const item = document.querySelectorAll(".tree-inspector .trace-source")[
      passage - 1
    ];
    if (item) {
      item.open = true;
      item.scrollIntoView({ block: "nearest" });
    }
  }
}

function render() {
  const [view, id, tid] = location.hash.slice(1).split("/");
  const sameRoute = renderedRoute === location.hash;
  if (!sameRoute) limits.clear();
  const lists = {
    limits,
    selected: location.hash.split("/")[3],
    open: new Set(
      sameRoute
        ? Array.from(
            document.querySelectorAll("main .doc-row[open]"),
            (d) => d.dataset.panel,
          )
        : [],
    ),
  };
  run =
    state.runs.find((r) => encodeURIComponent(r.id) === id) ||
    state.runs.at(-1);
  const isWorkers = view === "workers";
  for (const tab of ["workers", "board"])
    $("#" + tab).setAttribute(
      "aria-current",
      (tab === "workers") === isWorkers ? "page" : "false",
    );
  let html;
  task = null;
  if (isWorkers) html = workers(state);
  else if (!id || !run) html = projects(state, grouped, lists);
  else {
    const tasks = tasksFor(state, run);
    task = tasks.find((t) => encodeURIComponent(t.id) === tid);
    if (playback && (playback.runId !== run.id || run.status === "running")) {
      playback = null;
      clearTimeout(stepTimer);
    }
    html = task
      ? detail(run, task, tasks)
      : playback
        ? replayBoard(run, tasks, playback, grouped, lists)
        : board(run, tasks, grouped, lists);
    html = newerRun(state.runs, run) + html;
  }
  document.title =
    (isWorkers
      ? "Workers"
      : !id
        ? "Project board"
        : task?.title || run?.title || "Run board") + " · Myrmia";
  const active = document.activeElement;
  const focus =
    sameRoute &&
    active.closest("main") &&
    (active.getAttribute("href") || active.dataset.action);
  const detailFocus =
    sameRoute && active.closest("main summary")?.parentElement.dataset.panel;
  const expanded = new Set(
    sameRoute
      ? Array.from(
          document.querySelectorAll("main details:not(.doc-row)"),
          (d, i) => d.open && i,
        )
      : [],
  );
  const inspector = $(".tree-inspector");
  const scroll = sameRoute && inspector?.scrollTop;
  updateMain(html);
  resizeTrees();
  document.querySelectorAll("main details:not(.doc-row)").forEach((d, i) => {
    if (expanded.has(i)) d.open = true;
  });
  if (scroll && $(".tree-inspector")) $(".tree-inspector").scrollTop = scroll;
  if (!sameRoute && $(".tree-inspector")) $(".tree-inspector").scrollTop = 0;
  if (!sameRoute) openPassage();
  if (detailFocus)
    Array.from(document.querySelectorAll("main .doc-row"))
      .find((d) => detailFocus === d.dataset.panel)
      ?.querySelector("summary")
      .focus({ preventScroll: true });
  if (focus)
    Array.from(document.querySelectorAll("main a,main button"))
      .find(
        (el) =>
          (el.getAttribute("href") || el.dataset.action) === focus &&
          el.dataset.list === active.dataset.list &&
          el.classList.contains("doc-task") ===
            active.classList.contains("doc-task"),
      )
      ?.focus({ preventScroll: true });
  countdown();
}
function reloadBoard() {
  location.reload();
}
async function refresh() {
  const request = ++serial;
  const [, id, tid, selected] = location.hash.split("/");
  try {
    const snapshot = await api(
      id
        ? "state?run_id=" +
            id +
            (tid || selected ? "&task_id=" + (tid || selected) : "")
        : "projects",
    );
    if (request !== serial) return;
    if (state?.ui_revision && snapshot.ui_revision !== state.ui_revision) {
      // A server restart can change the scripts. Preserve any draft until the dialog closes.
      if (modal.open)
        modal.addEventListener("close", reloadBoard, { once: true });
      else reloadBoard();
      return;
    }
    state = snapshot;
    if (id && !state.runs.some((r) => encodeURIComponent(r.id) === id)) {
      location.hash = "board";
      return;
    }
    render();
  } catch (e) {
    toast(e.message);
  }
}
let suspendedRun;
function restoreRun(worker) {
  if (!suspendedRun) return;
  const { form, eligible, hash } = suspendedRun;
  suspendedRun = null;
  if (location.hash !== hash) return;
  // Before the first worker exists, the dialog only has connection buttons.
  // Build the full form now that the worker has been registered.
  if (!eligible.length) return newRun(worker?.id);
  modal.replaceChildren(form);
  if (worker) {
    const select = form.elements.worker;
    if (!eligible.some((w) => w.id === worker.id)) {
      eligible.push(worker);
      select.add(new Option(worker.name + " · " + worker.endpoint, worker.id));
    }
    select.value = worker.id;
    select.dispatchEvent(new Event("input", { bubbles: true }));
    select.onchange();
  }
  if (!modal.open) modal.showModal();
  form.elements.goal.focus();
}
function dialog(title, body, label, handler) {
  modal.innerHTML = `<form><div class="row"><h2 id="dialog-title">${title}</h2><button type="button" class="text close" aria-label="Close" data-action="close">×</button></div>
 ${body}<div class="error" role="alert"></div>
 ${label ? `<div class="actions end"><button type="button" data-action="close">Cancel</button><button class="primary" type="submit">${label}</button></div>` : ""}</form>`;
  modal.querySelector("form").onsubmit = async (e) => {
    e.preventDefault();
    if (!handler) return;
    const submit = e.submitter || e.target.querySelector("[type=submit]");
    if (!submit || submit.disabled) return;
    submit.disabled = true;
    try {
      const data = Object.fromEntries(new FormData(e.target));
      const response = await handler(data, e.target);
      if (response?.id && suspendedRun) {
        const snapshot = await api("projects");
        state.workers = snapshot.workers;
        restoreRun(snapshot.workers.find((w) => w.id === response.id));
        await refresh();
        return;
      }
      modal.close();
      if (response?.run_id) location.hash = runLink({ id: response.run_id });
      await refresh();
    } catch (err) {
      $(".error").textContent = err.message;
      traceLink(e.target, err.submission);
    } finally {
      submit.disabled = false;
    }
  };
  if (!modal.open) modal.showModal();
  modal.querySelector("textarea,input,select")?.focus();
}
const tierField = (value) =>
  `<label>Tier<input name="tier" type="number" required min="1" max="99" value="${value}"></label>`;
function limitFields(continuing = false) {
  return `<div class="fields limits"><div><label><span>${continuing ? "Calls from now" : "Max calls"}<span id="minimum"></span></span><input type="number" name="max_calls" required min="${continuing ? 1 : 2}" value="8"></label>
 <label class="consent"><input type="checkbox" name="unlimited"> Unlimited calls</label></div>
 <div><label>${continuing ? "Time from now" : "Deadline"}<input name="deadline" value="10m" required></label>
 <label class="consent"><input type="checkbox" name="untimed"> No deadline</label></div></div>
 <p id="limit-note" hidden>Repairs have a separate retry limit. Worker errors and missing evidence can still stop work.</p>`;
}
function setupLimits(form, prior) {
  const fields = form.elements;
  function sync() {
    fields.max_calls.disabled = fields.unlimited.checked;
    fields.deadline.disabled = fields.untimed.checked;
    form.querySelector("#limit-note").hidden = !fields.unlimited.checked;
  }
  fields.unlimited.onchange = fields.untimed.onchange = sync;
  if (prior) {
    fields.unlimited.checked = prior.max_calls === null;
    fields.untimed.checked = !prior.deadline;
  }
  sync();
}
function showRenewal(form, target) {
  const output = form.querySelector("#renewal");
  const submit = form.querySelector("[type=submit]");
  const when = (value) => value ? new Date(value * 1000).toLocaleString() : "no deadline";
  let revision = 0;
  let confirmation;
  async function update() {
    const current = ++revision;
    confirmation = null;
    submit.disabled = true;
    output.textContent = "Checking new limits…";
    const fields = form.elements;
    try {
      const result = await api("preview-resume", {
        ...target,
        max_calls: fields.unlimited.checked ? null : fields.max_calls.value,
        deadline: fields.untimed.checked ? null : fields.deadline.value,
      });
      if (current !== revision || !form.isConnected) return;
      const c = result.current;
      const money = (n) => n === null ? "unknown" : "$" + n;
      const caps = result.call_labels;
      const allowance = result.additional_calls === null ? "Unlimited" : caps.allowance;
      output.textContent = [
        allowance + " calls from confirmation. Estimated expiry " + when(result.deadline) + ".",
        "Run limit " + caps.previous + " → " + caps.updated +
          ". Previous expiry " + (result.previous_expiry ?? "no deadline") + ".",
        result.linked ? "Submission limit " + caps.current + " → " + caps.new +
          " including " + c.planning + " planning calls. Initial limit " + caps.initial +
          ", handoff " + caps.handoff + "." : "",
        c.dispatched + " calls already sent. " + c.held + " held.",
        "Charged " + money(c.charged) + ", held " + money(c.committed) +
          ", spending cap " + (c.budget === null ? "unlimited" : money(c.budget)) + ".",
        "Previewed " + when(result.projected_at) + ". " + result.notice,
        result.awaits_response ? "Extend without a note. Work stays stopped until you answer the pending question." : "",
      ].filter(Boolean).join(" ");
      confirmation = result.confirmation;
      submit.disabled = false;
    } catch (error) {
      if (current === revision) output.textContent = error.message;
    }
  }
  form.addEventListener("input", (event) => {
    if (event.target.closest(".limits")) update();
  });
  update();
  return () => {
    if (!confirmation) throw new Error("Wait for a valid preview.");
    return confirmation;
  };
}
function readLimits(data) {
  if (data.unlimited) data.max_calls = null;
  if (data.untimed) data.deadline = null;
  data.allow_cloud = data.allow_cloud === "on";
  return data;
}
async function attachments(form) {
  const fields = form.elements;
  const folder = [...fields.folder.files];
  const files = [...fields.files.files];
  if (folder.length && files.length)
    throw Error("Choose a folder or text files.");
  if (folder.length) {
    if (
      folder.length > 4096 ||
      folder.reduce((n, f) => n + f.size, 0) > 64000000
    )
      throw Error("Choose up to 4096 files and 64 MB per folder.");
    const project = [];
    for (const file of folder) {
      const bytes = new Uint8Array(await file.arrayBuffer());
      let binary = "";
      for (let i = 0; i < bytes.length; i += 16384)
        binary += String.fromCharCode(...bytes.subarray(i, i + 16384));
      project.push({
        path: file.webkitRelativePath.split("/").slice(1).join("/"),
        data: btoa(binary),
      });
    }
    return { files: [], project };
  }
  if (files.reduce((n, f) => n + f.size, 0) > 12000000)
    throw Error("Choose up to 12 MB of text files.");
  return {
    files: await Promise.all(
      files.map(async (f) => {
        let content;
        try {
          content = new TextDecoder("utf-8", {
            fatal: true,
            ignoreBOM: true,
          }).decode(await f.arrayBuffer());
        } catch {
          throw Error("Choose a UTF-8 text document for " + f.name);
        }
        if (content.includes("\0") || content.startsWith("%PDF-"))
          throw Error("Use a project folder for " + f.name + ".");
        return { name: f.name, content };
      }),
    ),
  };
}

function traceLink(form, key, onLoad) {
  const panel = form.querySelector("#draft-trace");
  if (!panel || !key) return;
  panel.dataset.key = key;
  const container = panel.querySelector("section");
  container.replaceChildren();
  panel.hidden = false;
  let generation = 0;
  const load = async () => {
    const turn = ++generation;
    const current = () => panel.ontoggle === load && generation === turn;
    if (!panel.open) return;
    container.replaceChildren();
    try {
      const trace = await api("submission", { key });
      if (!current()) return;
      if (onLoad && trace.id !== key) throw new Error("Unexpected submission");
      if (onLoad) onLoad(trace);
      container.replaceChildren();
      const output = offerWalkthrough(container, trace);
      const requests = trace.requests || [
        { id: trace.id, request: trace.request },
      ];
      const versions = requests.map(({ id, request }, index) => {
        const title = !index
          ? "Original request"
          : request.origin === "submit"
            ? "Submitted request"
            : request.origin === "preview"
              ? "Preview request"
              : "Revised draft";
        const heading = document.createElement("h4");
        heading.textContent = title + " · " + id;
        const goal = document.createElement("pre");
        goal.textContent = request.goal;
        output.append(heading, goal);
        return { title, heading };
      });
      const choice = trace.events.find((e) => e.kind === "question" && e.data.decision_kind === "delivery");
      if (choice) {
        const panel = document.createElement("pre");
        const decision = trace.events.find((e) => e.kind === "response" && e.data.id === choice.data.id);
        panel.textContent = decision
          ? (decision.data.denied ? "Delivery declined · " : "Caller delivery choice · ") + decision.data.answer
          : [
              choice.data.question,
              "Submission " + trace.id + " · Question " + choice.data.id,
              JSON.stringify(choice.data.scope, null, 2),
              "The original deadline continues. Stop a standalone board before running myrmia respond with the submission ID, question ID and JSON array with --delivery, or a reason with --deny. In an embedded board use the owning Client.respond_delivery.",
            ].join("\n");
        output.append(panel);
      }
      const limits = trace.events
        .filter(
          (e) =>
            e.kind === "limits" && (!e.submission || e.submission === trace.id),
        )
        .at(-1)?.data;
      const used =
        trace.events.filter((e) => e.kind === "planning_call").length -
        trace.events.filter((e) => e.kind === "not_sent" && e.data.planning)
          .length;
      const balance = trace.run
        ? trace.run.max_calls == null
          ? null
          : trace.run.max_calls - trace.run.calls_reserved
        : limits?.calls == null
          ? null
          : limits.calls - used;
      const deadline = trace.run ? trace.run.deadline : limits?.deadline;
      const summary = document.createElement("p");
      summary.textContent = [
        trace.run?.status || trace.status,
        used + " planning calls",
        balance == null ? "" : balance + " calls left after reservations",
        deadline
          ? "Deadline " + new Date(deadline * 1000).toLocaleString()
          : "",
        trace.run?.error ||
          trace.events.find((e) => e.kind === "error")?.data.message,
      ]
        .filter(Boolean)
        .join(" · ");
      output.append(summary);
      // Keep navigation local to the trace dialog. Page hashes select board views.
      const navigation = document.createElement("section");
      const destinations = new Map();
      function target(task, caption, element) {
        if (!destinations.has(task)) destinations.set(task, []);
        destinations.get(task).push([caption, element]);
      }
      for (const { title, heading } of versions) target(null, title, heading);
      target(null, "Status and balance", summary);
      output.append(navigation);
      for (const question of trace.pending || []) {
        if (question.decision_kind === "delivery") continue;
        const row = document.createElement("section");
        const label = document.createElement("label");
        const permission = question.decision_kind === "permission";
        const change = question.decision_kind === "change";
        const heading = document.createElement("h4");
        const scope = document.createElement("p");
        const kind = permission ? "Permission" : change ? "Changed brief" : "Clarification";
        heading.textContent = kind + " · version " + question.version + " · " + question.task;
        scope.style.whiteSpace = label.style.whiteSpace = "pre-wrap";
        scope.textContent = "Task scope · " + question.scope;
        row.append(heading, scope);
        row.style.overflowWrap = "anywhere";
        label.textContent = "Model question · " + question.question;
        const hint = document.createElement("p");
        hint.textContent = permission
          ? "Approve only this step within current limits. Enter an audit reason. It stays local."
          : change
            ? "Enter revised instructions for this assignment. Different files or outputs need a new request."
            : "Enter your answer. A denial stops the run.";
        label.append(hint);
        const reply = document.createElement("textarea");
        reply.maxLength = 3000;
        label.append(reply);
        row.append(label);
        const error = document.createElement("p");
        error.setAttribute("role", "alert");
        for (const deny of [false, true]) {
          const button = document.createElement("button");
          button.type = "button";
          button.textContent = deny
            ? "Deny and stop"
            : permission ? "Approve this step"
            : change ? "Apply revised brief"
            : "Answer within remaining limits";
          button.onclick = async () => {
            button.disabled = true;
            try {
              await api("respond", {
                run_id: trace.run_id,
                question: question.id,
                reply: reply.value,
                decision: deny ? null : permission ? "approve" : change ? "revise" : null,
                deny,
              });
              if (current()) await load();
            } catch (e) {
              error.textContent = e.message;
              button.disabled = false;
            }
          };
          row.append(button);
        }
        row.append(error);
        output.append(row);
      }
      const manifest = trace.result_manifest;
      if (manifest) {
        const heading = document.createElement("h4");
        heading.textContent = manifest.contract_recorded
          ? "Recorded outputs · fulfillment unassessed"
          : "No output contract recorded";
        output.append(heading);
        for (const item of manifest.items) {
          const row = document.createElement("p");
          row.style.overflowWrap = "anywhere";
          const label = item.source && item.target && item.source !== item.target
            ? item.source + " → " + item.target
            : item.target || item.source;
          row.textContent = [item.description, label, item.status.replaceAll("_", " ")]
            .filter(Boolean)
            .join(" · ");
          output.append(row);
        }
      }
      for (const entry of trace.results || []) {
        const group = document.createElement("details");
        const title = document.createElement("summary");
        title.textContent =
          (entry.event === "artifact_version"
            ? "Candidate"
            : entry.current
              ? "Current publication"
              : "Earlier or intermediate publication") +
          " · " +
          entry.task +
          " · " +
          entry.fulfillment;
        group.append(title);
        for (const path of entry.files) {
          const link = document.createElement("a");
          link.textContent = path;
          link.download = path.split("/").at(-1);
          link.href =
            "/api/artifact?" +
            new URLSearchParams({ run_id: trace.run_id, path });
          group.append(link, document.createElement("br"));
        }
        target(
          entry.task,
          title.textContent.split(" · ")[0] + " " + entry.files.join(", "),
          group,
        );
        group.classList.add("walk-destination");
        output.append(group);
      }
      const save = document.createElement("button");
      save.type = "button";
      save.classList.add("walk-destination");
      save.textContent = "Download private trace";
      save.onclick = () => {
        const link = document.createElement("a");
        link.href = URL.createObjectURL(
          new Blob([JSON.stringify(trace, null, 2)], {
            type: "application/json",
          }),
        );
        link.download = trace.id + ".json";
        link.click();
        setTimeout(() => URL.revokeObjectURL(link.href), 10000);
      };
      output.append(save);
      for (const item of [
        ...requests.map((entry) => ({ kind: "Request", ...entry })),
        { kind: "Files", entries: trace.files },
        ...(trace.tasks || []).map((task) => ({ kind: "Assignment", task })),
        ...trace.events,
        ...(trace.run
          ? [
              { kind: "Run", run: trace.run },
              { kind: "Segments", segments: trace.segments },
              { kind: "Attempts", attempts: trace.attempts },
              { kind: "Run events", events: trace.run_events },
            ]
          : []),
      ]) {
        const row = document.createElement("details");
        const label = document.createElement("summary");
        label.textContent = [
          item.kind,
          item.data?.role?.kind,
          item.data?.finish,
        ]
          .filter(Boolean)
          .join(" · ");
        const pre = document.createElement("pre");
        pre.textContent = JSON.stringify(item, null, 2);
        row.append(label, pre);
        output.append(row);
        if (item.kind === "Assignment")
          target(item.task.id, "Assignment and sources", row);
        else if (
          ["Files", "Attempts", "Run events", "Run", "error"].includes(
            item.kind,
          )
        )
          target(null, item.kind, row);
        else if (
          [
            "send",
            "receive",
            "workspace",
            "question",
            "response",
            "transport_error",
            "source_read",
            "discarded_plan",
          ].includes(item.kind)
        ) {
          target(
            item.data?.role?.task || null,
            [item.id, label.textContent].join(" · "),
            row,
          );
        }
      }
      const index = document.createElement("details");
      const title = document.createElement("summary");
      title.textContent = "Jump to a task, call or result";
      index.append(title);
      navigation.append(index);
      const tasks = new Map((trace.tasks || []).map((task) => [task.id, task]));
      for (const [id, items] of destinations) {
        const heading = document.createElement("p");
        const task = tasks.get(id);
        heading.textContent = task
          ? [
              task.title,
              id,
              task.status,
              task.parent_id && "Parent " + task.parent_id,
            ]
              .filter(Boolean)
              .join(" · ")
          : id || "Submission";
        index.append(heading);
        for (const [caption, element] of items) {
          const button = document.createElement("button");
          button.type = "button";
          button.textContent = caption;
          button.onclick = () => {
            const details = element.tagName === "DETAILS";
            if (details) element.open = true;
            const focus = details ? element.querySelector("summary") : element;
            if (!details) focus.tabIndex = -1;
            focus.focus();
            focus.scrollIntoView({ block: "start" });
          };
          index.append(button, document.createTextNode(" "));
        }
      }
    } catch (error) {
      if (current()) container.textContent = error.message;
    }
  };
  panel.ontoggle = load;
  if (panel.open) load();
}

function newRun(preferredWorker) {
  const eligible = state.workers
    .filter((w) => w.enabled && (w.local || w.provider))
    .sort((a, b) => Number(!a.local) - Number(!b.local));
  dialog(
    "New run",
    ` ${
      eligible.length
        ? `<label>Worker<select name="worker"><button type="button"><selectedcontent></selectedcontent></button>${eligible.map((w) => `<option value="${esc(w.id)}">${esc(w.name)} · ${esc(w.endpoint)}</option>`).join("")}</select></label>
 <div class="actions connections"><button type="button" data-action="add" class="text">＋ Local model</button><button type="button" data-action="cloud" class="text">＋ Cloud model</button><button type="button" data-action="server" class="text">＋ External server</button></div>
 <label>Goal<textarea name="goal" required rows="3" placeholder="What would you like to make?"></textarea></label>
 <label class="consent"><input name="sole_model" type="checkbox"><span>Only this model. Skip helper models and require matching response IDs.</span></label>
 <section class="planner inset">
 <button type="button" id="draft">Draft run</button>
 <span id="draft-cost"></span>
 <p id="draft-status" role="status"></p>
 <details hidden id="draft-trace"><summary>Inspect local draft calls</summary><section></section></details>
 </section>
 <label>Title<input name="title" required maxlength="90" placeholder="Feedback triage"></label>
 <label>Instructions<textarea name="instructions" rows="3" placeholder="How should the worker approach the goal?"></textarea></label>
 <label>Acceptance check<select name="mode"><option value="review">Agent review · browser for HTML</option><option value="page">Planned HTML page · browser review</option><option value="exact">Exact file contents</option></select></label>
 <p role="status" id="mode-status" hidden></p>
 <p class="inset" id="page-info" hidden>One offline page. The worker can delegate up to three calculations. Myrmia joins the code and tests the page in Chromium. Allow at least 12 calls including planning and review.</p>
 <details class="subtasks"><summary>Split into subtasks · optional</summary>
 <p>Each subtask gets the same worker and inputs. The owner combines the checked results and runs the final check.</p>
 <div id="parts"></div><button type="button" data-action="part">＋ Add subtask</button></details>
 <label hidden id="file-target">Output filename<input name="filename" placeholder="report.csv"></label>
 <label><span id="criterion">What should the reviewer check?</span><textarea name="check" required rows="2" placeholder="What would a correct result look like?"></textarea></label>
 <section id="attachments"><label>Text files · optional<input type="file" multiple name="files"></label>
 <label>Or a project folder<input type="file" name="folder" webkitdirectory multiple></label>
 <small>Choose only material this worker may read. All selected files are saved locally. Binary files are archived without interpretation.</small></section><p id="document-note" role="status"></p>
 <details hidden id="page-options"><summary>Reading strategy</summary>
 <label class="consent"><input type="checkbox" name="paged"><span>Use the experimental paged reader. Reread split passages after combining findings.</span></label>
 <label>Evidence share (%)<input name="evidence_percent" type="number" min="1" max="100" value="60"></label>
 <label>Token accounting<select name="accounting"><option value="bytes">Conservative UTF-8 byte estimate</option><option value="llama.cpp">Local llama.cpp tokenizer</option></select></label>
 <label>Active window in tokens<input name="active_context" type="number" min="1024" placeholder="Required for byte estimates"></label></details>
 ${limitFields()}
 <span id="local-limit">Local only · $0 cloud cap · Review calls count toward your limit</span>
 <label id="cloud-limit" class="inset consent" hidden><input type="checkbox" disabled name="allow_cloud"><span>Send the goal, instructions, files, browser observations, checks and guidance to <b id="destination"></b>. <span id="charges">I accept provider charges without a dollar cap.</span> Reviews, retries and tool calls count toward the call limit.</span></label>`
        : `<p>To submit your own job, connect a model.</p><div class="actions connections"><button type="button" data-action="add">Add local worker</button><button type="button" data-action="cloud">Add cloud worker</button><button type="button" data-action="server">External server</button></div>`
    }<section class="inset demo-options"><b>Feedback triage</b>
 <p>Rank fixes for a notes app using 12 synthetic comments from 120 users. Classify complaints with Python rules or a local model. Python checks every label and counts affected users.</p>
 <div class="actions"><button type="button" data-action="feedback">Run offline</button>
 ${eligible.length ? '<button hidden type="button" data-action="feedback-model">Classify with selected local model</button>' : ""}</div></section>
 <section class="inset demo-options"><b>Trace a shipment</b><p>Change the definition in part 8. Follow how eight rules decide which depot can ship chilled food. Offline Python workers · $0</p>
 <div class="actions"><button type="button" data-action="freight" data-category="A">Run class A</button><button type="button" data-action="freight" data-category="B">Run class B</button></div></section>
 <section class="inset demo-options"><b>Reading Oz</b>
 <p>Find Dorothy in three book excerpts. Follow the sections, file summaries and combined result. Offline Python workers · $0</p>
 <button type="button" data-action="reading">Start reading</button></section>
 <section class="inset demo-options"><b>Instrument timeline</b><p>Practice repairing a CSV merge · $0</p>
 <div class="actions"><button type="button" data-action="demo">Run demo</button><button type="button" data-action="limited">Try a 3-call limit</button></div></section>`,
    eligible.length ? "Start run" : null,
    async (data, form) => {
      const input = await attachments(form);
      delete data.folder;
      data.sole_model = form.elements.sole_model.checked;
      Object.assign(data, input);
      const files = input.files;
      if (form.dataset.draft) data.draft_id = form.dataset.draft;
      if (form.dataset.stale)
        throw Error(
          "Redraft an edited goal within this budget. For a different worker or source set, open New run.",
        );
      data.subtasks =
        data.mode === "page"
          ? []
          : Array.from(form.querySelectorAll(".part"), (row) => ({
              goal: row.querySelector("textarea").value,
              check: row.querySelector("label:last-child textarea").value,
            }));
      readLimits(data);
      if (files.length) {
        const note = form.querySelector("#document-note");
        note.textContent =
          "Checking the document size against the worker’s context…";
        const plan = await api("document-plan", data);
        if (!form.isConnected || !modal.open) throw Error("Draft closed");
        note.textContent = plan.sections
          ? plan.sections +
            " sections · " +
            plan.merges +
            " merges across " +
            plan.levels +
            " levels · at least " +
            plan.minimum +
            " calls including the final task."
          : "The input fits in one pass.";
        if (data.max_calls !== null && +data.max_calls < plan.minimum) {
          if (data.draft_id)
            throw Error(
              "This draft has too few calls left. Open New run to set a larger budget.",
            );
          const suggested =
            plan.minimum + Math.max(2, Math.ceil(plan.minimum / 5));
          if (
            !confirm(
              note.textContent +
                "\n\nRaise the limit to " +
                suggested +
                " to allow room for repairs and start this run?",
            )
          )
            throw Error(
              "Run paused. Adjust the call limit or choose Unlimited calls.",
            );
          data.max_calls = suggested;
          form.elements.max_calls.value = suggested;
        }
      }
      return api("submit", data);
    },
  );
  const form = $("dialog form");
  form.querySelector(".connections").onclick = (event) => {
    if (event.target.closest("button"))
      suspendedRun = { form, eligible, hash: location.hash };
  };
  if (eligible.length) {
    const select = form.elements.worker;
    if (eligible.some((w) => w.id === preferredWorker))
      select.value = preferredWorker;
    setupLimits(form);
    form.elements.folder.onchange = () => {
      const files = [...form.elements.folder.files];
      $("#document-note").textContent = files.length
        ? files.length +
          " files · " +
          files.reduce((n, f) => n + f.size, 0).toLocaleString() +
          " bytes"
        : "";
    };
    form.elements.files.onchange = () => {
      const files = Array.from(form.elements.files.files);
      $("#page-options").hidden = !files.length;
      const bytes = files.reduce((n, f) => n + f.size, 0);
      $("#document-note").textContent =
        bytes > 1800
          ? "Large documents are summarized in overlapping sections. Each section and merge uses a call on the selected worker."
          : "";
    };
    const planner = setupPlanner(form, eligible);
    form.elements.goal.focus();
    select.onchange = () => {
      const w = eligible.find((w) => w.id === select.value);
      const feedback = form.querySelector('[data-action="feedback-model"]');
      if (feedback) feedback.hidden = !w.local || !!w.provider;
      const consent = $("[name=allow_cloud]");
      consent.checked = false;
      consent.disabled = $("#cloud-limit").hidden = !w.provider;
      consent.required = $("#local-limit").hidden = !!w.provider;
      $("#destination").textContent = w.endpoint;
      $("#charges").textContent =
        w.provider === "ssh"
          ? "I authorize remote compute and any associated costs."
          : "I accept provider charges without a dollar cap.";
      planner(w);
    };
    select.onchange();
    const criteria = { review: "", exact: "" };
    let savedCalls = null;
    let editedCalls = false;
    form.elements.max_calls.addEventListener("input", () => {
      editedCalls = true;
      savedCalls = null;
      form.elements.allow_cloud.checked = false;
    });
    form.elements.unlimited.addEventListener("change", () => {
      form.elements.allow_cloud.checked = false;
    });
    let mode = "review";
    $("[name=mode]").onchange = (e) => {
      const notice = form.querySelector("#mode-status");
      notice.hidden = true;
      if (
        e.target.value === "page" &&
        (form.elements.files.files.length ||
          form.elements.folder.files.length ||
          form.querySelector(".part"))
      ) {
        e.target.value = mode;
        notice.textContent =
          "To plan an HTML page, first remove attachments and manual subtasks. Your current settings are unchanged.";
        notice.hidden = false;
        return;
      }
      form.elements.allow_cloud.checked = false;
      criteria[mode === "exact" ? "exact" : "review"] =
        form.elements.check.value;
      mode = e.target.value;
      const exact = mode === "exact";
      form.elements.check.value = criteria[exact ? "exact" : "review"];
      const planned = mode === "page";
      $("#page-info").hidden = !planned;
      for (const selector of [".subtasks", "#attachments", "#document-note"]) {
        const section = form.querySelector(selector);
        section.hidden = planned;
        for (const input of section.querySelectorAll("textarea,input"))
          input.disabled = planned;
      }
      const calls = form.elements.max_calls;
      if (
        planned &&
        !editedCalls &&
        +calls.value < 12 &&
        !form.elements.unlimited.checked
      ) {
        savedCalls = calls.value;
        calls.value = 16;
      } else if (!planned && savedCalls !== null) {
        if (+calls.value === 16) calls.value = savedCalls;
        savedCalls = null;
      }
      updateLimit();
      $("#file-target").hidden = !exact;
      $("[name=filename]").required = exact;
      $("#criterion").textContent = exact
        ? "Expected text · ignores one final newline"
        : "What should the reviewer check?";
      $("[name=check]").placeholder = exact
        ? "Paste the expected file here"
        : "What would a correct result look like?";
    };
  }
}
function setupPlanner(form, workers) {
  const fields = form.elements;
  const button = form.querySelector("#draft");
  const status = form.querySelector("#draft-status");
  const submit = form.querySelector("[type=submit]");
  const edited = new Set();
  let request = 0;
  let estimateRevision = 0;
  function changeParts() {
    edited.add("subtasks");
    // A child may narrow its own file selection. Let acceptance reprice
    // the current assignments even if an earlier draft is still pending.
    estimateRevision++;
    delete form.dataset.readers;
    updateLimit();
  }
  function track(e) {
    if (form.dataset.terminal) return;
    if (
      [
        "instructions",
        "check",
        "mode",
        "filename",
        "paged",
        "active_context",
        "evidence_percent",
        "accounting",
      ].includes(e.target.name)
    ) {
      estimateRevision++;
      // Keep calls already used. Let the server reprice the edited request.
      delete form.dataset.readers;
      delete form.dataset.browser;
      delete form.dataset.write;
      updateLimit();
    }
    if (
      [
        fields.goal,
        fields.worker,
        fields.sole_model,
        fields.folder,
        fields.files,
      ].includes(e.target)
    ) {
      if (e.target !== fields.allow_cloud && form.dataset.draft)
        form.dataset.stale = "true";
      if ([fields.folder, fields.files].includes(e.target))
        fields.allow_cloud.checked = false;
      request++;
      if (button.disabled)
        status.textContent =
          "Draft discarded because the goal or worker changed.";
      else
        status.textContent = form.dataset.stale
          ? "Redraft an edited goal within this budget. For a different worker or source set, open New run."
          : "";
      if (!pendingDraft) button.disabled = submit.disabled = false;
    } else if (e.target.closest(".subtasks")) changeParts();
    else if (e.target !== fields.check || fields.mode.value !== "exact")
      edited.add(e.target.name);
  }
  form.addEventListener("input", track);
  form.addEventListener("click", (e) => {
    if (e.target.closest("[data-action=part],[data-action=remove-part]"))
      changeParts();
  });
  // A first local draft can start as the user tabs into the empty form.
  // Paid calls and redrafts always need an explicit click.
  let requested = false;
  let pendingDraft = false;
  modal.addEventListener(
    "close",
    () => {
      if (form.dataset.draft)
        api("abandon", { key: form.dataset.draft }).catch(() => {});
    },
    { once: true },
  );
  fields.goal.onblur = (e) => {
    if (
      !requested &&
      !button.disabled &&
      fields.goal.value.trim() &&
      e.relatedTarget?.form === form &&
      [fields.title, fields.instructions, fields.check].includes(
        e.relatedTarget,
      ) &&
      e.relatedTarget !== fields.worker &&
      e.relatedTarget.type !== "file" &&
      !fields.files.files.length &&
      !fields.folder.files.length &&
      workers.some(
        (w) => w.id === fields.worker.value && w.local && !w.provider,
      ) &&
      !fields.title.value &&
      !fields.instructions.value &&
      !fields.check.value &&
      fields.mode.value !== "exact"
    )
      draft(true);
  };
  button.onclick = () => draft(false);
  async function draft(automatic) {
    if (form.dataset.terminal) return;
    if (!fields.goal.reportValidity()) return;
    const goal = fields.goal.value;
    if (!goal.trim()) return fields.goal.focus();
    requested = true;
    pendingDraft = true;
    const worker = workers.find((w) => w.id === fields.worker.value);
    const id = ++request;
    const current = () => form.isConnected && modal.open && id === request;
    button.disabled = submit.disabled = true;
    status.textContent = "Drafting with " + worker.name + "…";
    try {
      const input = await attachments(form);
      if (!current()) return;
      const hasFiles = input.files.length || input.project;
      if (worker.provider && hasFiles && !fields.allow_cloud.checked)
        throw Error(
          "Confirm sharing files with the selected worker before drafting.",
        );
      if (form.dataset.stale) {
        for (const name of ["title", "check", "instructions"])
          if (
            !edited.has(name) &&
            !(name === "check" && fields.mode.value === "exact")
          )
            fields[name].value = "";
        if (!edited.has("subtasks")) $("#parts").replaceChildren();
      }
      const pricedRevision = estimateRevision;
      const plan = await api("draft", {
        trace: true,
        mode: fields.mode.value,
        sole_model: fields.sole_model.checked,
        draft_id: form.dataset.draft,
        show_cost: true,
        instructions: edited.has("instructions")
          ? fields.instructions.value
          : undefined,
        check: edited.has("check") ? fields.check.value : undefined,
        filename: fields.filename?.value,
        subtasks: edited.has("subtasks")
          ? Array.from(form.querySelectorAll(".part"), (row) => ({
              goal: row.querySelector("textarea").value,
              check: row.querySelector("label:last-child textarea").value,
            }))
          : undefined,
        max_calls: fields.unlimited.checked ? null : fields.max_calls.value,
        deadline: fields.untimed.checked ? null : fields.deadline.value,
        project: input.project,
        attachments: input.files,
        paged: !!input.files.length && fields.paged.checked,
        evidence_percent: fields.evidence_percent.value,
        active_context: fields.active_context.value,
        accounting: fields.accounting.value,
        worker: worker.id,
        goal,
        allow_cloud: !!worker.provider,
        automatic,
        skip_advice:
          fields.mode.value !== "review" || !!fields.files?.files?.length,
      });
      if (!form.isConnected || !modal.open) {
        await api("abandon", { key: plan.submission_id });
        return;
      }
      form.dataset.draft = plan.submission_id;
      if (pricedRevision === estimateRevision) {
        form.dataset.readers = plan.readers ?? "";
        form.dataset.browser = plan.browser ? "1" : "0";
        form.dataset.write = plan.write ? "1" : "0";
      }
      if (!current()) {
        form.dataset.used = plan.planning_calls;
        form.dataset.stale = "true";
        status.textContent =
          "Inputs changed while drafting. Calls already spent still count. Redraft or open New run.";
        return;
      }
      form.dataset.used = plan.planning_calls;
      delete form.dataset.stale;
      traceLink(form, plan.submission_id);
      for (const name of ["title", "instructions", "check"]) {
        if (
          edited.has(name) ||
          (name === "check" && fields.mode.value === "exact")
        )
          continue;
        fields[name].value = plan[name];
      }
      if (!edited.has("subtasks") && fields.mode.value !== "page") {
        $("#parts").replaceChildren();
        for (const part of plan.subtasks) addPart(part);
        $(".subtasks").open = !!plan.subtasks.length;
      }
      updateLimit();
      for (const field of [fields.instructions, fields.check]) {
        field.style.height = "auto";
        field.style.height = Math.min(245, field.scrollHeight + 4) + "px";
      }
      status.textContent =
        (plan.openjev ? "OpenJev · " + plan.openjev + ". " : "") +
        "Review the draft before starting. Your edits are preserved. Planning calls used · " +
        plan.planning_calls;
      button.textContent =
        worker.provider === "ssh"
          ? "Redraft · SSH"
          : worker.provider
            ? "Redraft · paid call"
            : "Redraft";
      if (document.activeElement === button)
        status.scrollIntoView({ block: "nearest" });
    } catch (error) {
      if (error.terminalDraft) {
        // Edits made while this call was in flight cannot revive its budget.
        if (!form.isConnected || !modal.open) return;
        form.dataset.terminal = "true";
        form.dataset.draft = error.submission;
        form.dataset.used = error.planningCalls;
        status.textContent =
          error.message +
          " · " +
          error.planningCalls +
          " planning call" +
          (error.planningCalls === 1 ? "" : "s") +
          " spent. Open New run to start a separate request.";
        traceLink(form, error.submission);
        updateLimit();
        return;
      }
      if (!current() && error.planningCalls !== undefined) {
        if (!form.isConnected || !modal.open)
          await api("abandon", { key: error.submission });
        else {
          form.dataset.used = error.planningCalls;
          form.dataset.draft = error.submission;
          form.dataset.stale = "true";
        }
      }
      if (current()) {
        status.textContent = error.message;
        if (error.planningCalls !== undefined) {
          form.dataset.draft = error.submission;
          form.dataset.used = error.planningCalls;
          delete form.dataset.stale;
          updateLimit();
        }
        traceLink(form, error.submission);
      }
    } finally {
      pendingDraft = false;
      button.disabled = submit.disabled = !!form.dataset.terminal;
    }
  }
  return (worker) => {
    if (worker.provider === "ssh") {
      button.textContent = "Draft run · SSH";
      $("#draft-cost").textContent =
        "Send the goal and selected sources to " +
        worker.endpoint +
        ". Draft calls count toward the limit.";
      return;
    }
    button.textContent = worker.provider
      ? "Draft run · paid call"
      : "Draft run";
    $("#draft-cost").textContent = worker.provider
      ? "Send the goal and selected sources to " +
        worker.endpoint +
        ". Drafts and additional pages are billable."
      : "Draft calls and elapsed time count toward the run limits. OpenJev advice uses installed weights only.";
  };
}
function addPart(part = {}) {
  $("#parts").insertAdjacentHTML(
    "beforeend",
    `<section class="inset part"><button class="text" type="button" data-action="remove-part">Remove</button><label>Subtask<textarea rows="2" placeholder="What should this task produce?" required></textarea></label><label>Subtask check<textarea rows="2" placeholder="How should it be checked?" required></textarea></label></section>`,
  );
  const [goal, check] = $("#parts .part:last-child").querySelectorAll(
    "textarea",
  );
  goal.value = part.goal || "";
  check.value = part.check || "";
  return goal;
}
function updateLimit() {
  const count = $("#parts").children.length;
  const mode = $("[name=mode]").value;
  const used = Number($("#parts").closest("form").dataset.used || 0);
  const min =
    used +
    (mode === "page"
      ? 12
      : Number($("#parts").closest("form").dataset.readers || 0) +
        (mode === "exact"
          ? 0
          : Number($("#parts").closest("form").dataset.browser || 0) +
            Number($("#parts").closest("form").dataset.write || 0)) +
        2 * count +
        (mode === "exact" ? 1 : 2));
  const limit = $("[name=max_calls]");
  limit.min = min;
  $("#minimum").textContent =
    used || count || mode === "page" ? " · min " + min : "";
  $("[data-action=part]").disabled = count >= 12;
}
function addWorker() {
  dialog(
    "Add worker",
    `<p>Use a local, unmetered model. Each test sends one short prompt.</p>
 <label>Server<select id="service"><option value="1234">LM Studio</option><option value="11434">Ollama</option></select></label>
 <label>Local endpoint<input name="endpoint" required type="url" value="http://127.0.0.1:1234/v1"></label>
 <button type="button" data-action="discover">Show installed models</button>
 ${searchPanel}
 <label>Installed model<select name="model" required><option value="">Show installed models first</option></select></label>${tierField(1)}`,
    "Add worker",
    async (data) => {
      const result = await api("workers", data);
      if (!suspendedRun) location.hash = "workers";
      return result;
    },
  );
  const endpoint = $("[name=endpoint]");
  const reset = modelSearch(modal, api);
  endpoint.oninput = () => {
    reset();
    $("[name=model]").innerHTML =
      '<option value="">Show installed models first</option>';
  };
  $("#service").onchange = (e) => {
    endpoint.value = "http://127.0.0.1:" + e.target.value + "/v1";
    endpoint.oninput();
  };
}
async function cloudWorker(external = false) {
  const parent = modal.open ? modal.querySelector("form") : null;
  const { providers: cloud } = await api("providers", {});
  if (parent && (!modal.open || !parent.isConnected)) return;
  const providers = external
    ? [
        {
          id: "ssh",
          name: "SSH tunnel",
          available: ["ssh"],
          endpoint:
            "Enter username@host or an SSH alias. Connect to list models, or set up Ollama for your account on an automatic port. Other users on the host can reach its loopback service.",
        },
        {
          ...cloud.find((p) => p.id === "huggingface"),
          id: "hf-endpoint",
          name: "Hugging Face Inference Endpoint",
          endpoint:
            "Enter a dedicated Hugging Face endpoint serving an OpenAI-compatible API.",
        },
      ]
    : cloud;
  dialog(
    external ? "Add external server" : "Add cloud worker",
    `
    <label>Provider<select name="provider">${providers.map((p) => `<option value="${esc(p.id)}">${esc(p.name)}</option>`).join("")}</select></label>
    ${external ? '<label>Server address<input name="endpoint" required autocomplete="off"></label>' : ""}
    <label>API key source<select name="source" required></select></label>
    <section id="key-entry" class="inset" hidden>
      <label>API key<input id="secret" type="password" autocomplete="new-password" spellcheck="false"></label>
      <p>Stored in macOS Keychain for Myrmia. Existing shared keys stay unchanged.</p>
      <button type="button" data-action="save-key">Save to Keychain</button>
    </section>
    <p id="key-help"></p>
    ${external ? sshPanel : ""}
    <button type="button" data-action="models">${external ? "Show served models" : "Discover models"}</button>
    <label hidden id="hosted-search">Search provider models<input type="search" autocomplete="off" id="filter-models"></label>
    <label hidden>${external ? "Served models" : "Discovered models"}<select id="models"></select></label>
    ${external ? searchPanel : ""}
    <label>Chat model ID<input name="model" required placeholder="Choose above or enter a model ID" autocomplete="off"></label>
    ${tierField(3)}
    <span>Discovery contacts the provider. Adding a worker sends no prompts.</span>`,
    "Add worker",
    async (data) => {
      if (data.provider === "ssh") {
        const host = $("[name=endpoint]");
        data.endpoint =
          host.dataset.selected || host.dataset.setup || data.endpoint;
        const existing = state.workers.find(
          (w) =>
            w.endpoint === data.endpoint && w.model === data.model && w.enabled,
        );
        if (existing) {
          if (!suspendedRun) location.hash = "workers";
          toast("This model is already available in Workers.");
          return { id: existing.id };
        }
      }
      const result = await api("workers", data);
      if (!suspendedRun) location.hash = "workers";
      return result;
    },
  );
  const provider = $("[name=provider]"),
    source = $("[name=source]");
  const resetSearch = external ? modelSearch(modal, api) : null;
  const resetSSH = external ? sshConnection(modal, api, resetSearch) : null;
  const filter = $("#filter-models");
  const discover = $("[data-action=models]"),
    models = $("#models"),
    help = $("#key-help");
  let delay,
    revision = 0;
  async function listModels() {
    clearTimeout(delay);
    if (!filter.isConnected || !modal.open || !source.value) return;
    const id = ++revision;
    const query = filter.value.toLowerCase().trim();
    const valid = () => id === revision && filter.isConnected && modal.open;
    $(".error").textContent = "";
    help.textContent = "Searching…";
    models.closest("label").hidden = true;
    try {
      const data = await api("discover", {
        provider: provider.value,
        source: source.value,
        endpoint: $("[name=endpoint]")?.value,
      });
      if (!valid()) return;
      const options = data.models.filter((m) =>
        m.toLowerCase().includes(query),
      );
      models.replaceChildren(
        new Option("Choose a discovered model", ""),
        ...options.map((m) => new Option(m, m)),
      );
      models.closest("label").hidden = !options.length;
      help.textContent = options.length
        ? options.length +
          (options.length === 1 ? " model found." : " models found.") +
          " Choose a chat model."
        : "No models found. Enter a chat model ID manually.";
    } catch (e) {
      if (valid()) help.textContent = e.message;
    }
  }
  discover.onclick = (e) => {
    e.stopPropagation();
    listModels();
  };
  filter.oninput = () => {
    revision++;
    clearTimeout(delay);
    models.closest("label").hidden = true;
    help.textContent = "Searching provider…";
    delay = setTimeout(listModels, 500);
  };
  filter.onkeydown = (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      listModels();
    }
  };
  const current = () => providers.find((p) => p.id === provider.value);
  $("#models").onchange = (event) => {
    $("[name=model]").value = event.target.value;
  };
  $("[name=model]").oninput = () => {
    $("#models").value = "";
  };
  source.onchange = () => {
    resetSearch?.();
    revision++;
    clearTimeout(delay);
    filter.value = "";
    $("#hosted-search").hidden = provider.value === "ssh" || !source.value;
    const p = current(),
      adding = !source.value;
    $("#secret").value = $("[name=model]").value = $(".error").textContent = "";
    $("#models").replaceChildren();
    $("#models").closest("label").hidden = true;
    $("#key-entry").hidden = !adding || !p.mac;
    $("[data-action=models]").disabled = $("dialog [type=submit]").disabled =
      adding;
    $("#key-help").textContent =
      adding && !p.mac
        ? `Set ${p.env} before starting Myrmia, then reopen this dialog.`
        : p.endpoint;
    resetSSH?.();
  };
  provider.onchange = () => {
    const p = current();
    if (external) {
      const endpoint = $("[name=endpoint]");
      endpoint.value = "";
      endpoint.placeholder =
        p.id === "ssh"
          ? "username@host"
          : "https://…endpoints.huggingface.cloud";
      endpoint.oninput = () => source.onchange();
      source.closest("label").hidden = p.id === "ssh";
    }
    const labels = {
      ssh: "SSH agent",
      existing: "Keychain · " + p.service,
      env: "Environment · " + p.env,
      keychain:
        "Keychain · myrmia." + (p.id === "hf-endpoint" ? "huggingface" : p.id),
    };
    source.replaceChildren(
      ...p.available.map((key) => new Option(labels[key], key)),
    );
    if (p.mac || !p.available.length)
      source.add(
        new Option(
          p.mac
            ? p.available.includes("keychain")
              ? "Replace Myrmia key…"
              : "Add a key…"
            : "No key found",
          "",
        ),
      );
    source.onchange();
  };
  provider.onchange();
  $("[data-action=save-key]").onclick = async (e) => {
    e.stopPropagation();
    const p = current(),
      replace = p.available.includes("keychain");
    if (
      replace &&
      !confirm(
        "Replace the Myrmia key for " + p.name + " for all workers using it?",
      )
    )
      return;
    const key = $("#secret").value;
    $("#secret").value = "";
    provider.disabled = source.disabled = e.target.disabled = true;
    try {
      await api("key", {
        provider: p.id === "hf-endpoint" ? "huggingface" : p.id,
        key,
        replace,
      });
      if (!replace) p.available.unshift("keychain");
      if (provider.isConnected) provider.onchange();
    } catch (err) {
      if (provider.isConnected) $(".error").textContent = err.message;
    } finally {
      provider.disabled = source.disabled = e.target.disabled = false;
    }
  };
}
modal.addEventListener("close", () => {
  if ($("#secret")) $("#secret").value = "";
  if ($("#ssh-password")) $("#ssh-password").value = "";
  if (suspendedRun) restoreRun();
});
async function act(action, button) {
  const target = { run_id: run?.id, task_id: task?.id };
  const id = button.dataset.id;
  const worker = state.workers.find((w) => w.id === id);
  switch (action) {
    case "find":
      return findDialog(button.dataset.run);
    case "download":
    case "reveal": {
      const result = await api(action, {
        run_id: button.dataset.run,
        path: button.dataset.file,
      });
      toast(
        (action === "download" ? "Saved to " : "Revealed ") +
          result.folder +
          "/" +
          result.name,
      );
      return;
    }
    case "part": {
      addPart().focus();
      updateLimit();
      return;
    }
    case "remove-part":
      button.closest(".part").remove();
      return updateLimit();
    case "browser-test": {
      const attempt = task.checks.at(-1).attempt;
      const remote = run.cloud_budget === null;
      return dialog(
        "Test this candidate?",
        `<p>Run the original worker in a fresh Chromium session. Browser planning, evaluation and any follow-up calls count toward the existing limit. The agent can publish a passing version or report failures. This test never rewrites the candidate.</p>${remote ? "<p>Authorize provider charges and sharing browser observations with this worker.</p>" : ""}`,
        remote ? "Authorize test" : "Run test",
        () => api("browser-test", { ...target, attempt, allow_cloud: remote }),
      );
    }
    case "result": {
      const attempt = task.checks.at(-1).attempt;
      const names = task.exports || [];
      dialog(
        "Record browser test",
        `<p>${esc(task.check_spec)}</p>
        ${
          names.length
            ? `<p>Test exports and fallback paths in the target browser. Select each original download before renaming it. Myrmia records only its name and size. If a name differs, try a known download in the same browser.</p>
        ${names
          .map(
            (name) => `<section class="inset export">
        <label>Expected · ${esc(name)}<input type="file"></label>
        <p role="status"></p>
        <label class="consent"><input type="checkbox">I reopened the file and verified its contents.</label>
        <details><summary>No exposed control?</summary><label>Explain why this export is unreachable<input type="text" maxlength="400"></label></details>
        </section>`,
          )
          .join("")}`
            : ""
        }
        <label>Result<select name="verdict" required><option value="">Choose a result</option><option value="note">Save observation and keep testing</option><option value="pass">Pass and publish</option><option value="fail">Fail and keep candidate</option></select></label>
        <label>What did you try and observe?<textarea name="note" rows="4" required maxlength="4000"></textarea></label>`,
        "Save result",
        (data, form) =>
          api("result", {
            ...target,
            attempt,
            passed: data.verdict === "note" ? null : data.verdict === "pass",
            note: data.note,
            exports: Array.from(form.querySelectorAll(".export"), (row, i) => {
              const file = row.querySelector("[type=file]").files[0];
              const expected = names[i];
              if (file)
                return {
                  expected,
                  name: file.name,
                  size: file.size,
                  reopened: row.querySelector("[type=checkbox]").checked,
                };
              const unavailable = row.querySelector("[type=text]").value.trim();
              return unavailable ? { expected, unavailable } : null;
            }).filter(Boolean),
          }),
      );
      modal.querySelectorAll(".export").forEach((row, i) => {
        row.querySelector("[type=file]").onchange = (e) => {
          const file = e.target.files[0];
          row.querySelector("[type=checkbox]").checked = false;
          row.querySelector("details").hidden = !!file;
          const message = row.querySelector("[role=status]");
          message.textContent = !file
            ? ""
            : file.name !== names[i]
              ? "Filename mismatch. Save an observation to keep testing."
              : !file.size
                ? "The file is empty."
                : "Name matches · " + file.size + " bytes";
        };
      });
      return;
    }
    case "continue": {
      const prior = run;
      const remote = prior.cloud_budget === null;
      const completed = prior.status === "completed";
      let preview;
      dialog(
        task ? "Continue task" : "Continue run",
        `<p>Keep the same files, history and completed dependencies. Resume unfinished work and recheck the result.</p>
         <label>What should change?${completed ? "" : " · optional"}<textarea name="note" maxlength="4000" rows="3" ${completed ? "required" : ""}></textarea></label>
         ${limitFields(true)}
         <p id="renewal" role="status"></p>
         ${remote ? '<label class="consent inset"><input type="checkbox" required name="allow_cloud"><span>Send work to the original remote worker and authorize any charges without a dollar cap.</span></label>' : ""}`,
        "Continue",
        (data) => api("continue", { ...target, ...readLimits(data), confirmation: preview() }),
      );
      const form = modal.querySelector("form");
      setupLimits(form, prior);
      preview = showRenewal(form, target);
      return;
    }
    case "retry": {
      if (
        !state.workers.some(
          (w) =>
            w.enabled && (w.local || w.provider) && w.id === task.worker_id,
        )
      )
        throw Error("Enable the original worker or start a new run.");
      newRun();
      const fields = $("dialog form").elements;
      fields.worker.value = task.worker_id;
      fields.worker.onchange();
      fields.title.value = run.title || task.title;
      fields.goal.value = task.goal;
      fields.max_calls.value = run.max_calls ?? 8;
      setupLimits(fields.worker.form, run);
      const expected = task.expected && JSON.parse(task.expected);
      if (expected) {
        fields.mode.value = "exact";
        fields.mode.dispatchEvent(new Event("change"));
        fields.filename.value = expected.name;
      }
      fields.check.value = expected ? expected.content : task.check_spec;
      for (const field of [fields.title, fields.max_calls, fields.check])
        field.dispatchEvent(new Event("input", { bubbles: true }));
      return;
    }
    case "new":
      return newRun();
    case "submissions": {
      const rows = await api("submissions", {});
      const caption = (row, index) =>
        `${index + 1} · ${row.id.slice(-6)} · ${row.status}`;
      dialog(
        "Local submissions",
        "<p>Private requests, source excerpts and model replies. Choose a submission to inspect its calls.</p>" +
          (rows.length
            ? '<label>Submission<select name="submission">' +
              rows
                .map(
                  (row, index) =>
                    `<option value="${esc(row.id)}">${esc(caption(row, index))}</option>`,
                )
                .join("") +
              '</select></label><p id="submission-info" aria-live="polite"></p>' +
              '<details id="draft-trace"><summary>Request and model calls</summary><section></section></details>'
            : "<p>No recorded submissions yet.</p>"),
      );
      if (!rows.length) return;
      const form = modal.querySelector("form");
      const select = form.elements.submission;
      const info = form.querySelector("#submission-info");
      const show = (row) => {
        info.textContent = [
          new Date(row.created * 1000).toLocaleString() + " · " + row.status,
          "Submission " + row.id,
          row.run_id ? "Run " + row.run_id : "No linked run",
        ].join("\n");
      };
      select.onchange = () => {
        const index = select.selectedIndex;
        const row = rows[index];
        show(row);
        traceLink(form, row.id, (trace) => {
          row.status = trace.status;
          row.run_id = trace.run_id;
          select.options[index].textContent = caption(row, index);
          show(row);
        });
      };
      select.onchange();
      form.querySelector("#draft-trace").open = true;
      return;
    }
    case "history":
      return dialog(
        "Runs",
        '<button type="button" data-action="submissions">Inspect submissions and drafts</button>' +
          state.runs
            .slice()
            .reverse()
            .map(
              (r) =>
                `<a class="history" href="${runLink(r)}"><small>${esc(r.id)} · ${esc(cap(r.status))}</small>${esc(r.title || r.goal)}</a>`,
            )
            .join("") +
          openingButton(),
      );
    case "close":
      return modal.close();
    case "replay": {
      const steps = replaySteps(state);
      if (!steps.length) throw Error("No recorded transitions for this run.");
      playback = { runId: run.id, index: 0, paused: false, steps };
      advanceReplay();
      return render();
    }
    case "pause":
      playback.paused = !playback.paused;
      advanceReplay();
      return render();
    case "stop-replay":
      playback = null;
      clearTimeout(stepTimer);
      return render();
    case "group":
      grouped = !grouped;
      return render();
    case "more":
      limits.set(button.dataset.list, Number(button.dataset.limit));
      return render();
    case "freight": {
      const result = await api("freight", {
        category: button.dataset.category,
      });
      modal.close();
      location.hash = runLink({ id: result.run_id });
      return;
    }
    case "reading": {
      const result = await api("reading", {});
      modal.close();
      if (location.hash && location.hash !== "#board") {
        location.hash = runLink({ id: result.run_id });
      } else {
        await refresh();
        $(".document-progress")?.scrollIntoView({ block: "nearest" });
      }
      return;
    }
    case "feedback":
    case "feedback-model": {
      const worker =
        action === "feedback-model"
          ? modal.querySelector("[name=worker]").value
          : undefined;
      const result = await api("feedback", { worker });
      modal.close();
      location.hash = runLink({ id: result.run_id });
      return;
    }
    case "demo":
    case "limited": {
      const result = await api("demo", { limited: action === "limited" });
      modal.close();
      location.hash = runLink({ id: result.run_id });
      return;
    }
    case "halt":
      return dialog(
        task && !task.root ? "Halt this branch?" : "Halt this run?",
        `<p>Stop new work and ignore late results. Calls already sent can still incur a charge. Saved versions will remain available.</p>`,
        "Halt",
        () => api("halt", target),
      );
    case "guide":
      return dialog(
        "Guide task",
        `<p>The next attempt will receive this note and rerun the check within the original limits.</p><label>Guidance<textarea rows="4" name="note" required maxlength="4000" placeholder="Keep timestamps in milliseconds."></textarea></label>`,
        "Send guidance",
        async (data) => {
          await api("guide", { ...target, ...data });
          toast("Guidance recorded");
        },
      );
    case "server":
    case "cloud":
      try {
        return await cloudWorker(action === "server");
      } catch (error) {
        suspendedRun = null;
        throw error;
      }
    case "add":
      return addWorker();
    case "discover": {
      const field = $("[name=endpoint]"),
        endpoint = field.value;
      const service = $("#service").value;
      $(".error").textContent = "";
      const data = await api("discover", { endpoint, service });
      if (!field.isConnected || field.value !== endpoint) return;
      const models = $("[name=model]");
      models.replaceChildren(
        ...data.models.map((model) => new Option(model, model)),
      );
      if (!data.models.length)
        models.add(new Option("Download a model first", ""));
      return;
    }
    case "test":
      return dialog(
        "Test worker",
        `<p>Send a short chat prompt to ${esc(worker.name)} on ${esc(worker.endpoint)}. ${worker.provider === "ssh" ? "This uses the remote server over SSH." : worker.provider ? "The provider may charge for this call." : "Estimated cloud spend $0.00."}</p>`,
        worker.provider ? "Authorize test" : "Run test",
        async () => {
          const result = await api("test", {
            id,
            allow_cloud: !!worker.provider,
          });
          toast(result.ok ? "Worker responded" : "Test failed");
        },
      );
    case "tier":
      return dialog("Edit tier", tierField(worker.tier), "Save", (data) =>
        api("tier", { id, ...data }),
      );
    case "enable":
      await api("enable", { id, enabled: !worker.enabled });
      return refresh();
  }
}
function openingButton() {
  return '<button type="button" data-action="new" class="primary">＋ New run</button>';
}
// Native details handles keyboard and pointer input. Only hydrate expanded files.
document.addEventListener(
  "toggle",
  ({ target }) => {
    if (
      target.matches?.("main .doc-row") &&
      target.open !== !!target.querySelector(".doc-task")
    )
      render();
  },
  true,
);
document.addEventListener("click", async (e) => {
  const source = e.target.closest(".tree-source");
  if (
    source &&
    source.getAttribute("href") === location.hash &&
    !(e.ctrlKey || e.metaKey || e.shiftKey || e.altKey)
  ) {
    e.preventDefault();
    openPassage();
    return;
  }
  if (e.target.closest("dialog a:not([download])")) modal.close();
  const button = e.target.closest("button[data-action]");
  if (!button) return;
  button.disabled = true;
  try {
    await act(button.dataset.action, button);
  } catch (error) {
    if (modal.open) $(".error").textContent = error.message;
    else toast(error.message);
  } finally {
    button.disabled =
      button.dataset.action === "part" && $("#parts")?.children.length >= 12;
  }
});
window.addEventListener("hashchange", () => {
  clearTimeout(stepTimer);
  playback = null;
  $("#notice").hidden = true;
  modal.close();
  if (!location.hash.split("/")[3]) window.scrollTo(0, 0);
  refresh();
});
setInterval(countdown, 1000);
const stream = new EventSource("/api/stream");
stream.onmessage = () => {
  $("#connection").textContent = "Local controller";
  $("#connection").classList.add("live");
  refresh();
};
stream.onerror = () => {
  $("#connection").textContent = "Reconnecting…";
  $("#connection").classList.remove("live");
};
refresh();

function findDialog(rid) {
  dialog(
    "Find exact text",
    `<p>Search every byte, including overlapping matches. Case sensitive. No model calls.</p>
    <label>Literal text<input name="literal" required placeholder="Chilled food is class"></label>
    ${rid ? "<p>Leave files empty to search this run’s originals.</p>" : ""}
    <label>Local files<input name="sources" type="file" multiple ${rid ? "" : "required"}></label>
    <p>Selected files stream to the local controller without being saved.</p>
    <button class="primary" type="submit">Search</button>
    <section id="exact-results" aria-live="polite"></section>`,
    "",
    null,
  );
  const form = modal.querySelector("form");
  const results = form.querySelector("#exact-results");
  const button = form.querySelector("[type=submit]");
  form.onsubmit = async (e) => {
    e.preventDefault();
    if (button.disabled) return;
    button.disabled = true;
    results.textContent = "Scanning…";
    const query = form.elements.literal.value;
    const files = Array.from(form.elements.sources.files);
    try {
      const scan = async (file, skip) => {
        if (!file) return api("find", { run_id: rid, query, skip });
        const header = JSON.stringify({ name: file.name, query, skip }) + "\n";
        const response = await fetch("/api/find-file", {
          method: "POST",
          body: new Blob([header, file], { type: "application/octet-stream" }),
        });
        const data = await response.json();
        if (!response.ok) throw Error(data.error || "File scan failed");
        return data;
      };
      const section = async (file, target, skip = 0) => {
        const { rows, total } = await scan(file, skip);
        const end = skip + rows.length;
        target.innerHTML = `<h3>${esc(file?.name || "Run sources")} · ${total.toLocaleString()} ${total === 1 ? "match" : "matches"}</h3>
          ${rows
            .map(
              (
                hit,
              ) => `<div><b>${esc(hit.file)} · bytes [${hit.start}, ${hit.end})</b>
          ${(hit.nodes || []).map((id) => `<a href="${runLink({ id: rid })}//${encodeURIComponent(id)}">Open ${esc(id.split(":").at(-1))} ↗</a>`).join(" ")}
          <p class="reading-text">${hit.text
            .split(query)
            .map(esc)
            .join("<mark>" + esc(query) + "</mark>")}</p></div>`,
            )
            .join("")}
          ${skip ? '<button type="button" value="-20">Previous</button>' : ""}
          ${end < total ? '<button type="button" value="20">Next 20</button>' : ""}`;
        for (const b of target.querySelectorAll("button"))
          b.onclick = async () => {
            b.disabled = true;
            try {
              await section(file, target, skip + Number(b.value));
              target.scrollIntoView({ block: "nearest" });
            } catch (error) {
              target.textContent = error.message;
            }
          };
      };
      results.innerHTML = "";
      for (const file of files.length ? files : [null]) {
        const target = document.createElement("section");
        target.textContent = "Scanning…";
        results.append(target);
        await section(file, target);
      }
    } catch (error) {
      results.textContent = error.message;
    } finally {
      button.disabled = false;
    }
  };
}
