"use strict";
const find = (s) => document.querySelector(s),
  data = JSON.parse(find("#study").textContent);
const { freeze: f, replies } = data.record,
  rows = f.rows,
  panel = find("article");
const pick = find("#cases"),
  steps = find("#steps");
function add(p, t, s, cls) {
  const el = document.createElement(t);
  if (s != null) el.textContent = s;
  if (cls) el.className = cls;
  p.append(el);
  return el;
}
const write = (p, s, cls) => add(p, "pre", s, cls);
const literal = (p, s) => write(p, s, "message");
const say = (s, cls) => add(panel, "p", s, cls);
const title = (s) => {
  const el = add(panel, "h1", s);
  el.id = "title";
};
const heading = (s) => add(panel, "h2", s);
const paths = (v) =>
  v === null
    ? "No valid decision"
    : v.length
      ? v.map((x) => "“" + x + "”").join(", ")
      : "No new files";
function fact(label, s) {
  const dl = add(panel, "dl", null, "fact");
  add(dl, "dt", label);
  add(dl, "dd", s);
}
function box(label) {
  const el = add(panel, "details");
  add(el, "summary", label);
  return el;
}
function raw(label, value) {
  write(box(label), JSON.stringify(value, null, 2));
}
function button(p, s, fn, cls) {
  const b = add(p, "button", s, cls);
  b.onclick = fn;
  return b;
}
function jump(row, label, el) {
  button(row, label, () => {
    if (label === "Exact prompt")
      panel.querySelectorAll(".prompt").forEach((p) => (p.open = true));
    if (el.tagName === "DETAILS") el.open = true;
    el.tabIndex = -1;
    el.focus({ preventScroll: true });
    el.scrollIntoView({ block: "start" });
  });
}
function start(row) {
  const c = row.case;
  title("What did the user ask for?");
  write(panel, c.goal, "original");
  heading("Original inputs");
  if (!Object.keys(c.files).length) say("No files were attached.");
  for (const [n, s] of Object.entries(c.files)) write(box(n), s, "source");
  heading("What Myrmia recorded at intake");
  fact("Model", "None. The Client processed the request locally.");
  fact("Files recognized", paths(row.intake));
  fact(
    "Route",
    row.state === "draft"
      ? "First planner call"
      : row.state === "direct"
        ? "Direct route. Planning skipped."
        : "Stopped before planning.",
  );
  fact(
    "Names imposed on plan",
    row.imposed ? "Yes, from the file set." : "None.",
  );
  if (row.rejection) say(row.rejection, "note");
  if (row.direct.length) raw("Recorded direct route", row.direct);
  heading("What happened next");
  say(
    "The study intercepted the first outgoing request before inference. It used the original prompt, attachments and a simulated local model listing. No reply was supplied to the Client.",
  );
  if (row.state === "draft")
    say(
      "The following two calls sent separate versions of that planner request to the real local model. Follow them in recorded order.",
      "hint",
    );
  else
    say(
      "There was no planner call to compare. The study sent no request to Qwen.",
      "hint",
    );
}
function call(row, name, item, next) {
  const arm = name.slice(-1),
    p = f.calls[name],
    r = replies[name],
    d = item[arm];
  title(
    arm === "A"
      ? "A · Ordinary planning prompt"
      : "B · Planning with explicit filenames",
  );
  const shortcuts = add(panel, "div", null, "row");
  heading("Which model performed this step?");
  fact("Model", r.model);
  fact(
    "Node",
    "Root planner · call " +
      (f.order.indexOf(name) + 1) +
      " of " +
      f.order.length,
  );
  fact(
    "Budget",
    p.max_tokens +
      " generated tokens · reasoning " +
      p.reasoning_effort +
      " · temperature " +
      p.temperature,
  );
  fact(
    "Actual usage",
    r.usage.prompt_tokens +
      " input · " +
      r.usage.completion_tokens +
      " generated · " +
      r.elapsed.toFixed(2) +
      " seconds",
  );
  const inputHeading = heading("What the planner received");
  const files = Object.entries(row.case.files);
  fact(
    "Files",
    files.length
      ? "Full contents included in the user message."
      : "No attachments",
  );
  for (const [path, text] of files) write(box(path), text, "source");
  const commands = ["list", "read", "outline", "note", "notes"].filter((cmd) =>
    p.messages.some((m) => m.content.includes('MYRMIA {"' + cmd + '":')),
  );
  fact(
    "Tools",
    "Text commands offered · " + commands.join(", ") + ". None executed.",
  );
  fact("Prior response", "None. This call starts with the user request.");
  if (row.access.ranges.length)
    raw("Exact source ranges in message 2", row.access);
  if (arm === "B") literal(box("Instruction added by the study"), data.suffix);
  for (const m of p.messages) {
    const d = box(
      m.role === "system"
        ? "System prompt"
        : "User prompt and supplied context",
    );
    d.className = "prompt";
    literal(d, m.content);
  }
  raw("Full API request", p);
  const replyHeading = heading("How the model responded");
  write(panel, r.reply, "message reply");
  fact("Finish", r.finish);
  raw("Recorded reply and usage", r);
  const changes = heading("What changed?");
  if (d.error) {
    fact(
      "File decision",
      "Invalid reply. The study stopped parsing before checking any filenames.",
    );
    say(
      {
        b04B: "A question followed the fenced plan.",
        b07B: "An answer followed the plan.",
        a08B: "The reply combined a note object and a plan. No note was saved.",
      }[name] || "The study required a single plan.",
      "note",
    );
    literal(box("Parser error"), d.error);
  } else if (arm === "A") {
    fact(
      "Paths extracted from prose",
      d.paths.length ? paths(d.paths) : "Parser found no names.",
    );
    fact(
      "How extracted",
      "The parser read only the instructions and check. It can miss filenames even when the planner names them.",
    );
  } else {
    fact("Proposed paths", paths(d.paths));
    fact(
      "How extracted",
      "The study checked the new_files field against the original request.",
    );
  }
  for (const x of d.proposals || [])
    if (x && typeof x.quote === "string")
      literal(box("Support for " + String(x.path)), x.quote);
  fact("Shared storage", "No scratchpad write or workspace operation.");
  fact(
    "Other nodes",
    "None spawned. No response forwarded." +
      (d.plan?.subtasks.length
        ? " The plan suggested " + d.plan.subtasks.length + " subtasks."
        : ""),
  );
  fact(
    "Artifacts and records",
    "The study saved the exchange and measured the proposal. No delivery, file assignment or publication.",
  );
  jump(shortcuts, "Exact prompt", inputHeading);
  jump(shortcuts, "Model response", replyHeading);
  jump(shortcuts, "What changed", changes);
  heading("What happened next");
  say(
    next
      ? "The second condition ran independently. It did not receive the first response."
      : "After the batch, the study compared these two responses with the original request and the frozen labels.",
  );
}
function grade(row, item, names) {
  title("What matched the request?");
  write(panel, row.case.goal, "original");
  fact("Expected", paths(item.expected));
  fact("Intake", paths(item.intake));
  for (const arm of ["A", "B"]) {
    const d = item[arm];
    fact(
      arm + " · " + (arm === "A" ? "Extracted from prose" : "Explicit field"),
      (arm === "A" && d.paths?.length === 0
        ? "Parser found no names"
        : paths(d.paths)) +
        " · " +
        (JSON.stringify(d.paths) === JSON.stringify(item.expected)
          ? "Exact"
          : "Miss"),
    );
  }
  const missed = item.expected.filter(
    (path) =>
      !item.A.paths?.includes(path) &&
      item.A.plan?.instructions.includes(path) &&
      item.A.plan.check.includes(path),
  );
  if (missed.length)
    fact(
      "Evidence in A",
      "The parser missed " +
        paths(missed) +
        ". The exact name appears in both the instructions and the check for each missed file.",
    );
  heading("Independent review");
  fact("Scoring", "Offline comparison. No further call to Qwen.");
  say(
    "Two independent review agents judged each valid plan before seeing the extracted list in a separate pass. These judgments were never sent to Qwen.",
    "hint",
  );
  for (const name of names) {
    const n = data.order.indexOf(name);
    if (n < 0) {
      say(name + " had no valid plan to review.");
      continue;
    }
    const id = "p" + String(n + 1).padStart(2, "0");
    for (const key of ["plans", "proposals"]) {
      const label =
        name.slice(-1) +
        (key === "plans"
          ? " · Plan"
          : name.endsWith("A")
            ? " · Extracted list"
            : " · File proposal");
      const votes = data.opinions[key].map(
        (v, i) =>
          "Reviewer " +
          (i + 1) +
          " · " +
          (v[id].ok ? "Pass" : "Concern") +
          (v[id].reason ? " — " + v[id].reason : ""),
      );
      fact(label, votes.join(" / "));
    }
  }
  heading("Study decision");
  const s = data.grade;
  fact(
    "Exact lists across 24",
    "Intake " +
      s.scores.intake.exact +
      " · A " +
      s.scores.A.exact +
      " · B " +
      s.scores.B.exact,
  );
  say(
    s.selected
      ? "Condition " +
          s.selected +
          " qualified for separate integration planning."
      : "Neither condition qualified for integration.",
    "note",
  );
  say(
    "These are planning observations. No user file was generated or verified.",
  );
}
function move(i, k) {
  const hash = "#" + rows[i].case.id + "/" + k;
  if (hash === location.hash) render();
  else location.hash = hash;
}
function render() {
  const [id, num] = location.hash.slice(1).split("/");
  const i = Math.max(
      0,
      rows.findIndex((r) => r.case.id === id),
    ),
    row = rows[i],
    item = data.grade.items[i];
  const names = f.order.filter((n) => n.slice(0, -1) === row.case.id),
    end = names.length + 1;
  const k = Number.isInteger(+num) && +num >= 0 && +num <= end ? +num : 0;
  pick.selectedIndex = i;
  steps.replaceChildren();
  const stage = [
    "User request",
    ...names.map((n) =>
      n.endsWith("A") ? "A · Ordinary" : "B · Explicit field",
    ),
    "Comparison",
  ];
  stage.forEach((s, j) => steps.add(new Option(j + 1 + " · " + s, j)));
  steps.selectedIndex = k;
  const meter = find(".progress");
  meter.replaceChildren();
  stage.forEach((s, j) => add(meter, "div", null, j <= k ? "done" : ""));
  panel.replaceChildren();
  const top = add(panel, "div", null, "top");
  add(
    top,
    "span",
    row.case.id + "   /   Step " + (k + 1) + " of " + (end + 1),
    "cap",
  );
  function nav(p) {
    const n = add(p, "nav");
    button(n, "← Back", () =>
      k ? move(i, k - 1) : move(i - 1, rows[i - 1].state === "draft" ? 3 : 1),
    ).disabled = !i && !k;
    button(
      n,
      k < end
        ? "Next · " + stage[k + 1] + " →"
        : i === rows.length - 1
          ? "Start over"
          : "Next request →",
      () => (k < end ? move(i, k + 1) : move((i + 1) % rows.length, 0)),
      "primary",
    );
  }
  nav(top);
  if (k === 0) start(row);
  else if (k === end) grade(row, item, names);
  else call(row, names[k - 1], item, k < names.length);
  nav(panel);
  panel.focus({ preventScroll: true });
  window.scrollTo(0, 0);
}
rows.forEach(({ case: c }) =>
  pick.add(
    new Option(
      c.id + " · " + c.goal.slice(0, 68) + (c.goal.length > 68 ? "…" : ""),
      c.id,
    ),
  ),
);
pick.onchange = () => move(pick.selectedIndex, 0);
steps.onchange = () => move(pick.selectedIndex, steps.selectedIndex);
find("#save").onclick = () => {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = "work-orders.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};
window.onhashchange = render;
render();
