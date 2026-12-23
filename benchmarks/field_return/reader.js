const roles = {
  draft: "Planner",
  solve: "Writer",
  repair: "Reviser",
  verify: "Reviewer",
  integrate: "Integrator",
};
let expanded = true;
const group = (row, i) => row.trace.events.slice(...row.steps[i].span);
const named = (events, kind) =>
  events.filter((x) => x.kind === kind).map((x) => x.data);
const task = (row, i) => group(row, i)[0].data.role;
function callName(row, i) {
  const role = task(row, i);
  const part = group(row, i),
    w = named(part, "workspace")[0]?.result;
  const action = w?.path
    ? "Read " + w.path + " at byte " + w.start
    : w?.notes
      ? "Read notes"
      : w?.error
        ? "Command rejected"
        : named(part, "question").length
          ? "Ask the user"
          : { draft: "Plan work", solve: "Save draft", verify: "Check draft" }[
              role.kind
            ];
  return (
    (role.kind === "solve" && role.task.endsWith(":part-1")
      ? "Search worker"
      : roles[role.kind] || role.kind) +
    (role.task ? " · " + role.task.split(":").at(-1) : "") +
    " · " +
    action
  );
}
function request(row, c) {
  const t = row.trace;
  const card = box(panel, "User prompt", "intro");
  literal(card, c.prompt, "goal");
  raw(card, "Original interface and commands", row.entry.commands);
  field(card, "User interface", row.interface);
  field(
    card,
    "Input files",
    Object.keys(c.inputs).join(" · ") ||
      (named(t.events, "input_names")[0]?.names?.join(", ")
        ? named(t.events, "input_names")[0].names.join(", ") +
          " · requested but missing"
        : "None supplied"),
  );
  for (const [path, body] of Object.entries(c.inputs))
    literal(details(card, path + " · full input"), body, "file");
  const intake = box(panel, "What Myrmia did", "intro");
  field(
    intake,
    "Output names recognized",
    named(t.events, "requested_files")[0]?.filenames.join(", ") || "None",
  );
  field(intake, "Document estimate", estimate(t));
  const errors = named(t.events, "error");
  if (!row.steps.length) {
    field(intake, "Model", "None. Myrmia stopped before calling a model.");
    field(
      intake,
      "Stopped before inference",
      errors.map((e) => e.message).join(" ") || "No call was recorded.",
    );
    field(
      intake,
      "Shared storage and nodes",
      "No model writes or tasks recorded.",
    );
    field(
      intake,
      "Records",
      "Saved submission " + t.id + ". No published artifact.",
    );
  } else add(intake, "p", "The next step is the first recorded call.");
  raw(intake, "Original request settings and intake events", {
    request: t.request,
    events: t.events.slice(0, row.steps[0]?.span[0] ?? t.events.length),
  });
}
function estimate(t) {
  const p = named(t.events, "preview")[0]?.estimate;
  return p
    ? p.minimum +
        " calls minimum · " +
        p.sections +
        " readers · " +
        p.merges +
        " merges"
    : "No document preview recorded.";
}
function info(id, row, i, c) {
  const t = row.trace,
    part = group(row, i),
    s = row.steps[i],
    send = part[0].data,
    p = send.payload,
    role = send.role,
    reply = named(part, "receive")[0];
  field(panel, "Model", reply.model + " · requested and reported", "model");
  field(panel, "Node", role.task || "Planner before run creation", "model");
  field(
    panel,
    "Call",
    i + 1 + " of " + row.steps.length + " · " + send.call,
    "model",
  );
  const jump = add(panel, "div", null, "jump");
  const cols = add(panel, "div", null, "cols"),
    left = box(cols, "Prompt, files and tools"),
    right = add(cols, "div", null, "right");
  field(
    left,
    "Files available",
    t.files.map((f) => f.path + " (" + f.size + " bytes)").join(", ") ||
      "No input files",
  );
  const commands = p.messages
    .filter((m) => m.role !== "assistant")
    .flatMap((m) =>
      m.content
        .split("\n")
        .filter(
          (line) => line.includes("MYRMIA") || line.startsWith("Replace word"),
        ),
    );
  const ops = [
    "list",
    "read",
    "find",
    "outline",
    "notes",
    "note",
    "question",
    "permission",
    "change",
  ].filter((k) => commands.some((line) => line.includes('"' + k + '"')));
  field(
    left,
    "Text commands shown",
    ops.map((x) => (x === "find" ? "read with find" : x)).join(", ") ||
      "None shown",
  );
  raw(left, "Command instructions and mentions", commands);
  field(
    left,
    "Function tools",
    p.tools?.map((x) => x.function.name).join(", ") || "None supplied",
  );
  const d = details(
    left,
    "Exact prompt · " +
      p.messages.length +
      (p.messages.length === 1 ? " message" : " messages"),
  );
  d.className = "transcript";
  d.open = expanded;
  d.ontoggle = () => {
    if (d.isConnected) expanded = d.open;
  };
  p.messages.forEach((m, j) => {
    add(d, "strong", j + 1 + " · " + m.role);
    add(d, "div", source(m, c, role.kind), "source");
    literal(d, m.content ?? "", "prompt message");
  });
  raw(left, "Original user prompt", c.prompt);
  add(left, "b", "Source text in this call");
  if (!s.ranges.length) add(left, "p", "No file excerpts in this prompt.");
  const excerpts = [];
  for (const [fid, a, b, , m] of s.ranges) {
    const name = t.files.find((v) => v.id === fid).path;
    const body = new TextDecoder().decode(
      new TextEncoder().encode(c.inputs[name]).slice(a, b),
    );
    excerpts.push(body);
    literal(
      details(
        left,
        name +
          (a === 0 ? " · initial context" : " · lookup") +
          " · bytes " +
          a +
          "–" +
          (b - 1) +
          " · message " +
          m,
      ),
      body,
      "file range",
    );
  }
  if (c.inputs["orchard-log.txt"]) {
    const markers = [
      "pears",
      "14 crates",
      "east gate",
      "Booking RB-482",
      "Dispatch note for RB-482",
    ];
    const found = (term) => excerpts.some((text) => text.includes(term));
    field(
      left,
      "In source excerpts",
      markers.filter(found).join(" · ") || "None",
    );
    field(
      left,
      "Absent from excerpts",
      markers.filter((x) => !found(x)).join(" · ") || "None",
    );
  }
  raw(left, "Exact request payload", p);
  const answer = box(right, "Model response", "reply");
  literal(answer, reply.content ?? "", "answer");
  raw(answer, "Full recorded response", reply);
  const effects = box(right, "What changed");
  for (const [k, list] of Object.entries(s.changes))
    field(effects, k, list.join(" ") || "No recorded change.");
  const ledger = details(
    effects,
    "Run records · " +
      s.controller.length +
      (s.controller.length === 1 ? " event" : " events"),
  );
  for (const e of t.run_events.filter((e) => s.controller.includes(e.id))) {
    const data = JSON.parse(e.detail);
    const item =
      data.attempt || data.review || data.id || e.task_id || e.run_id;
    const amount = data.actual_cost ?? data.cost ?? data.est_cost;
    add(
      ledger,
      "p",
      "#" +
        e.id +
        " · " +
        e.type.replaceAll("_", " ") +
        " · " +
        item +
        (amount == null ? "" : " · $" + amount),
    );
  }
  for (const w of named(part, "workspace"))
    raw(effects, "Command and returned result", w);
  if (role.kind === "draft") {
    raw(
      effects,
      "Proposal and assigned work",
      part.filter((e) =>
        [
          "draft",
          "assignment",
          "discarded_suggestion",
          "proposal_tree",
        ].includes(e.kind),
      ),
    );
    for (const a of named(part, "allocation").slice(-1)) {
      field(
        effects,
        "Allocation",
        a.selected +
          (a.selected === 1
            ? " child task selected. "
            : " child tasks selected. ") +
          a.options
            .map(
              (o) =>
                o.parts +
                (o.parts === 1
                  ? " child required at least "
                  : " children required at least ") +
                o.minimum +
                " calls" +
                (o.rejected ? " (" + o.rejected + ")" : ""),
            )
            .join(". ") +
          ".",
      );
      raw(effects, "Allocation record", a);
    }
  }
  const service = named(part, "service")[0];
  field(
    effects,
    "After this call",
    t.balance.ceiling -
      i -
      1 +
      " of " +
      t.balance.ceiling +
      " calls left, including reservations",
  );
  field(
    effects,
    "This call",
    reply.usage.prompt_tokens +
      " input and " +
      reply.usage.completion_tokens +
      " generated tokens · " +
      service.elapsed_s.toFixed(2) +
      " s service",
  );
  if (row.notes[i]) field(effects, "Observer note", row.notes[i]);
  const controller = t.run_events.filter((e) => s.controller.includes(e.id));
  raw(effects, "Submission events in this interval", part);
  raw(
    effects,
    "Run events after reply until next send or settlement",
    controller,
  );
  add(
    effects,
    "small",
    "These are serial runs. A time interval alone does not establish cause.",
  );
  for (const card of [left, answer, effects])
    btn(jump, card.querySelector("h2").textContent, () => {
      const heading = card.querySelector("h2");
      heading.tabIndex = -1;
      heading.focus();
      heading.scrollIntoView({ block: "start" });
    });
}
function outcome(row, c, id) {
  const t = row.trace;
  const out = box(panel, "What the user received", "intro");
  field(out, "Status", t.run?.status || t.status);
  field(out, "Submission", t.id);
  if (t.run_id) field(out, "Run", t.run_id);
  for (const line of row.entry.streams) {
    add(out, "strong", line.label);
    literal(out, line.text, "answer");
  }
  if (t.run?.error) field(out, "Saved error", t.run.error);
  for (const q of named(t.events, "question")) raw(out, "Pending question", q);
  field(
    out,
    "Requested name",
    c.target || "No output requested from the missing input",
  );
  if (Object.keys(row.files).length)
    files(
      out,
      Object.fromEntries(
        Object.entries(row.files).map(([k, v]) => [k.split("/").at(-1), v]),
      ),
      true,
    );
  else field(out, "Publication", "None. No download.");
  for (const [path, body] of Object.entries(row.drafts))
    raw(out, "Draft · " + path, body);
  const b = t.balance;
  const stats = box(panel, "Budget and recovery", "intro");
  field(stats, "Document estimate", estimate(t));
  field(
    stats,
    "Calls",
    b.dispatched +
      " spent · " +
      b.held +
      " held · " +
      (b.uncommitted == null
        ? "no limit recorded"
        : b.uncommitted + " remaining"),
  );
  field(
    stats,
    "Usage",
    row.usage.input_tokens +
      " input · " +
      row.usage.generated_tokens +
      " generated · $0 local charge",
  );
  field(
    stats,
    "Service time",
    row.usage.recorded_service_s == null
      ? "No service sample"
      : row.usage.recorded_service_s.toFixed(2) + " s",
  );
  field(
    stats,
    "Caller time",
    row.seconds == null ? "Unavailable" : row.seconds.toFixed(2) + " s",
  );
  field(stats, "Assessment", row.passed ? "Passed" : "Did not pass");
  raw(stats, "Independent grades", row.votes);
  raw(stats, "Recovery checks and evidence", row.recovery);
  raw(stats, "Setup, original interface and commands", row.entry);
  raw(stats, "Study settings and input hashes", records.meta);
  raw(stats, "Complete public submission trace", t);
  if (row.comment) field(stats, "Observer note", row.comment);
  const alt = (id[0] === "A" ? "B" : "A") + id[1];
  const options = add(panel, "div", null, "choices");
  if (records.rows[alt])
    btn(options, "Other operator · same request", () => move(alt, 0));
  const pair = { 2: 4, 3: 5, 4: 2, 5: 3 }[id[1]];
  if (pair)
    btn(options, "Compare " + (pair > 3 ? "directory" : "attachments"), () =>
      move(id[0] + pair, 0),
    );
}
function render() {
  let [id, pos] = location.hash.slice(1).split("/");
  if (!Object.hasOwn(records.rows, id)) id = "A1";
  const row = records.rows[id],
    c = records.cases[Number(id[1]) - 1];
  const labels = [
    "Original request",
    ...row.steps.map((_, i) => callName(row, i)),
    "What the user received",
  ];
  const n = /^\d+$/.test(pos) && Number(pos) < labels.length ? Number(pos) : 0;
  for (const a of panel.querySelectorAll("a[download]"))
    URL.revokeObjectURL(a.href);
  example.value = id;
  step.replaceChildren();
  panel.replaceChildren();
  nav.replaceChildren();
  const rail = document.querySelector(".rail");
  rail.replaceChildren();
  labels.forEach((label, j) => {
    step.add(new Option(j + 1 + " · " + label, j));
    add(rail, "i", null, j <= n ? "done" : "");
  });
  step.value = n;
  document.querySelector("#meter").textContent =
    "Step " + (n + 1) + " of " + labels.length;
  panel.dataset.position = id + "/" + n;
  const h = add(panel, "h1", labels[n]);
  h.tabIndex = -1;
  if (n === 0) request(row, c);
  else if (n === labels.length - 1) outcome(row, c, id);
  else info(id, row, n - 1, c);
  if (n) btn(nav, "← Back", () => move(id, n - 1));
  if (n < labels.length - 1) {
    add(nav, "b", "What happened next");
    btn(
      nav,
      "Next · " + labels[n + 1] + " →",
      () => move(id, n + 1),
      "primary",
    );
  } else btn(nav, "Start again", () => move(id, 0), "primary");
  document.querySelector("footer").textContent =
    "Recorded first attempt · " +
    row.label +
    " · Operator B is a fresh agent. Observer notes were added after settlement.";
  h.focus({ preventScroll: true });
  scrollTo(0, 0);
}
for (const [id, row] of Object.entries(records.rows))
  example.add(new Option(id + " · " + row.label, id));
example.onchange = () => move(example.value, 0);
step.onchange = () => move(example.value, step.value);
window.addEventListener("hashchange", render);
render();
