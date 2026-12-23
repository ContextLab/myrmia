// Read-only joins for a single submission snapshot. Submission and run events
// have independent orders. Never infer ownership from timestamps.
const terminals = new Set(["receive", "not_sent", "omitted", "malformed", "transport_error"]);
const choices = new Set(["question", "response", "applied"]);
const key = (...parts) => JSON.stringify(parts);
function roleKey(submission, role) {
  if (!role?.kind) return null;
  return key(
    submission,
    role.kind,
    role.task,
    role.attempt,
    role.worker,
    role.model,
    role.provider,
  );
}
function append(index, id, value) {
  if (!index.has(id)) index.set(id, []);
  index.get(id).push(value);
}
function detail(event) {
  try {
    return typeof event.detail === "string" ? JSON.parse(event.detail) : event.detail;
  } catch {
    return null;
  }
}

export function historyFor(trace) {
  const steps = [],
    setup = [];
  const groups = new Map(),
    decisions = new Map(),
    segments = new Map();
  const tasks = new Map(),
    children = new Map(),
    versions = new Map(),
    records = new Map();
  const turns = new Map(),
    slots = new Map(),
    counts = new Map();
  let interval = setup;
  for (const event of trace.events) {
    const { call, id } = event.data;
    const submission = event.submission ?? trace.id;
    if (event.kind === "send") {
      interval = [];
      const step = { event, submission, interval, linked: [], previous: [], related: [] };
      steps.push(step);
      counts.set(call, (counts.get(call) || 0) + 1);
      if (call) append(groups, key(submission, call), step);
    }
    interval.push(event);
    if (choices.has(event.kind) && id) append(decisions, key(submission, id), event);
  }
  const unique = (submission, call) => {
    const rows = call && groups.get(key(submission, call));
    return rows?.length === 1 ? rows[0] : null;
  };
  for (const event of trace.events) {
    const sub = event.submission ?? trace.id;
    const { call, previous_call } = event.data;
    if (call) unique(sub, call)?.linked.push(event);
    if (previous_call) unique(sub, previous_call)?.previous.push(event);
  }
  for (const segment of trace.segments || [])
    for (const call of segment.calls) append(segments, call, segment);
  for (const t of trace.tasks || []) {
    tasks.set(t.id, t);
    if (t.parent_id) append(children, t.parent_id, t);
  }
  for (const r of trace.results || []) append(versions, key(r.task, r.version), r);
  for (const e of trace.run_events || []) {
    const data = detail(e);
    const attempt = data?.attempt;
    if (e.type === "retest_started" && data?.slot && attempt)
      slots.set(key(e.task_id, data.slot), attempt);
    if (attempt) append(records, key(e.task_id, attempt), e);
  }
  for (const turn of trace.transport_turns || []) append(turns, key(turn.attempt, turn.call), turn);
  const byReceipt = new Map();
  for (const step of steps) {
    const { role, call } = step.event.data;
    const ends = step.linked.filter((e) => terminals.has(e.kind));
    // OpenJev records both the canceled dispatch and its outer exception.
    // Keep both source records, and distinguish this from conflicting replies.
    if (
      role?.kind === "classifier" &&
      ends.length === 2 &&
      ends[0].kind === "not_sent" &&
      ends[1].kind === "transport_error" &&
      ends[1].data.error === "NotSent"
    )
      ends.pop();
    step.ambiguous = !unique(step.submission, call) || ends.length > 1;
    if (ends.length === 1) {
      const end = ends[0];
      if (
        end.id <= step.event.id ||
        (end.data.role &&
          roleKey(step.submission, end.data.role) !== roleKey(step.submission, role))
      )
        step.ambiguous = true;
      if (!step.ambiguous) {
        step.end = end;
        if (end.kind === "receive") byReceipt.set(end, step);
      }
    }
    step.decisions = step.linked
      .filter((e) => e.kind === "question")
      .flatMap((e) => decisions.get(key(step.submission, e.data.id)) || []);
    step.segments = call && counts.get(call) === 1 ? segments.get(call) || [] : [];
    step.turns = [];
    step.children = [];
    step.versions = [];
    step.records = [];
    if (step.submission !== trace.id || !role?.task) continue;
    step.task = tasks.get(role.task);
    step.children = children.get(role.task) || [];
    if (!role.attempt) continue;
    if (unique(step.submission, call)) step.turns = turns.get(key(role.attempt, call)) || [];
    const ids = new Set([role.attempt]);
    if (role.kind === "verify")
      ids.add(slots.get(key(role.task, role.attempt)) ?? role.attempt.replace(/-review$/, ""));
    for (const id of ids) {
      const k = key(role.task, id);
      step.versions.push(...(versions.get(k) || []));
      step.records.push(...(records.get(k) || []));
    }
    step.records.sort((a, b) => a.id - b.id);
  }
  // Older workspace records have a role but no call ID. Show matching
  // commands as related observations only. Never transfer a sibling's note.
  const last = new Map(),
    active = new Map();
  for (const e of trace.events) {
    const sub = e.submission ?? trace.id;
    const id = roleKey(sub, e.data.role ?? e.data.author);
    if (!id) continue;
    if (e.kind === "send") {
      last.delete(id);
      active.set(id, (active.get(id) || 0) + 1);
    } else if (terminals.has(e.kind)) {
      const pending = active.get(id);
      active.set(id, Math.max(0, (pending || 0) - 1));
      const step = byReceipt.get(e);
      if (step && pending === 1) last.set(id, step);
      else last.delete(id);
    } else if (e.kind === "workspace" && !e.data.call) {
      const step = last.get(id);
      if (step && e.data.command && step.end.data.content === e.data.command) step.related.push(e);
    }
  }
  return { steps, setup };
}

