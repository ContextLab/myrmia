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
  add(
    row,
    "p",
    secs(d.remaining_s) + " left · " + reason + " · Saving allowance " + secs(d.save_s),
  );
  if (d.calls_including_holds != null)
    add(row, "small", "Calls left including holds · " + d.calls_including_holds);
  raw(row, "Submission " + event.submission + " · event " + event.id, event);
}
function actions(parent, interval, stopsShown = false) {
  for (const e of interval) {
    const d = e.data;
    let caption;
    switch (e.kind) {
      case "time_stop":
        if (!stopsShown) timeStop(parent, e);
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
  const { hints, samples, listings, bodies } = promptHints(messages, payload);
  if (messages.length) {
    const roles = messages.map((m) => m?.role || "?");
    add(section, "p", "Messages · " + roles.join(" → "), "walk-roles");
    const last = messages.at(-1);
    if (typeof last?.content === "string" && last.content) {
      add(section, "small", "Last message · " + roles.at(-1) + " · preview");
      literal(
        section,
        last.content.slice(0, 180) + (last.content.length > 180 ? "…" : ""),
        "walk-preview",
      );
    }
    const p = more(
      section,
      "Exact prompt · " +
        (messages.length === 1 ? "1 message" : messages.length + " messages in order"),
    );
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
  const files = trace.files || [];
  add(
    section,
    "p",
    files.length
      ? "Submission files · " +
          files
            .slice(0, 4)
            .map((f) => f.path)
            .join(", ") +
          (files.length > 4 ? " …" : "") +
          " · inventory only"
      : Array.isArray(trace.files)
        ? "No attachments."
        : "No attachment inventory recorded.",
  );
  for (const f of bodies) {
    const record = more(section, f.message + " · file text · " + f.path);
    add(record, "small", "Path and content quoted in the prompt. This can include examples.");
    literal(record, f.content, "walk-body");
  }
  const tools = Array.isArray(payload.tools) ? payload.tools : [];
  if (tools.length)
    raw(
      section,
      "Native tool definitions · " +
        tools.map((t) => t?.function?.name || t?.name || "unnamed").join(", "),
      tools,
    );
  else add(section, "p", "No native tool definitions recorded here.");
  if (hints.length) {
    const mentions = [
      ...new Set(hints.flatMap((h) => h.line.match(/\b(?:MYRMIA|LOOKUP)\b/g) || [])),
    ];
    const group = more(
      section,
      "Tool directions and mentions · " +
        hints.length +
        (mentions.length ? " · " + mentions.join(", ") : ""),
    );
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
  const evidence = more(section, "File inventory and source records");
  raw(section, "Full recorded request and settings", payload);
  if (listings.length) {
    const listing = more(evidence, "Listings and outlines in text · " + listings.length);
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
  inventory(evidence, trace);
  for (const field of ["source_version", "basis_sources", "supplemental_ranges", "project_size"])
    if (d[field] != null) raw(evidence, "Send · " + field, d[field]);
  add(
    evidence,
    "small",
    "Recorded application data only. Actual access, server formatting and private reasoning may be unavailable.",
  );
}
function requestedTool(reply, tool) {
  const fn = tool?.function;
  if (!fn?.name) {
    literal(reply, tool);
    return;
  }
  let args = fn.arguments;
  if (typeof args === "string") {
    try {
      args = JSON.parse(args);
    } catch {
      // Show the returned string as is.
    }
  }
  const path = typeof args?.path === "string" ? " · " + args.path : "";
  add(reply, "b", "Requested " + fn.name + path);
  if (fn.name === "write_file" && typeof args?.content === "string")
    literal(reply, args.content, "walk-write");
  else if (args != null) literal(reply, args);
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
  // BEGIN WITHHELD
  if (d.withheld === "inline_reasoning") {
    add(reply, "p", "Myrmia withheld the reply and tool requests after detecting a reasoning marker.");
    if (d.native_finish) add(reply, "small", "Service finish · " + d.native_finish);
    if (d.usage) raw(reply, "Reported usage", d.usage);
    return;
  }
  // END WITHHELD
  if (d.content != null) literal(reply, d.content, "walk-reply").hidden = d.content === "";
  if (d.content == null || d.content === "")
    add(
      reply,
      "p",
      d.tools?.length ? "Tool requests only. No text reply." : "No public text recorded.",
    );
  if (Array.isArray(d.tools)) for (const tool of d.tools) requestedTool(reply, tool);
  if (d.tools != null)
    literal(more(reply, "Returned tool calls · original"), d.tools, "walk-tools");
  if (d.finish) add(reply, "small", "Finish · " + d.finish);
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
    if (r?.error) literal(storage, r.error, "walk-failure");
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
  const tree = trace.tasks || [];
  const childCount = tree.filter((t) => t.parent_id).length;
  if (tree.length)
    add(
      nodes,
      "p",
      childCount
        ? "Child tasks at snapshot · " + childCount + ". The snapshot alone cannot show a handoff."
        : "No child tasks recorded at snapshot.",
    );
  if (s.task) {
    const label =
      (s.task.parent_id ? "Parent · " + s.task.parent_id : "Root task") +
      " · " +
      s.children.length +
      " recorded children at snapshot";
    raw(nodes, label, s.task);
  } else add(nodes, "p", "No task linked to this send.");
  if (tree.length)
    raw(
      nodes,
      "Submission task tree · snapshot, not proof of a handoff",
      tree.map(({ id, title, parent_id, status }) => ({ id, title, parent_id, status })),
    );
  const assets = add(group, "div", null, "walk-row");
  add(assets, "b", "Artifacts and records");
  const receipts = s.linked.filter((e) =>
    ["tool_result", "source_read", "question"].includes(e.kind),
  );
  if (!receipts.length)
    add(assets, "p", "No tool receipt, source read or question linked by call ID.");
  for (const e of receipts) {
    const w = e.data.write;
    const label = w
      ? "Write receipt · " + w.path + " · " + w.size + " bytes"
      : (e.data.tool || e.kind) + " · call ID";
    raw(assets, label, e);
    if (!w && e.data.content != null) literal(assets, e.data.content, "walk-tool-result");
  }
  if (receipts.some((e) => e.data.write))
    add(assets, "small", "A write is recorded. See Outcome for publication.");
  const candidates = s.versions
    .filter((v) => v.event === "artifact_version")
    .flatMap((v) => {
      const prefix = "versions/" + v.version + "/";
      return v.files.map((name) => name.startsWith(prefix) ? name.slice(prefix.length) : name);
    });
  const attempt =
    s.records.length || s.versions.length
      ? more(
          assets,
          "Outcomes across the whole attempt · may include later calls" +
            (candidates.length ? " · Drafts · " + [...new Set(candidates)].join(", ") : ""),
        )
      : null;
  if (attempt) add(attempt, "small", "A draft or PASS does not establish delivery.");
  for (const r of s.versions)
    raw(
      attempt,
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
    raw(attempt, "Check · " + (value?.verdict || "See record"), value || event);
  }
  events(attempt, "Related attempt records", s.records, true);
  events(assets, "Decision history · question, caller and application", s.decisions);
  const timing = s.linked.find((e) => e.kind === "service")?.data.elapsed_s;
  const balance = s.event.data.balance;
  const other = more(
    group,
    "Resources and call records" +
      (Number.isFinite(timing) ? " · Service " + timing.toFixed(3) + " s" : ""),
  );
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
  const responseData = s.end?.data;
  const requested = payload?.model ?? role.model ?? "Unknown";
  const reported = responseData?.model;
  add(
    who,
    "p",
    (reported && requested === reported
      ? "Requested and reported model · " + reported
      : "Requested · " + requested + " · Reported · " + (reported || "Unavailable")) +
      " · Identity " +
      (responseData?.identity || "unconfirmed"),
    "walk-model",
  );
  const task = s.task ? s.task.title + " · " + s.task.id : role.task;
  const ids = more(
    who,
    [role.kind || "No role", role.worker || "No worker recorded", task].filter(Boolean).join(" · "),
  );
  add(
    ids,
    "p",
    "Call details · send " +
      s.event.id +
      " · Submission " +
      s.submission +
      (role.attempt ? " · Attempt " + role.attempt : ""),
  );
  raw(ids, "Call " + (call || "ID unavailable"), s.event);
  const grid = add(parent, "div", null, "walk-grid");
  inputs(grid, s, trace);
  response(grid, s);
  effects(parent, s, trace);
  const log = box(parent, "Myrmia activity before the next send or snapshot");
  add(log, "small", "Event order only. Calls may overlap and include other nodes.");
  for (const e of s.interval) {
    const f = e.data.fields;
    if (e.kind === "assignment" && Array.isArray(f?.subtasks)) {
      add(
        log,
        "p",
        "Assignment · " +
          (f.subtasks.length
            ? f.subtasks.length + (f.subtasks.length === 1 ? " subtask" : " subtasks")
            : "Direct work without subtasks"),
        "walk-assignment",
      );
    }
    if (e.kind === "owner_context" && typeof e.data.included === "boolean")
      add(
        log,
        "p",
        "Planner suggestion " +
          (e.data.included ? "included" : "not included") +
          " · " +
          (e.data.role?.kind || "role unavailable"),
        "walk-context",
      );
    if (e.kind === "discarded_plan" || e.kind === "discarded_suggestion") {
      const label = e.kind === "discarded_plan" ? "Plan discarded" : "Planner suggestion discarded";
      add(log, "p", label + (e.data.reason ? " · " + e.data.reason : ""), "walk-discarded");
    }
    if (e.kind === "time_stop") timeStop(log, e);
  }
  actions(more(log, "Controller records"), s.interval, true);
}
function nextCall(parent, following, title) {
  if (!following) {
    add(parent, "p", "No further sends recorded in this snapshot. See the outcome so far.");
    return;
  }
  const { role, payload } = following.event.data;
  add(
    parent,
    "p",
    "Next recorded send · " +
      (title || roleTitle(following)) +
      " · " +
      (payload?.model ?? role?.model ?? "Model unavailable") +
      (role?.task ? " · " + role.task : ""),
    "walk-following",
  );
}
function start(parent, trace, history) {
  const panel = box(parent, "Original request");
  add(panel, "p", "User → Myrmia · No model call on this screen.");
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
  const intake = more(setup, "Intake records");
  for (const e of history.setup) {
    if (e.kind === "time_stop") timeStop(setup, e);
    if (e.kind === "requested_files" && Array.isArray(e.data.filenames))
      add(setup, "p", "Requested paths · " + e.data.filenames.join(", "));
    if (e.kind === "requirements" && e.data.output)
      add(setup, "p", "Output recognized by Myrmia · " + e.data.output);
  }
  actions(intake, history.setup, true);
}
function outcome(parent, trace) {
  const summary = box(parent, "Outcome at snapshot");
  add(summary, "small", "Myrmia records · No model call on this screen.");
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
  function formatDecision(page, step) {
    if (step.end?.kind !== "receive" || !step.end.data.call) return;
    for (const event of step.records.filter((e) => e.type === "check")) {
      let check;
      try {
        check = JSON.parse(event.detail);
      } catch {
        continue;
      }
      if (!check?.local_format || check.draft_call !== step.end.data.call) continue;
      const decision = box(page, "Local JSON check · draft rejected");
      page.querySelector(".walk-grid").after(decision);
      add(decision, "p", check.evidence, "walk-local-format");
      add(decision, "small", "Myrmia released the unused review call. No model reviewed this draft.");
      raw(decision, "Local check record", event);
    }
  }
  function summaryDecision(page, step, following) {
    const receipt = step.end;
    if (
      receipt?.kind !== "receive" ||
      receipt.data.summary_command !== true ||
      receipt.data.withheld ||
      !receipt.data.content ||
      typeof receipt.data.content !== "string"
    )
      return;
    const decision = box(page, "Summary rejected");
    page.querySelector(".walk-grid").after(decision);
    add(
      decision,
      "p",
      "Myrmia recorded the reply as a command. It did not run it or save it as a summary.",
      "walk-summary-decision",
    );
    raw(decision, "Model reply record", receipt);

    // A parallel send can precede this receipt. Only describe the adjacent request.
    const { call, role } = step.event.data;
    const next = following?.event.data;
    const messages = next?.payload?.messages;
    if (
      step.interval.includes(receipt) &&
      role?.task &&
      role.attempt &&
      role.kind &&
      next?.call &&
      !following.ambiguous &&
      following.submission === step.submission &&
      receipt.id < following.event.id &&
      following.end?.kind !== "not_sent" &&
      ["kind", "task", "attempt", "worker", "model", "provider"].every(
        (key) => role[key] === next.role?.[key],
      ) &&
      (next.pool_parent == null || next.pool_parent === call) &&
      Array.isArray(messages) &&
      messages.at(-2)?.role === "assistant" &&
      messages.at(-2).content === receipt.data.content &&
      messages.at(-1)?.role === "user" &&
      typeof messages.at(-1).content === "string" &&
      messages.at(-1).content.trim()
    )
      add(
        decision,
        "p",
        "The next recorded request includes this reply for the same node.",
        "walk-summary-next",
      );
  }
  // Keep the shared archive renderers above independent of the board controls.
  const parts = ["Inputs", "Response", "Changes"];
  let focused = true,
    part = 0;

  function intervalDetails(parent, events) {
    for (const e of events) {
      if (e.kind === "note" && typeof e.data.note === "string") {
        const note = more(parent, "Shared note · event " + e.id);
        note.open = true;
        add(note, "small", "Recorded in this interval. The note may come from another call.");
        literal(note, e.data.note, "walk-note");
        raw(note, "Note record", e);
      }
      if (e.kind !== "assignment") continue;
      const children = e.data.fields?.subtasks;
      if (!Array.isArray(children) || !children.length) continue;
      const row = add(parent, "div", null, "walk-assigned");
      add(row, "b", "Assigned tasks · event " + e.id);
      const list = add(row, "ul");
      for (const child of children) add(list, "li", child?.title || "Title unavailable");
      add(row, "small", "Recorded in this interval. Assignment alone cannot confirm execution.");
    }
  }

  function focusCall(call, step, n, section) {
    const grid = call.querySelector(".walk-grid");
    const identity = grid.previousElementSibling;
    const [input, reply] = grid.children;
    const buttons = add(identity, "div", null, "walk-parts");
    buttons.setAttribute("role", "group");
    buttons.setAttribute("aria-label", "Parts of this call");
    parts.forEach((label, i) => {
      const b = button(buttons, label, () => show(n, i));
      if (i === section) b.setAttribute("aria-current", "step");
    });
    if (section === 2) {
      // Decisions, receipts and the activity interval all follow the grid.
      grid.remove();
      intervalDetails(call.lastElementChild, step.interval);
      return;
    }
    if (section === 0) {
      // Put the access information before the full transcript, even for very long files.
      const preview = input.querySelector(".walk-preview");
      if (preview) {
        preview.previousElementSibling.remove();
        preview.remove();
      }
      const transcript = Array.from(input.children).filter(
        (el) =>
          el.matches("details") &&
          /^(System content|Exact prompt)( ·|$)/.test(el.firstElementChild.textContent),
      );
      if (transcript.length) {
        const jump = button(
          input,
          "Go to exact prompt",
          () => {
            for (const block of transcript) block.open = true;
            const target = transcript[0].firstElementChild;
            target.focus({ preventScroll: true });
            target.scrollIntoView({ block: "start" });
          },
          "walk-jump",
        );
        input.firstElementChild.after(jump);
        add(
          input,
          "small",
          "The inventory describes the submission. The recorded prompt shows what Myrmia prepared. A send can be canceled.",
        );
        for (const block of transcript) {
          block.open = true;
          input.append(block);
        }
      }
    }
    call.replaceChildren(identity, section === 0 ? input : reply);
  }

  const controller = add(container, "div", null, "walk-controls");
  const view = add(container, "div", null, "walk-view");
  view.hidden = true;
  const inspector = add(container, "div", null, "walk-inspector");
  let history,
    index = 0,
    select;
  const open = button(
    controller,
    "Walk through this submission",
    () => show(index, part),
    "primary",
  );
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
  function show(n, section = 0) {
    try {
      history ??= historyFor(trace);
      const last = history.steps.length + 1;
      const title = (i) =>
        i === 0
          ? "Original request"
          : i === last
            ? "Outcome"
            : i + " · " + roleTitle(history.steps[i - 1]);
      const inCall = n > 0 && n < last;
      if (!inCall) section = 0;
      const split = focused && inCall;
      const page = document.createDocumentFragment();
      const top = add(page, "div", null, "walk-top");
      const heading = add(
        top,
        "strong",
        inCall
          ? "Call " + n + " of " + (last - 1) + (split ? " · " + parts[section] : "")
          : title(n),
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
      button(
        top,
        focused ? "Overview" : "Step by step",
        () => {
          focused = !focused;
          show(n, section);
        },
        "walk-mode",
      );
      add(page, "small", "Snapshot · Reopen to refresh. This clears unsent answers.");
      if (!n) {
        start(page, trace, history);
        intervalDetails(page.lastElementChild, history.setup);
      } else if (n === last) {
        outcome(page, trace);
        button(page, "Open records and downloads", downloads, "walk-downloads");
      } else {
        const step = history.steps[n - 1];
        const call = document.createDocumentFragment();
        callView(call, step, trace);
        if (!split || section === 2) {
          formatDecision(call, step);
          summaryDecision(call, step, history.steps[n]);
        }
        if (step.end?.kind === "not_sent" || step.ambiguous || !step.end) {
          const identity = call.querySelector(".walk-grid").previousElementSibling;
          add(
            identity,
            "small",
            step.ambiguous
              ? "Ambiguous link. No reply attributed."
              : step.end
                ? "Not sent. The request was canceled."
                : "No matching terminal record in this snapshot.",
          );
        }
        if (split) focusCall(call, step, n, section);
        else intervalDetails(call.lastElementChild, step.interval);
        page.append(call);
        for (const event of step.linked) {
          if ((split && section !== 2) || event.kind !== "reply_command") continue;
          const restriction = box(page, "File delivery");
          add(
            restriction,
            "p",
            event.data.files_only
              ? "The reply contains a MYRMIA command. Only retained files can go to review."
              : "Myrmia rejected the mixed reply. The command and finished text must be separate.",
            "walk-rejected-text",
          );
          raw(restriction, "Reply restriction · call ID", event);
        }
      }
      const endOfCall = !split || section === 2;
      if (endOfCall) {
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
        for (const field of [
          "segments",
          "attempts",
          "transport_turns",
          "results",
          "balance",
          "run",
        ])
          if (trace[field] != null) raw(evidence, field, trace[field]);
        if (n < last) nextCall(box(page, "What happened next"), history.steps[n]);
      }
      const nav = add(page, "div", null, "walk-nav");
      if (n)
        button(
          nav,
          "← Back",
          () => {
            if (split && section) show(n, section - 1);
            else show(n - 1, focused && n > 1 ? 2 : 0);
          },
          "walk-back",
        );
      const next = n === last ? null : endOfCall ? title(n + 1) : parts[section + 1];
      button(
        nav,
        n === last ? "Start again" : "Next · " + next + " →",
        () => (endOfCall ? show(n === last ? 0 : n + 1) : show(n, section + 1)),
        "primary walk-next",
      );
      index = n;
      part = section;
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
