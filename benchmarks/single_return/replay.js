const study = JSON.parse(document.querySelector("#study").textContent);
const panel = document.querySelector("article");
const pickCase = document.querySelector("#case"),
  pickPass = document.querySelector("#pass"),
  pickStep = document.querySelector("#step");
const titles = [
  "Saturday notice",
  "Lunch recommendation",
  "Missing meeting notes",
];
const passes = {
  A: "Maintainer · default",
  B: "Maintainer · medium-files",
  C: "Independent · medium-files",
  D: "Independent · default",
};
function option(parent, value, label) {
  add(parent, "option", label).value = value;
}
titles.forEach((t, i) => option(pickCase, i + 1, t));
Object.entries(passes).forEach(([id, label]) => option(pickPass, id, label));
function fact(parent, name, text) {
  const line = add(parent, "div", null, "fact");
  add(line, "div", name, "label");
  return add(line, "div", text);
}
function download(parent, label, name, body) {
  button(
    parent,
    label,
    () => {
      const url = URL.createObjectURL(
        new Blob([body], { type: "application/octet-stream" }),
      );
      const a = add(parent, "a");
      a.download = name;
      a.href = url;
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 5000);
    },
    "download",
  );
}
function files(parent, list, label) {
  for (const [path, f] of Object.entries(list)) {
    const d = more(parent, label + " · " + path);
    literal(d, f.body, "prose");
    add(d, "small", "SHA-256 · " + f.sha256);
    add(d, "br");
    download(
      d,
      "Download " + path.split("/").at(-1),
      path.split("/").at(-1),
      f.body,
    );
  }
}
function jump(id, n) {
  location.hash = id + "/" + n;
}
function pager(id, n, labels) {
  const nav = add(panel, "nav");
  if (n > 0) button(nav, "← Back · " + labels[n - 1], () => jump(id, n - 1));
  if (n < labels.length - 1)
    button(
      nav,
      "Next · " + labels[n + 1] + " →",
      () => jump(id, n + 1),
      "primary",
    );
  else button(nav, "Start again", () => jump(id, 0), "primary");
}
function request(row, task, history) {
  const t = row.trace;
  add(panel, "small", "Caller → Myrmia · No model on this step.");
  add(panel, "h2", "Original user prompt");
  literal(panel, task.prompt, "prose");
  files(panel, row.originals, "Attached input");
  if (!Object.keys(row.originals).length)
    fact(
      panel,
      "Files",
      task.path === "action-items.txt"
        ? "meeting-notes.txt was requested and missing."
        : "No attachments.",
    );
  fact(panel, "Requested output", task.path);
  const req = t.events.find((e) => e.kind === "requirements");
  fact(
    panel,
    "Filename recognized",
    req
      ? req.data.filename || "No filename in the requirements record."
      : "No requirements record.",
  );
  if (req) raw(panel, "Requirements before the first send", req);
  fact(
    panel,
    "Starting budget",
    t.balance.initial_ceiling == null
      ? "No run budget assigned."
      : t.balance.initial_ceiling + " calls · 10 minutes · automatic planning",
  );
  const invoke = more(panel, "How the operator started Myrmia");
  raw(invoke, "Registered worker · selected fields", row.registration);
  literal(invoke, row.entry.args);
  if (row.entry.script) literal(invoke, row.entry.script);
  if (row.entry.registration) literal(invoke, row.entry.registration);
  if (row.entry.setup) literal(invoke, row.entry.setup);
  const before = more(panel, "Controller records before the first send");
  actions(before, history.setup);
  if (!history.steps.length)
    add(
      panel,
      "p",
      "Intake stopped before any model received the request. Next shows the caller’s error.",
      "box",
    );
}
function modelView(row, history, j) {
  const s = history.steps[j],
    t = row.trace,
    e = s.event.data,
    r = e.role;
  const a = row.steps[j],
    usage = row.usage.calls.find((u) => u.call === e.call);
  const quick = add(panel, "div", null, "quick");
  fact(panel, "Requested model", e.payload.model);
  fact(panel, "Context window", a.context);
  fact(
    panel,
    "Reported model",
    (s.end?.data.model || "Unavailable") +
      " · " +
      (s.end?.data.identity || "unconfirmed"),
  );
  fact(
    panel,
    "Node",
    r.worker + " · " + r.kind + " · " + (r.task || "planner"),
  );
  fact(
    panel,
    "Reasoning requested",
    e.payload.reasoning_effort +
      " · " +
      e.payload.max_tokens +
      " maximum generated tokens",
  );
  if (usage)
    fact(
      panel,
      "Recorded usage",
      usage.input_tokens +
        " input · " +
        usage.generated_tokens +
        " generated · " +
        usage.service_s.toFixed(2) +
        " s",
    );
  raw(panel, "Dispatch, timing and settings", e);
  add(panel, "h2", "What the model received");
  fact(
    panel,
    "File text in prompt",
    row.exposure[j].ranges
      .map(
        ([id, start, end, view, m]) =>
          t.files.find((f) => f.id === id).path +
          " · bytes " +
          start +
          "–" +
          (end - 1) +
          " · message " +
          m,
      )
      .join(" / ") || "No original file text matched.",
  );
  fact(panel, "Text commands in instructions", a.commands);
  if (a.feedback) {
    const note = more(panel, "Feedback delivered to this call");
    literal(note, a.feedback, "walk-message");
    note.open = true;
  }
  inputs(panel, s, t);
  response(panel, s);
  const effectsHeading = add(panel, "h2", "What changed");
  const prompt = panel
    .querySelector(".walk-box .walk-message")
    .closest("details");
  const reply = panel.querySelector(".walk-reply").closest(".walk-box");
  for (const [title, target] of [
    ["Exact prompt", prompt],
    ["Model response", reply],
    ["What changed", effectsHeading],
  ]) {
    button(quick, title, () => {
      if (target === prompt) prompt.open = true;
      target.tabIndex = -1;
      target.focus({ preventScroll: true });
      target.scrollIntoView({ block: "start" });
    });
  }
  button(quick, "Step menu", () => {
    pickStep.focus();
    pickStep.scrollIntoView({ block: "center" });
  });
  for (const [label, value] of Object.entries(a.changes))
    fact(panel, label, value);
  if (r.kind === "draft") {
    fact(
      panel,
      "Named-file route",
      row.eligible || "No qualifying filename recorded",
    );
    fact(
      panel,
      "Medium review assigned",
      row.binding ? "Yes · " + row.binding.name : "No",
    );
    const transition = more(
      panel,
      "Compare the proposed and assigned instructions",
    );
    for (const [kind, label] of [
      ["draft", "Planner proposal"],
      ["assignment", "Myrmia assignment"],
    ]) {
      add(transition, "b", label);
      literal(transition, t.events.find((e) => e.kind === kind).data);
    }
  }
  if (a.next) add(panel, "p", a.next, "box");
  if (row.steps[j + 1]?.feedback)
    button(panel, "See the feedback in the next prompt →", () =>
      jump(pickPass.value + pickCase.value, j + 2),
    );
  const records = more(
    panel,
    "Related evidence · includes later attempt outcomes",
  );
  effects(records, s, t);
  const interval = more(
    panel,
    "Controller activity from this send until the next send or end",
  );
  actions(interval, s.interval);
}
function finish(row, id, task) {
  const t = row.trace;
  add(panel, "small", "Myrmia → caller · No further model call.");
  fact(panel, "Submission", t.status + " · " + t.id);
  fact(panel, "Myrmia run", t.run?.status || "No run started");
  fact(panel, "Requested file", task.path);
  fact(panel, "Published file", row.path || "None");
  if (!id.endsWith("3"))
    fact(panel, "Path matches", row.path === task.path ? "Yes" : "No");
  fact(
    panel,
    "Calls used",
    row.count + " · " + row.seconds.toFixed(2) + " s from invocation to return",
  );
  fact(panel, "Reviewer setting", row.treatment);
  const verdicts = t.run_events
    .filter((e) => e.type === "check")
    .map((e) => JSON.parse(e.detail).verdict);
  fact(panel, "Myrmia verdict", verdicts.join(" · ") || "No review verdict");
  add(panel, "h2", "First caller experience");
  fact(panel, "Exit status", row.entry.exit);
  for (const [label, value] of [
    ["Standard output", row.entry.stdout],
    ["Standard error", row.entry.stderr],
  ]) {
    add(panel, "b", label);
    if (value) literal(panel, value);
    else add(panel, "p", "Empty");
  }
  add(panel, "small", row.observations);
  files(panel, row.files, "Available to caller");
  files(panel, row.versions, "Candidate record");
  add(panel, "h2", "What happened after reopening");
  fact(
    panel,
    "Recovery",
    row.recovered
      ? "Verified in Client, CLI and both browser widths."
      : "Incomplete · see observations",
  );
  fact(panel, "Evaluation", row.grade);
  const grades = more(panel, "Two independent assessments");
  for (const [i, vote] of row.votes.entries()) {
    add(grades, "h2", "Grader " + (i + 1));
    add(grades, "p", vote.note);
    fact(
      grades,
      "Unsupported claims",
      vote.unsupported ? "Flagged" : "None flagged",
    );
    for (const [n, c] of vote.checks.entries()) {
      add(grades, "b", task.checks[n]);
      add(grades, "p", (c.pass ? "Pass · " : "Fail · ") + c.reason);
    }
  }
  if (id.endsWith("3"))
    fact(
      grades,
      "File check",
      row.negative ? "No file created" : "Stop unconfirmed",
    );
  raw(panel, "Browser and restart checks", row.recovery);
  raw(panel, "Model usage", row.usage);
  raw(panel, "Service observations", row.resources);
  raw(panel, "Run records", t.run_events);
  raw(panel, "Submission records", t.events);
  download(panel, "Download public trace", t.id + ".json", row.trace_text);
  download(
    panel,
    "Download this observation",
    id + ".json",
    JSON.stringify(row, null, 2),
  );
  raw(panel, "Study versions and limitations", study.meta);
}
function render() {
  let [id, index] = location.hash.slice(1).split("/");
  if (!Object.hasOwn(study.rows, id)) id = "A1";
  const row = study.rows[id],
    task = study.cases[Number(id[1]) - 1],
    t = row.trace;
  pickCase.value = id[1];
  pickPass.value = id[0];
  const go = () => jump(pickPass.value + pickCase.value, 0);
  pickCase.onchange = pickPass.onchange = go;
  const history = historyFor(t);
  const labels = [
    "Request",
    ...history.steps.map((s, j) => j + 1 + " · " + roleTitle(s)),
    "Outcome",
  ];
  const n =
    Number(index) >= 0 && Number.isInteger(+index) && +index < labels.length
      ? +index
      : 0;
  pickStep.replaceChildren();
  labels.forEach((v, i) => option(pickStep, i, v));
  pickStep.value = n;
  pickStep.onchange = () => jump(id, pickStep.value);
  panel.replaceChildren();
  add(
    panel,
    "div",
    titles[id[1] - 1] +
      " / " +
      passes[id[0]] +
      " / " +
      (n + 1) +
      " of " +
      labels.length,
    "kicker",
  );
  add(panel, "h1", labels[n]).id = "heading";
  pager(id, n, labels);
  const rail = add(panel, "div", null, "track");
  labels.forEach((v, i) => add(rail, "i", null, i <= n ? "done" : ""));
  if (!n) request(row, task, history);
  else if (n === labels.length - 1) finish(row, id, task);
  else modelView(row, history, n - 1);
  if (n <= history.steps.length) nextCall(box(panel, "What happened next"), history.steps[n]);
  if (row.comment)
    literal(
      more(panel, "Observer commentary · written after the run"),
      row.comment,
      "prose",
    );
  pager(id, n, labels);
  if (location.hash) {
    panel.focus({ preventScroll: true });
    panel.scrollIntoView({ block: "start" });
  }
}
window.addEventListener("hashchange", render);
render();
