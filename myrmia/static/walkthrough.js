// Use only the loaded private snapshot. All recorded content is plain text.
import { historyFor, promptHints } from "./call_history.js";

function add(parent, tag, text, cls) {
  const el = document.createElement(tag);
  if (text != null) el.textContent = text;
  if (cls) el.className = cls;
  parent.append(el);
  return el;
}
function button(parent, text, action, cls) {
  const el = add(parent, "button", text, cls);
  el.type = "button";
  el.onclick = action;
  return el;
}
function more(parent, label) {
  const el = add(parent, "details");
  add(el, "summary", label);
  return el;
}
function literal(parent, value, cls) {
  return add(
    parent,
    "pre",
    typeof value === "string" ? value : JSON.stringify(value, null, 2),
    cls,
  );
}
function raw(parent, label, value) {
  const el = more(parent, label);
  el.ontoggle = () => {
    if (el.open && el.childElementCount === 1) literal(el, value);
  };
  return el;
}
function box(parent, label) {
  const el = add(parent, "div", null, "walk-box");
  add(el, "strong", label);
  return el;
}
const names = {
  draft: "Plan the work",
  solve: "Work on task",
  integrate: "Combine results",
  repair: "Revise draft",
  verify: "Check draft",
  classifier: "Classify request",
};
function roleTitle(s) {
  const kind = s.event.data.role?.kind;
  return Object.hasOwn(names, kind) ? names[kind] : kind || "Send record";
}
function events(parent, label, items, run = false) {
  if (!items?.length) return;
  const list = more(parent, label + " · " + items.length);
  list.ontoggle = () => {
    if (!list.open || list.childElementCount !== 1) return;
    for (const e of items)
      raw(list, (run ? "Run " : "Submission ") + e.id + " · " + (run ? e.type : e.kind), e);
  };
}
function inventory(parent, trace) {
  const files = trace.files || [];
  if (!files.length) {
    add(parent, "p", "No input files in this inventory.");
    return;
  }
  const group = more(parent, "Submission inventory · " + files.length + " files");
  add(
    group,
    "p",
    "Intake metadata only. A listed file may be outside the selection for this call.",
  );
  for (const file of files) {
    const row = more(group, "#" + file.id + " · " + file.path + " · " + file.size + " bytes");
    raw(
      row,
      "Original file metadata",
      Object.fromEntries(Object.entries(file).filter(([k]) => k !== "view")),
    );
    if (file.view) raw(row, "Derived view · separate byte offsets", file.view);
  }
}
function timeStop(parent, event) {
  const d = event.data;
  const role = d.role || {};
  const row = add(parent, "div", null, "walk-row walk-time-stop");
  const secs = (v) => (Number.isFinite(v) ? Number(v.toPrecision(4)) + " s" : "unknown");
  const stage = d.stage === "queue" ? "queue estimate" : "service estimate";
  add(row, "b", "Controller stopped this turn before sending · " + stage);
  add(
    row,
    "p",
    [
      role.kind,
      role.model && "Intended model " + role.model,
      role.task && "Task " + role.task,
      role.attempt && "Attempt " + role.attempt,
    ]
      .filter(Boolean)
      .join(" · "),
  );
  let reason;
  switch (d.reason) {
    case "serial":
      reason = d.estimated_s ? "Estimated work " + secs(d.estimated_s) : "No measured estimates";
      if (d.lower_s) reason += " + lower bounds " + secs(d.lower_s);
      if (d.unmeasured) reason += " + unmeasured operations needing time · " + d.unmeasured;
      if (d.first_free_s) reason += " + estimated wait " + secs(d.first_free_s);
      break;
    case "planning":
      reason =
        "Planner estimate " +
        (d.current_s ? secs(d.current_s) : "unmeasured") +
        " + reserved work including wait " +
        secs(d.hold_s);
      break;
    case "occupied":
      reason = "Estimated wait for a slot " + secs(d.first_free_s);
      break;
    case "forecast_miss":
      reason =
        "Parallel work and saving exceed the time left · estimated work finishes in " +
        secs(d.finish_s);
      break;
    case "search_exhausted":
      reason =
        "No fit within the search limit · best estimated finish found in " + secs(d.finish_s);
      break;
    default:
      reason = "Time estimate unavailable";
  }
  add(row, "p", secs(d.remaining_s) + " left · " + reason + " · Saving allowance " + secs(d.save_s));
  if (d.calls_including_holds != null)
    add(row, "small", "Calls left including holds · " + d.calls_including_holds);
  raw(row, "Submission " + event.submission + " · event " + event.id, event);
}
function actions(parent, interval) {
  for (const e of interval) {
    const d = e.data;
    let caption;
    switch (e.kind) {
      case "time_stop":
        timeStop(parent, e);
        continue;
      case "question":
        caption = "Question · " + d.id;
        break;
      case "response":
        caption = (d.denied ? "Caller denied" : "Caller response") + " · " + d.id;
        break;
      case "applied":
        caption = "Decision applied · " + d.id;
        break;
      case "assignment":
        caption = "Recorded assignment";
        break;
      case "owner_suggestion":
        caption = "Planner suggestion";
        break;
      case "owner_context":
        caption =
          "Planner suggestion " + (d.included ? "included" : "not included") + " · " + d.role?.kind;
        break;
      case "discarded_suggestion":
        caption = "Suggestion discarded";
        break;
      case "discarded_plan":
        caption = "Plan discarded";
        break;
      case "note":
        caption = "Note recorded · order only, may be inherited";
        break;
      case "discarded_note":
        caption = "Note discarded · order only";
        break;
      case "workspace":
        caption = "Workspace result";
        break;
      case "error":
        caption = "Submission error";
        break;
      case "limits":
        caption = "Limits";
        break;
      case "context_stop":
        caption = "Context stop";
        break;
      case "assigned_reads":
      case "revised_reads":
      case "source_selection":
      case "source_supplied":
      case "review_gaps":
      case "discovery":
      case "selected":
        caption = e.kind.replaceAll("_", " ");
        break;
      case "requested_files":
        caption = "Requested paths";
        break;
      default:
        continue;
    }
    raw(parent, caption + " · event " + e.id, e);
  }
  events(parent, "All submission events in this interval", interval);
}
function inputs(parent, s, trace) {
  const d = s.event.data;
  const payload = d.payload || {};
  const section = box(parent, "Prompt, files and tools");
  if (payload.omitted) add(section, "p", "Request omitted · " + payload.omitted);
  if (payload.system != null)
    literal(more(section, "System content"), payload.system, "walk-system");
  if (payload.prompt != null) literal(more(section, "Exact prompt"), payload.prompt, "walk-prompt");
  const messages = Array.isArray(payload.messages) ? payload.messages : [];
  if (messages.length) {
    const p = more(section, "Exact messages in order · " + messages.length);
    for (const [i, m] of messages.entries()) {
      if (!m || typeof m !== "object" || Array.isArray(m)) {
        add(p, "b", i + 1 + " · Unrecognized message");
        literal(p, m);
        continue;
      }
      add(p, "b", i + 1 + " · " + (m.role || "Unknown role"));
      if (m.content != null) literal(p, m.content, "walk-message");
      const { role, content, ...fields } = m;
      if (Object.keys(fields).length) literal(p, fields, "walk-fields");
    }
  } else if (!payload.omitted && payload.system == null && payload.prompt == null)
    add(section, "p", "No prompt text recorded here.");
  raw(section, "Full recorded request and settings", payload);
  const { hints, samples, listings } = promptHints(messages, payload);
  if (listings.length) {
    const listing = more(section, "Listings and outlines in text · " + listings.length);
    add(
      listing,
      "small",
      "A mention or preview alone does not establish access to a complete file.",
    );
    for (const item of listings) raw(listing, item.message + " · " + item.label, item.data);
  }
  const names = [...new Set(samples.map((f) => f.path).filter(Boolean))];
  if (names.length)
    add(
      section,
      "p",
      "In sample text · " + names.slice(0, 4).join(", ") + (names.length > 4 ? " …" : ""),
    );
  if (samples.length) {
    const g = more(section, "File samples in message text · " + samples.length);
    add(
      g,
      "p",
      "Literal matches in text, including possible examples. End byte excluded. A derived view has its own offsets.",
    );
    for (const f of samples)
      raw(
        g,
        f.message +
          " · " +
          (f.path || "ID " + f.id) +
          (f.view ? " · " + f.view : " · view unspecified") +
          (f.cells ? " · cells" : "") +
          " · [" +
          f.start +
          ", " +
          f.end +
          ")",
        f.text,
      );
  }
  const access = more(section, "Inventory and source records");
  inventory(access, trace);
  for (const field of ["source_version", "basis_sources", "supplemental_ranges", "project_size"])
    if (d[field] != null) raw(access, "Send · " + field, d[field]);
  if (payload.tools?.length)
    raw(section, "Native tool definitions · " + payload.tools.length, payload.tools);
  else add(section, "p", "No native tool definitions recorded here.");
  if (hints.length) {
    const group = more(section, "Tool directions and mentions · " + hints.length);
    add(
      group,
      "p",
      "Text matches can include examples, quoted data and restrictions. They do not establish permissions.",
    );
    for (const h of hints) {
      add(group, "b", h.message);
      literal(group, h.line);
    }
  }
  add(
    section,
    "small",
    "Recorded application data only. Actual access, server formatting and private reasoning may be unavailable.",
  );
}
function response(parent, s) {
  const end = s.end;
  const reply = box(parent, "Model response");
  if (!end) {
    add(
      reply,
      "p",
      s.ambiguous
        ? "Ambiguous link. No reply attributed."
        : "No matching terminal record in this snapshot.",
    );
    return;
  }
  if (end.kind !== "receive") {
    const reason = {
      not_sent: "Not sent",
      transport_error: "Transport error",
      malformed: "Malformed response",
      omitted: "Response omitted",
    };
    add(reply, "p", reason[end.kind]);
    literal(reply, end.data);
    return;
  }
  const d = end.data;
  if (d.content == null) add(reply, "p", "No public text recorded.");
  else literal(reply, d.content, "walk-reply");
  if (d.tools != null) literal(more(reply, "Returned tool calls"), d.tools, "walk-tools");
  if (d.finish) add(reply, "p", "Finish · " + d.finish);
  if (d.usage) raw(reply, "Reported usage", d.usage);
}
function effects(parent, s, trace) {
  const group = box(parent, "What changed");
  const storage = add(group, "div", null, "walk-row");
  add(storage, "b", "Shared storage");
  let seen = false;
  for (const e of [...s.related, ...s.linked.filter((e) => e.kind === "workspace")]) {
    const r = e.data.result;
    const summary = r?.error
      ? "Operation failed"
      : r?.pending
        ? "Note pending"
        : r?.shared
          ? "Note shared"
          : r?.shared === false
            ? "Note not shared"
            : Array.isArray(r?.notes)
              ? "Notes returned · " + r.notes.length
              : "Workspace operation";
    raw(
      storage,
      summary + (e.data.call ? " · call ID" : " · same role and command, no call ID"),
      e,
    );
    seen = true;
  }
  for (const e of [...new Set([...s.linked, ...s.previous])]) {
    if (!["pool", "note", "discarded_note"].includes(e.kind)) continue;
    raw(
      storage,
      (e.data.decision || e.kind) +
        " · " +
        (e.data.call === s.event.data.call ? "call" : "previous call"),
      e,
    );
    seen = true;
  }
  if (!seen)
    add(storage, "p", "No shared operation linked here. Other notes may appear in the event log.");
  const nodes = add(group, "div", null, "walk-row");
  add(nodes, "b", "Other nodes");
  if (s.task) {
    add(
      nodes,
      "p",
      (s.task.parent_id ? "Parent · " + s.task.parent_id : "Root task") +
        " · " +
        s.children.length +
        " recorded children.",
    );
    raw(nodes, "This task at snapshot", s.task);
  } else add(nodes, "p", "No task linked to this send.");
  const tree = trace.tasks || [];
  if (tree.length)
    raw(
      nodes,
      "Submission task tree · snapshot, not proof of a handoff",
      tree.map(({ id, title, parent_id, status }) => ({ id, title, parent_id, status })),
    );
  const assets = add(group, "div", null, "walk-row");
  add(assets, "b", "Artifacts and records");
  for (const e of s.linked.filter((e) =>
    ["tool_result", "source_read", "question"].includes(e.kind),
  ))
    raw(assets, (e.data.write ? "Write receipt" : e.kind) + " · call ID", e);
  if (s.records.length || s.versions.length) {
    add(assets, "h3", "Outcomes across the whole attempt");
    add(
      assets,
      "small",
      "Related attempt outcomes can include later calls. A draft or PASS does not establish delivery.",
    );
  } else add(assets, "p", "No attempt outcome linked here.");
  for (const r of s.versions)
    raw(
      assets,
      (r.event === "artifact_version"
        ? "Candidate"
        : r.current
          ? "Published at snapshot"
          : "Other publication") +
        " · " +
        r.files.join(", "),
      r,
    );
  for (const event of s.records.filter((e) => e.type === "check")) {
    let value;
    try {
      value = JSON.parse(event.detail);
    } catch {
      value = null;
    }
    raw(assets, "Check · " + (value?.verdict || "See record"), value || event);
  }
  events(assets, "Related attempt records", s.records, true);
  events(assets, "Decision history · question, caller and application", s.decisions);
  const timing = s.linked.find((e) => e.kind === "service")?.data.elapsed_s;
  const balance = s.event.data.balance;
  const other = add(group, "div", null, "walk-row");
  add(other, "b", "Resources and call records");
  if (timing != null) add(other, "p", "Service · " + timing.toFixed(3) + " s");
  if (balance)
    raw(
      other,
      "Balance at send" +
        (balance.uncommitted != null ? " · " + balance.uncommitted + " uncommitted" : ""),
      balance,
    );
  if (s.turns.length) raw(other, "Transport turns", s.turns);
  if (s.segments.length)
    raw(
      other,
      "Segment · " +
        s.segments.map((r) => (r.kind === "unknown" ? "unknown boundary" : r.kind)).join(", "),
      s.segments,
    );
  else add(other, "small", "No unique segment linked.");
  events(other, "Submission records with this call ID", s.linked);
  events(other, "References as previous call", s.previous);
}