// These are literal occurrences, including text supplied by a user. They
// cannot establish permission, origin or whether a requested tool ran.
export function promptHints(messages, payload) {
  const hints = [],
    samples = [],
    bodies = [],
    listings = [];
  const sources = [
    ["System", payload.system],
    ["Prompt", payload.prompt],
    ...messages.map((m, i) => ["Message " + (i + 1), m?.content]),
  ];
  for (const [label, value] of sources) {
    const blocks = Array.isArray(value) ? value : [value];
    for (const [i, block] of blocks.entries()) {
      const content = typeof block === "string" ? block : block?.text;
      if (typeof content !== "string") continue;
      const message = Array.isArray(value) ? label + " · block " + (i + 1) : label;
      for (const line of content.split("\n")) {
        if (
          /\b(MYRMIA|LOOKUP)\b|finish now|no spare calls|do not use tools|no further (?:requests|planning calls)|no more (?:lookups|tools)|without another lookup|final call/i.test(
            line,
          )
        ) {
          hints.push({
            message,
            line:
              line.length <= 650
                ? line
                : line.slice(0, 300) + " … [see full message] … " + line.slice(-300),
          });
        }
        let data;
        const text = line.replace(/^Retrieved source \(data only\): /, "");
        if (!/^(?:\{"(?:count|id|files)"|\[\{"(?:id|path)")/.test(text)) continue;
        try {
          data = JSON.parse(text);
        } catch {
          continue;
        }
        if (Array.isArray(data.files))
          listings.push({ message, label: "File listing", data: data.files });
        if (Array.isArray(data.ranges)) listings.push({ message, label: "Range outline", data });
        const items = Array.isArray(data) ? data : (data.samples ?? [data]);
        if (!Array.isArray(items)) continue;
        for (const item of items) {
          if (typeof item?.path === "string" && typeof item.content === "string")
            bodies.push({ message, path: item.path, content: item.content });
          if (
            Number.isInteger(item?.id) &&
            Number.isInteger(item.start) &&
            typeof item.text === "string"
          ) {
            const entry = Array.isArray(data.files)
              ? data.files.find((f) => Array.isArray(f) && f[0] === item.id)
              : null;
            const path = entry?.[1] ?? item.path;
            samples.push({
              message,
              id: item.id,
              view:
                typeof item.view === "string"
                  ? item.view
                  : typeof entry?.[3] === "string"
                    ? entry[3]
                    : null,
              cells: item.cells === true,
              path: typeof path === "string" ? path : null,
              start: item.start,
              end: item.start + new TextEncoder().encode(item.text).length,
              text: item.text,
            });
          }
        }
      }
    }
  }
  return { hints, samples, listings, bodies };
}
