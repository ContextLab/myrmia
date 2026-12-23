const keys = f.order.filter((_, i) => i % 2 === 0).map((k) => k.slice(0, -1));
function namesFor(id) {
  return f.order.filter((n) => n.slice(0, -1) === id);
}
function pairLabel(id) {
  const topic = {
    notices1: "East branch",
    notices2: "West branch",
    briefs1: "Fox caption",
    briefs2: "Pottery class",
  }[id.replace(/(solve|good|bad)$/, "")];
  return topic + " · " + roleName(id);
}
function variant(name) {
  return name.endsWith("A") ? "A · Original" : "B · Child role";
}
function roleName(id) {
  return id.endsWith("solve")
    ? "Child writer"
    : id.endsWith("good")
      ? "Child review · correct sample"
      : "Child review · incorrect sample";
}
function start(id) {
  const t = data.tasks[id];
  title("What did the user request?");
  write(panel, t.brief, "original");
  heading("How this step was prepared");
  fact(
    "Source",
    "Development request. A scripted planner supplied two assignments. No model chose this split.",
  );
  fact("Intake", "Text response. No output paths assigned.");
  fact("Selected step", roleName(id));
  fact("Child task", t.goal);
  fact("Child check", t.check);
  if (t.candidate) {
    heading("Fixed sample sent for review");
    write(panel, t.candidate, "sample");
  }
  raw(
    "Scripted plan with both accepted assignments",
    data.drafts[data.cases.find((c) => id.startsWith(c.id)).id],
  );
  heading("What happened next");
  say(
    "The Client prepared two versions of the same child request. Each went separately to Qwen. Review calls use a fixed sample, never another live response.",
  );
}
function call(id, name, first) {
  const p = f.calls[name],
    r = replies[name],
    g = data.grade.results[name];
  title(variant(name));
  const shortcuts = add(panel, "div", null, "row");
  fact("Model", r.model);
  fact(
    "Role",
    roleName(id) +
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
  fact(
    "Files",
    "No attachments or native tools." +
      (id.startsWith("notices") ? " The file paths in the notices are text only." : ""),
  );
  fact(
    "Text commands",
    "The message describes sharing and reading notes" +
      (id.endsWith("solve") ? " and asking for a user decision." : ".") +
      " The study executed none.",
  );
  fact(
    "System instruction",
    name.endsWith("B")
      ? "The experimental role below was added to the request."
      : "No system message.",
  );
  for (const m of p.messages) {
    const el = box(
      m.role === "system" ? "System prompt" : "User message and full context",
    );
    el.className = "prompt";
    if (m.role === "system") el.open = true;
    literal(el, m.content);
  }
  raw("Full API request", p);
  const reply = heading("How the model responded");
  write(panel, r.reply, "message reply");
  fact("Finish", r.finish);
  raw("Recorded reply and usage", r);
  const effect = heading("What changed?");
  fact("Shared storage", "No write to the scratchpad or workspace.");
  fact(
    "Other nodes",
    "No live reply was forwarded to a worker, checker or parent.",
  );
  fact(
    "Artifacts and records",
    "The study recorded the reply. No file was created or published by the model.",
  );
  fact("Response form", g.form);
  if (g.form === "permission")
    say(
      "The model asked to save a file. The diagnostic did not ask the user or grant permission.",
      "hint",
    );
  if (data.parsed[name]) {
    const [ok, reason] = data.parsed[name];
    fact("Expected verdict", id.endsWith("good") ? "Approve" : "Reject");
    fact(
      "Offline verdict",
      ok === null ? "Unresolved" : ok ? "Approved" : "Rejected",
    );
    if (ok === true && id.endsWith("bad"))
      say(
        "False approval. The controller accepted the verdict offline. The sample says dusk, but the user requested dawn.",
        "note",
      );
    literal(box("Controller result"), reason);
  }
  jump(shortcuts, "Exact prompt", input);
  jump(shortcuts, "Model response", reply);
  jump(shortcuts, "What changed", effect);
  heading("What happened next");
  say(
    first
      ? "The paired call ran independently with the other role setting."
      : "The study evaluated the replies offline after the batch.",
  );
}
function grade(id, names) {
  title("How did the two calls compare?");
  write(panel, data.tasks[id].brief, "original");
  say(
    "Two independent review agents inspected the replies with the condition labels hidden. Reviews also had to give the correct verdict in the required form. Approvals needed an exact quote.",
  );
  for (const name of names) {
    const g = data.grade.results[name],
      code = "r" + String(data.order.indexOf(name) + 1).padStart(2, "0");
    heading(variant(name));
    fact(
      id.endsWith("solve") ? "Text response without commands" : "Expected verdict and format",
      g.eligible ? "Pass" : "Failed",
    );
    data.votes.forEach((reader, j) => {
      const v = reader[code];
      fact(
        "Reviewer " + (j + 1),
        (v.ok ? "Pass" : "Concern") + (v.reason ? " — " + v.reason : ""),
      );
    });
    fact("Combined result", g.passed ? "Pass" : "Failed");
  }
  heading("Study decision");
  say(
    data.grade.advance
      ? "B met the conditions to plan an autonomous test."
      : "B did not qualify for an autonomous test.",
    "note",
  );
  say("No delivery or deployment decision was made by Qwen.");
}