function callView(parent, s, trace) {
  const { role = {}, call, payload } = s.event.data;
  const who = box(parent, "Model and node");
  add(
    who,
    "p",
    "Requested · " +
      (payload?.model ?? role.model ?? "Unknown") +
      " · " +
      (role.kind ?? "No role") +
      " · " +
      (role.worker ?? "No worker recorded"),
  );
  const responseData = s.end?.data;
  add(
    who,
    "p",
    "Reported · " +
      (responseData?.model || "Unavailable") +
      " · Identity " +
      (responseData?.identity || "unconfirmed"),
  );
  if (s.task) add(who, "p", s.task.title + " · " + s.task.id);
  const ids = more(who, "Call details · send " + s.event.id);
  add(ids, "p", "Submission " + s.submission + (role.attempt ? " · Attempt " + role.attempt : ""));
  raw(ids, "Call " + (call || "ID unavailable"), s.event);
  const grid = add(parent, "div", null, "walk-grid");
  inputs(grid, s, trace);
  response(grid, s);
  effects(parent, s, trace);
  const log = box(parent, "From this send until the next start or snapshot");
  add(
    log,
    "small",
    "Event order only. Calls may overlap. Includes other nodes, caller actions and preparation.",
  );
  actions(log, s.interval);
}
function start(parent, trace, history) {
  const panel = box(parent, "Original request");
  const requests = trace.requests?.length
    ? trace.requests
    : [{ id: trace.id, request: trace.request }];
  for (const [i, r] of requests.entries()) {
    if (i) add(panel, "strong", "Later request · " + r.id);
    literal(panel, r.request?.goal ?? "Goal unavailable", "walk-goal");
    raw(panel, "Request record · " + r.id, r);
  }
  inventory(panel, trace);
  const setup = box(parent, history.steps.length ? "Before the first send" : "No send recorded");
  add(
    setup,
    "p",
    history.steps.length + " send records. A record alone does not confirm dispatch.",
  );
  actions(setup, history.setup);
}
function outcome(parent, trace) {
  const summary = box(parent, "Outcome at snapshot");
  add(
    summary,
    "p",
    "Submission " +
      trace.status +
      " · " +
      (trace.run ? "Run " + trace.run.status : "No linked run"),
  );
  if (trace.run?.error) literal(summary, trace.run.error, "walk-error");
  for (const e of trace.events.filter(
    (e) => e.kind === "error" && (e.submission ?? trace.id) === trace.id,
  ))
    literal(summary, e.data.message ?? e.data, "walk-error");
  for (const q of trace.pending || []) literal(summary, q.question ?? q, "walk-pending");
  if (trace.balance) raw(summary, "Submission balance", trace.balance);
  for (const e of trace.events)
    if (e.kind === "time_stop" && e.submission === trace.id) timeStop(summary, e);
  const pub = trace.result_manifest?.publication;
  add(
    summary,
    "p",
    pub?.current
      ? "Current publication recorded. Check the file against your request."
      : "No current publication recorded.",
  );
  for (const r of trace.results || [])
    raw(
      summary,
      (r.event === "artifact_version"
        ? "Candidate"
        : r.current
          ? "Published at snapshot"
          : "Earlier or intermediate publication") +
        " · " +
        r.files.join(", "),
      r,
    );
  if (trace.result_manifest) raw(summary, "Recorded output contract", trace.result_manifest);
  add(
    summary,
    "small",
    "This is the board record. Caller output and content quality are not established.",
  );
}

