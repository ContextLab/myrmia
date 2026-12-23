function callThrough(current, trace) {
  // Snapshot tasks include the final status and error, even on the first turn.
  const tasks = trace.tasks.map(({ id, parent_id, reply_name, title, goal, check_spec }) => ({
    id,
    parent_id,
    reply_name,
    title,
    goal,
    check_spec,
  }));
  const task = tasks.find((t) => t.id === current.task?.id);
  const sent = new Set(
    trace.events
      .filter((e) => e.kind === "send" && e.id <= current.event.id)
      .map((e) => e.data.call),
  );
  const segments = current.segments.map((s) => ({
    ...s,
    calls: s.calls.filter((c) => sent.has(c)),
  }));
// BEGIN LINES
  if (study.freeze.frames) {
    const through = (e) => e.id <= current.interval.at(-1).id;
    current = {...current, linked: current.linked.filter(through),
      previous: current.previous.filter(through), decisions: current.decisions.filter(through)};
  }
// END LINES
  callView(panel, { ...current, task, segments, versions: [], records: [] }, { ...trace, tasks });
}

function stepEffects(trace, row, current, medium) {
  const id = pick.value;
  const { call, role } = current.event.data;
  const inputs = panel.querySelector(".walk-grid .walk-box");
  const rights = ["read notes"];
  if (!medium) rights.push("share notes");
  if (trace.files.length) rights.push("list, outline and read project files");
  if (["solve", "repair"].includes(role.kind)) rights.push("ask the user a question");
// BEGIN LINES
  if (study.freeze.frames) {
    const sent = current.event.data.payload.messages.filter(m=>m.role!=="assistant").map(m=>m.content).join("\n");
    rights.length = 0;
    for (const [key,label] of [["notes","read notes"],["note","share notes"],["list","list files"],["outline","outline files"],["read","read project files"],["question","ask the user a question"]])
      if (sent.includes('MYRMIA {"'+key+'"')) rights.push(label);
    if (!rights.length) rights.push("No commands shown");
  }
// END LINES
  const access = add(
    inputs,
    "p",
    "MYRMIA text commands in this prompt · " + rights.join(" · "),
    "walk-access",
  );
  inputs.firstChild.after(access);
  const messages = current.event.data.payload.messages;
  const prompt = messages
    .filter((m) => m.role !== "assistant")
    .map((m) => m.content)
    .join("\n");
  for (const e of trace.events) {
    if (e.id >= current.event.id) break;
    if (
      e.kind === "note" &&
      prompt.includes(
        "Recent tentative note: " + JSON.stringify({ author: e.data.author, note: e.data.note }),
      )
    )
      literal(more(inputs, "Shared note in this prompt"), e.data.note, "walk-prompt-note");
  }
  const sends = trace.events.filter((e) => e.kind === "send");

  const [storage, nodes, assets] = panel.querySelectorAll(".walk-row");
  const effect = (group, text) => add(group, "p", text, "walk-effect");
  for (const { data } of current.related) {
    const result = data.result;
    if (result.path && typeof result.text === "string") {
      effect(storage, "Read " + result.path + " · matched by role and command");
      literal(storage, result.text, "walk-read");
    }
  }
  for (const { kind, data } of current.interval) {
    if (kind === "assignment") {
// BEGIN LINES
      if (data.fields.subtasks.length)
        effect(nodes, "Myrmia assigned " + data.fields.subtasks.length + " subtasks.");
      else
// END LINES
      effect(nodes, "Myrmia assigned the work to one root task · " + data.fields.title);
      raw(nodes, "Assignment recorded after planning", data.fields);
    }
    if (kind === "question" && data.call === call)
      effect(assets, "Myrmia recorded a question for the user · " + data.question);
  }

  // The offline verifier checks each event against the reply time and the next send.
// BEGIN LINES
  if (!trace.result_manifest) return;
// END LINES
  const pub = trace.result_manifest.publication;
  for (const [ref, info] of Object.entries(study.versions[id])) {
    const name = ref.split("/").at(-1);
    const writer = sends.find((e) => e.data.call === info.writers.at(-1));
    const body = row.drafts[ref];
    const present =
      prompt.includes("## " + name + "\n" + body) ||
      (name === "response.txt" && prompt.includes("CURRENT ANSWER:\n" + body + "\nEND ANSWER"));
// BEGIN LINES
    if (study.freeze.frames) {
      const seen = study.timeline[id][call];
      if (seen.drafts.includes(ref)) {
        const source = more(inputs, "Draft in this prompt · " + name);
        literal(source, body, "walk-prompt-draft");
        if (role.kind === "verify") raw(source, "Staged version", ref);
      }
      if (seen.writes.includes(ref)) {
        effect(assets, "Myrmia staged " + name + " for review. No file delivered yet.");
        literal(more(assets, "Staged text · " + ref), body, "walk-staged-text");
      }
      if (seen.checks.includes(ref)) {
        for (const check of info.checks) {
          effect(assets, "Myrmia recorded " + check.verdict + " for " + name + ".");
          if (check.verdict === "NO VERDICT")
            add(assets, "p", check.evidence.split(/ Review:| Inspect the candidate|: ## /)[0], "walk-hold");
          if (check.evidence) literal(more(assets, "Recorded check evidence"), check.evidence);
        }
        effect(assets, seen.published.includes(ref) ? "Myrmia published " + name + "." : "No publication at this step.");
      }
      continue;
    }
// END LINES
    if (writer.id < current.event.id && present) {
      const source = more(inputs, "Draft in this prompt · " + name);
      literal(source, row.drafts[ref], "walk-prompt-draft");
      raw(source, "Staged version", ref);
    }
    if (info.writers.at(-1) === call) {
      effect(assets, "Myrmia staged " + name + " for review. No file delivered yet.");
      literal(more(assets, "Staged text · " + ref), row.drafts[ref], "walk-staged-text");
    }
    if (info.reviews.at(-1) === call) {
      for (const check of info.checks) {
        effect(assets, "Myrmia recorded " + check.verdict + " for " + name + ".");
        if (check.verdict === "NO VERDICT") {
          const reason = check.evidence.split(/ Review:| Inspect the candidate|: ## /)[0];
          add(assets, "p", reason, "walk-hold");
        }
        if (check.evidence) literal(more(assets, "Recorded check evidence"), check.evidence);
      }
      const published = pub?.current && pub.version === study.scores[id].links[ref].version;
      effect(
        assets,
        published ? "Myrmia published " + name + "." : "Myrmia withheld this version.",
      );
    }
  }
}

function recoveryPanel(trace, row, current) {
  const id = pick.value;
  const score = study.scores[id];
  const decision = box(panel, current ? "Review and delivery settings" : "Drafts and checks");
// BEGIN LINES
// BEGIN HANDOFF
  if (study.freeze.study === "writer-handoff") {
    const here = current ? panel.querySelectorAll(".walk-row")[2] : decision;
    const send = current?.event.data;
    if (send?.role.kind === "solve") {
      const binding = trace.events.find(e => e.kind === "writer_handoff" &&
        e.data.role.attempt === send.role.attempt && e.id < current.event.id);
      const status = !binding ? "Original instructions" : binding.data.fallback ?
        "Original instructions · " + binding.data.fallback : "Conditional handoff";
      add(decision, "p", "Writer prompt · " + status, "walk-writer");
    }
    for (const item of score.rejected) {
      if (send && item.call !== send.call) continue;
      add(here, "p", "Rejected write proposal · " + item.path, "walk-rejected");
    }
    if (!send && score.mixed_drafts.length)
      raw(here, "Staged text containing command syntax", score.mixed_drafts);
  } else
// END HANDOFF
  // Commentary on this archived reply, separate from the original controller events and grades.
  if (id === "r9A" && (!current || current.event.data.role.kind === "solve")) {
    const parent = current ? panel.querySelectorAll(".walk-row")[2] : decision;
    add(parent, "p",
      "Reviewer's note · Qwen included a proposed write to fares.md after its note and table. " +
      "Myrmia did not execute it. The original proposal counter missed this mixed reply.",
      "walk-audit");
    if (!current) button(parent, "Inspect the mixed reply", () => move(id, 2));
  }
// END LINES
  const events = trace.events.filter((e) => !current || e.id <= current.interval.at(-1).id);
  const choices = events.filter((e) => e.kind === "requested_files");
  const names = (e) => e?.data.filenames.join(", ") || "No named destination recorded";
  add(decision, "p", "At intake · " + names(choices[0]), "walk-intake");
  add(decision, "p", "Through this step · " + names(choices.at(-1)), "walk-effective");
  if (current) {
    const send = current.event.data;
    const { reasoning_effort, max_tokens } = send.payload;
    const medium = score.medium.includes(send.call);
    stepEffects(trace, row, current, medium);
    const status = current.end?.kind;
    add(
      decision,
      "p",
      "Role · " +
        send.role.kind +
        " · Effort requested · " +
        reasoning_effort +
        " · Token limit · " +
        max_tokens,
      "walk-setting",
    );
    const before = trace.events.filter((e) => e.id < current.event.id);
    const windowEvent = before.findLast((e) => e.kind === "window");
    const allowance = before.findLast((e) => e.kind === "allowance");
    add(decision, "p", "Receipt · " + (status || "Unavailable"), "walk-terminal");
    add(
      decision,
      "p",
      "Last recorded window before send · " +
        (windowEvent?.data.window ?? "Unavailable") +
        " · Last allowance event · " +
        (allowance?.id ?? "Unavailable"),
      "walk-window",
    );
    if (medium) {
      add(decision, "p", "Single-file medium review dispatched", "walk-medium");
      add(
        decision,
        "p",
        "Read-only MYRMIA commands. The checker may read notes but cannot add them. Private reasoning is omitted.",
        "walk-readonly",
      );
    }
    if (status === "malformed")
      add(
        decision,
        "p",
        "Myrmia withheld the malformed reply. Its text and proposed actions are unavailable.",
      );
    if (status === "not_sent")
      add(decision, "p", "Canceled before dispatch. The model never received this request.");
    if (current.task)
      add(
        decision,
        "p",
        "Assigned reply · " + (current.task.reply_name || "No direct reply name"),
        "walk-assigned",
      );
// BEGIN LINES
    if (study.freeze.frames) {
// BEGIN HANDOFF
      if (medium && study.freeze.study === "writer-handoff")
        add(decision, "p", "Review prompt · Original", "walk-format");
      else
// END HANDOFF
      if (medium)
        add(decision, "p", "Dispatched review format · " + study.freeze.frames[id.at(-1)], "walk-format");
      for (const {kind,data} of current.interval) {
        if (kind==="draft")
          add(decision, "p", "Proposed subtasks · " + data.fields.subtasks.length + ". No separate planner rationale recorded.");
        if (kind==="allocation")
          add(decision, "p", (data.manual ? "Controller confirmation" : "Allocation") +
            " · " + data.available_calls + " calls available · Options by number of subtasks · " +
            data.options.map(v=>v.parts).join(", ") + " · Selected · " + data.selected);
      }
      if (send.role.kind==="repair" && !study.timeline[id][send.call].writes.length)
        add(decision, "p", "No revised file recorded at this step.");
    } else
// END LINES
    if (send.role.kind === "draft")
      add(
        decision,
        "p",
        "Qwen proposed no subtasks and gave no separate reason. Myrmia priced only the direct option. The second allocation record marks Myrmia’s own confirmation as manual. No operator intervened.",
      );
    return;
  }
  add(
    decision,
    "p",
    score.medium.length +
      " single-file medium calls · " +
      Object.keys(row.drafts).length +
      " staged files across all versions",
  );
  add(
    decision,
    "p",
    "Rechecked after closing the Client and in a separate process. Only published files appear under downloads.",
  );
  const sends = trace.events.filter((e) => e.kind === "send");
// BEGIN LINES
  if (study.freeze.frames) {
    for (const [index, e] of sends.entries()) {
      const {call, role} = e.data;
      if (role.kind === "repair" && !study.timeline[id][call].writes.length)
        button(decision, "Repair without a new draft · step " + (index+2), () => move(id,index+1));
    }
  }
// END LINES
  for (const [ref, body] of Object.entries(row.drafts)) {
    const info = study.versions[id][ref];
    const { version } = score.links[ref];
    const pub = trace.result_manifest?.publication;
    const published = pub?.current && pub.version === version;
    const detail = more(decision, (published ? "Published · " : "Internal · ") + ref);
    literal(detail, body, "walk-draft-body");
// BEGIN LINES
    if (!info.reviews.length) add(detail, "p", "No review send recorded.");
    if (!info.checks.length) add(detail, "p", "No check result recorded.");
// END LINES
    for (const check of info.checks)
      add(
        detail,
        "p",
        "Myrmia check · " + check.verdict + " · " + (check.evidence || "No evidence recorded"),
      );
    info.votes.forEach((vote, i) =>
      add(
        detail,
        "p",
        "Draft reader " +
          (i + 1) +
          (vote.content ? " · Accepted · " : " · Declined · ") +
          vote.reason,
        "walk-vote",
      ),
    );
    if (!info.votes.length) add(detail, "p", "No independent text grade for child work.");
    const bar = add(detail, "div", null, "row");
    for (const [label, ids] of [
      ["Writer", info.writers],
      ["Review", info.reviews],
    ])
      for (const call of ids) {
        const index = sends.findIndex((e) => e.data.call === call);
        const terminal = trace.events.find(
          (e) => ["receive", "malformed", "not_sent"].includes(e.kind) && e.data.call === call,
        );
        const status = terminal?.kind === "receive" ? "" : " · " + (terminal?.kind || "Unknown");
        button(
          bar,
          label + status + " · step " + (index + 2),
          () => move(id, index + 1),
          "walk-open-call",
        );
      }
    raw(detail, "Related sends, write receipts and checks", info);
  }
  if (row.first.detail) literal(decision, row.first.detail);
}
