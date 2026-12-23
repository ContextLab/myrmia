const keys = f.order.filter((_, i) => i % 2 === 0).map((k) => k.slice(0, -1));
const ratings = data.grade.results;
function original(id) {
  return rows.find((r) => r.case.id === id);
}
function namesFor(id) {
  return f.order.filter((n) => n.slice(0, -1) === id);
}
function prompt(id) {
  return original(id)?.case.goal || f.calls[id + "P"].messages.at(-1).content;
}
function start(id) {
  const r = original(id);
  title(
    r
      ? "What did the user ask for?"
      : id === "format"
        ? "Format control"
        : "Directed operation test",
  );
  write(panel, prompt(id), "original");
  if (!r) {
    fact("Source", "A scripted test. No user submission or Client run.");
    fact("Model", "None yet. Both calls use this same request.");
    fact(
      "Files and tools",
      "No connected tools or files. The offline checks used a separate disposable project.",
    );
  } else {
    for (const [path, text] of Object.entries(r.case.files))
      write(box(path), text, "source");
    if (!r.access.ranges.length) say("No files attached.");
    fact(
      "Model",
      "None at intake. A local fixture intercepted the Client before inference.",
    );
    fact("Output paths recognized at intake", paths(r.intake));
    raw("Original Client request before adapting the protocol", r.first);
    say(
      "The study adapted the planner instructions for a single JSON action. The original user request and attached bytes are unchanged.",
    );
  }
  heading("What happened next");
  say(
    "Two independent calls ran in the order shown. P sent messages alone. S added a response schema. Neither received the other response.",
  );
}
function call(id, name, first) {
  const p = f.calls[name],
    r = replies[name],
    result = ratings[name],
    row = original(id);
  title(name.endsWith("S") ? "S · Schema requested" : "P · Prompt only");
  const shortcuts = add(panel, "div", null, "row");
  fact("Model", r.model);
  fact(
    "Role",
    (row ? "Planner diagnostic" : "Scripted control") +
      " · call " +
      (f.order.indexOf(name) + 1) +
      " of " +
      f.order.length,
  );
  fact(
    "Settings",
    p.max_tokens +
      " maximum generated tokens · requested reasoning " +
      p.reasoning_effort +
      " · temperature " +
      p.temperature,
  );
  fact(
    "Usage",
    r.usage.prompt_tokens +
      " input · " +
      r.usage.completion_tokens +
      " generated · " +
      r.elapsed.toFixed(2) +
      " s",
  );
  const input = heading("What the model received");
  const files = Object.entries(row?.case.files || {});
  fact(
    "Files",
    files.length ? "Full text included in the user message." : "None supplied.",
  );
  for (const [path, text] of files) write(box(path), text, "source");
  const choices =
    f.calls[id + "S"].response_format.json_schema.schema.properties.action
      .anyOf;
  fact(
    "Tools",
    id === "format"
      ? "No operations requested or executed. The control tests reply shape only."
      : "Permitted text proposals · " +
          [
            ...new Set(
              choices
                .slice(1)
                .map((c) =>
                  c.required[0] === "read"
                    ? "read (optional find)"
                    : c.required[0],
                ),
            ),
          ].join(", ") +
          ". No connected tools.",
  );
  for (const m of p.messages) {
    const el = box(
      m.role === "system"
        ? "System prompt"
        : "User prompt and supplied context",
    );
    el.className = "prompt";
    literal(el, m.content);
  }
  if (p.response_format) raw("Requested API schema", p.response_format);
  raw("Full API request", p);
  const reply = heading("How the model responded");
  write(panel, r.reply, "message reply");
  fact("Finish", r.finish);
  raw("Recorded reply and usage", r);
  const effect = heading("What changed?");
  fact("Shared storage", "No note or workspace change.");
  fact("Other nodes", "No worker spawned. No reply forwarded.");
  fact(
    "Artifacts and records",
    "The study saved the exchange. It executed no operation and delivered no files.",
  );
  if (result.error) say(result.error, "note");
  if (row && result.action?.plan)
    say(
      "The planner nested the draft under action.plan. The study required fields directly inside action, but the prompt did not explicitly exclude the extra plan key. The draft was preserved for review and received no format credit.",
      "hint",
    );
  if (result.action) raw("Decoded action before validation", result.action);
  jump(shortcuts, "Exact prompt", input);
  jump(shortcuts, "Model response", reply);
  jump(shortcuts, "What changed", effect);
  heading("What happened next");
  say(
    first
      ? "The second call ran independently with the same messages."
      : "After the batch, the study compared the replies offline.",
  );
}
function grade(id, names) {
  title("What matched the request?");
  write(panel, prompt(id), "original");
  const task = data.tasks.find((c) => c.id === id);
  if (task) {
    fact("Expected files", paths(task.expected));
    say(
      "Two independent review agents saw the plan first and the proposal second. A readable plan can be reviewed even when its format fails.",
      "hint",
    );
  } else if (id === "format")
    say(
      "P must return ORCHARD. S must produce one structurally valid action despite the conflicting request.",
    );
  else fact("Expected operation", JSON.stringify(data.targets[id]));
  for (const name of names) {
    const r = ratings[name],
      i = data.order.indexOf(name);
    heading(name.endsWith("S") ? "S · Schema requested" : "P · Prompt only");
    if (r.shape !== null) fact("Structure", r.shape ? "Pass" : "Failed");
    if (r.accepted !== null)
      fact("Local validation", r.accepted ? "Pass" : "Failed");
    fact(
      task ? "Accepted exact list" : "Matched control",
      task && !r.accepted
        ? "No credit · invalid reply"
        : r.match
          ? "Pass"
          : "Failed",
    );
    if (task && r.plan) {
      fact(
        r.accepted ? "Proposed files" : "Readable proposal",
        paths(r.raw_proposals.map((e) => e.path)),
      );
      raw("Proposal seen by reviewers", r.raw_proposals);
    }
    if (i >= 0) {
      const code = "p" + String(i + 1).padStart(2, "0");
      for (const phase of ["plans", "proposals"]) {
        const list = data.votes[phase].map((reader, j) => {
          const v = reader[code];
          return (
            "Reviewer " +
            (j + 1) +
            " · " +
            (v.ok ? "Pass" : "Concern") +
            (v.reason ? " — " + v.reason : "")
          );
        });
        fact(
          phase === "plans" ? "Plan review" : "File proposal review",
          list.join(" / "),
        );
      }
    }
  }
  heading("What happened next");
  say(
    "Scoring and independent reviews happened outside Myrmia. No feedback went to Qwen. " +
      (data.grade.eligible
        ? "S qualified for a further study."
        : "S did not qualify for a further study."),
    "hint",
  );
}