// The existing inspector owns decisions, artifact links and downloads. Keep
// it mounted so returning from the guide preserves an unfinished answer.
export function offerWalkthrough(container, trace) {
  const controller = add(container, "div", null, "walk-controls");
  const view = add(container, "div", null, "walk-view");
  view.hidden = true;
  const inspector = add(container, "div", null, "walk-inspector");
  let history,
    index = 0,
    select;
  const open = button(controller, "Walk through this submission", () => show(index), "primary");
  const close = button(controller, "Back to records and downloads", () => {
    view.hidden = close.hidden = true;
    inspector.hidden = open.hidden = false;
    open.textContent = "Return to walkthrough";
    open.focus();
    open.scrollIntoView({ block: "center" });
  });
  close.hidden = true;
  function downloads() {
    close.click();
    const target = inspector.querySelector(".walk-destination");
    let back = inspector.querySelector(".walk-return");
    if (!back) {
      back = button(
        inspector,
        "Return to outcome",
        () => show(history.steps.length + 1),
        "walk-return",
      );
      target.before(back);
    }
    back.focus();
    back.scrollIntoView({ block: "center" });
  }
  function show(n) {
    try {
      history ??= historyFor(trace);
      const last = history.steps.length + 1;
      const title = (i) =>
        i === 0
          ? "Original request"
          : i === last
            ? "Outcome"
            : i + " · " + roleTitle(history.steps[i - 1]);
      const page = document.createDocumentFragment();
      const top = add(page, "div", null, "walk-top");
      const heading = add(
        top,
        "strong",
        n > 0 && n < last ? "Step " + n + " of " + (last - 1) : title(n),
        "walk-title",
      );
      heading.tabIndex = -1;
      if (!select) {
        select = document.createElement("select");
        select.setAttribute("aria-label", "Jump to walkthrough step");
        for (let i = 0; i <= last; i++) select.add(new Option(title(i), i));
        select.oninput = (e) => e.stopPropagation();
        select.onchange = () => show(Number(select.value));
      }
      select.value = String(n);
      top.append(select);
      add(page, "small", "Snapshot · Reopen to refresh. This clears unsent answers.");
      if (!n) start(page, trace, history);
      else if (n === last) {
        outcome(page, trace);
        button(page, "Open records and downloads", downloads, "walk-downloads");
      } else callView(page, history.steps[n - 1], trace);
      const evidence = more(page, "Run and resource records");
      events(
        evidence,
        "Guidance and allowance changes",
        trace.run_events?.filter((e) =>
          ["limits_updated", "intervention", "guidance", "guidance_added"].includes(e.type),
        ),
        true,
      );
      events(evidence, "Run events in their own order", trace.run_events, true);
      for (const field of ["segments", "attempts", "transport_turns", "results", "balance", "run"])
        if (trace[field] != null) raw(evidence, field, trace[field]);
      const nav = add(page, "div", null, "walk-nav");
      if (n) button(nav, "← Back", () => show(n - 1), "walk-back");
      button(
        nav,
        n === last ? "Start again" : "Next · " + title(n + 1) + " →",
        () => show(n === last ? 0 : n + 1),
        "primary walk-next",
      );
      index = n;
      view.replaceChildren(page);
      open.hidden = inspector.hidden = true;
      view.hidden = close.hidden = false;
      heading.focus({ preventScroll: true });
      controller.scrollIntoView({ block: "start" });
    } catch {
      view.hidden = close.hidden = true;
      open.hidden = inspector.hidden = false;
      open.textContent = "Walkthrough unavailable · Use the records below";
      open.disabled = true;
    }
  }
  return inspector;
}
