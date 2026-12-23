const arms = { A: "Default Myrmia", B: "Revised guidance", D: "Direct Qwen" };
const keys = Object.keys(records);
const titleOf = (key) =>
  "Paper " + (Number(key.split("-")[0]) + 1) + " · " + arms[records[key].arm] + " · " + key;

function messages(input, send, direct, guides) {
  const slot = field(input, "Prompt", "", "input");
  const sequence = add(slot, "div", null, "sequence");
  const transcript = details(
    slot,
    "Exact prompt · " +
      send.payload.messages.length +
      (send.payload.messages.length === 1 ? " message" : " messages"),
  );
  transcript.className = "transcript";
  transcript.open = showPrompt;
  transcript.ontoggle = () => {
    if (transcript.isConnected) showPrompt = transcript.open;
  };
  send.payload.messages.forEach((m, i) => {
    const label = i + 1 + " · " + m.role;
    add(sequence, "span", label);
    add(transcript, "strong", label);
    literal(transcript, m.content, "message prompt");
  });
  const tools = field(input, "Function tools", "None in this request.", "input");
  if (send.payload.tools?.length) {
    tools.textContent = "";
    raw(tools, "Available definitions", send.payload.tools);
  }
  const last = send.payload.messages.at(-1).content.split("\n").at(-1);
  const limited =
    !direct &&
    /No spare calls\.|Finish now\. Final call\. No more tools\.|Finish now without another request|Do not send another command/.test(last);
  const commands = field(
    input,
    "Text commands",
    direct
      ? "No Myrmia tools."
      : limited
        ? "The last instruction says to finish without another request."
        : guides.length
          ? "The prompt contains command guidance. See Changes for any operations that ran."
          : "No recognized workspace instructions.",
    "input",
  );
  if (guides.length) raw(commands, "Instructions and examples in the prompt", guides);
  if (limited) raw(commands, "Last instruction", last);
}

function evidence(id, left, d, i, body) {
  const step = d.steps[i],
    link = d.flow[i];
  const target = field(left, "Files and prior results", "", "input");
  add(
    target,
    "small",
    "Byte positions start at zero and include both ends. Raw records retain their original numbering.",
  );
  const bytes = new TextEncoder().encode(body);
  function span(start, end, message) {
    const label = "paper.txt · bytes " + start + " to " + (end - 1) + " · message " + message;
    literal(
      details(target, label),
      new TextDecoder().decode(bytes.slice(start, end)),
      "file range",
    );
  }
  if (link.passage?.message) span(link.passage.start, link.passage.end, link.passage.message);
  for (const [, start, end, , message] of step.ranges) span(start, end, message);
  if (link.ranked.length) {
    const list = details(target, "Source excerpts · " + link.ranked.length);
    for (const part of link.ranked) {
      add(
        list,
        "b",
        "Message " +
          part.message +
          " · printed line " +
          part.line +
          (part.range
            ? " · unique byte match [" + part.range[0] + ", " + (part.range[1] - 1) + "]"
            : " · no unique byte match"),
      );
      literal(list, part.text, "file excerpt");
    }
  }
  for (const child of link.children) {
    const source = d.steps.findIndex((_, n) => group(d, n)[0].data.call === child.call);
    const label = link.node ? "Child summary" : "Merged summary";
    if (!child.message) {
      add(target, "p", label + " · transfer unverified");
      continue;
    }
    const summary = details(
      target,
      label + " from call " + (source + 1) + " · message " + child.message,
    );
    btn(summary, "Go to call " + (source + 1), () => move(id, source + 1));
    literal(summary, d.drafts[child.path], "prompt linked-summary");
  }
  if (step.review_of) {
    const draft = details(target, "Draft from call " + step.review_of);
    btn(draft, "Go to writer", () => move(id, step.review_of));
    literal(draft, named(group(d, step.review_of - 1), "receive")[0].content, "prompt draft");
  }
  if (step.lookup)
    add(target, "p", "Lookup from call " + step.lookup + " · the prompt reports no match.");
  if (step.repeats)
    btn(target, "Earlier reply · call " + step.repeats, () => move(id, step.repeats));
  if (step.local_failure)
    btn(target, "Failed local check · call " + step.local_failure, () =>
      move(id, step.local_failure),
    );
  if (target.childElementCount === 1)
    add(
      target,
      "p",
      "No paper passage or prior summary matched. Check the inventory in the exact prompt.",
    );
  if (step.title === "Planner")
    add(
      target,
      "small",
      "The planner received the file inventory. A listed file may have only a sample in the prompt.",
    );
}

function showCall(id, row, i) {
  const d = row.data,
    direct = row.arm === "D";
  const part = direct ? [] : group(d, i);
  const send = direct ? { payload: d.record.payload, call: "No Myrmia call ID" } : part[0].data;
  const reply = direct
    ? {
        content: d.record.content,
        tools: d.record.tools,
        finish: d.record.finish,
        usage: d.record.usage,
        model: d.reported_model,
      }
    : named(part, "receive")[0];
  const s = direct ? null : d.steps[i];
  const node = direct
    ? "Direct request · no Myrmia node"
    : s.title + (send.role.task ? " · " + send.role.task : " · before task assignment");
  const { input, effects, evidence: log } = callView(send, reply, node);
  if (!reply.content && !reply.tools?.length)
    panel.querySelector(".reply p").textContent = reply.withheld
      ? "Myrmia withheld this reply."
      : "No response text or tool requests recorded.";
  const identity = panel.querySelector(".identity");
  if (send.role?.attempt) field(identity, "Attempt", send.role.attempt, "model");
  field(
    identity,
    direct ? "Service context" : "Context",
    (direct ? records[id].context : s.context.window) + " tokens",
    "model",
  );
  messages(input, send, direct, s?.guides || []);
  if (direct) {
    field(
      input,
      "File access",
      "Full paper inline after the instructions in the single user message. No attachment.",
      "input",
    );
    effects.querySelector("p").textContent = "Qwen replied directly to the benchmark client.";
    field(effects, "Shared storage", "No Myrmia workspace.");
    field(effects, "Other nodes", "None.");
    field(effects, "Artifacts", "No published file.");
    field(effects, "Records", "The observer saved one request, response and usage record.");
    field(effects, "Elapsed time", d.seconds.toFixed(3) + " s for the direct call.");
    return;
  }
  evidence(id, input, d, i, row.source.inputs["paper.txt"]);
  const windowBox = field(
    input,
    "Time allowance",
    s.allowance.seconds.toFixed(3) +
      " s assigned · " +
      send.timeout_s.toFixed(3) +
      " s left at send",
    "input",
  );
  if (s.allowance.section_extra_s)
    add(
      windowBox,
      "p",
      "Includes " + s.allowance.section_extra_s.toFixed(3) + " s extra for this reader.",
    );
  raw(windowBox, "Recorded allocation", s.allowance);
  const b = send.balance;
  field(
    input,
    "Calls at send",
    b.uncommitted +
      " uncommitted · " +
      (b.held ?? "unreported") +
      " held" +
      (b.required == null ? "" : " · " + b.required + " required · " + b.optional + " optional"),
    "input",
  );
  raw(log, "Balance at send", b);
  raw(log, "Context record", s.context);
  const allocations = named(part, "allocation");
  if (allocations.length) {
    const last = allocations.at(-1);
    const route = last.options.find((o) => o.parts === last.selected);
    const choice = field(
      effects,
      "Allocation",
      route
        ? last.available_calls +
            " calls available · " +
            route.minimum +
            " minimum · " +
            route.reader_schedule +
            " reading schedule · " +
            route.parts +
            " additional task branches"
        : "No route selected.",
    );
    raw(choice, "Allocation decisions in order", allocations);
  }
  const operations = named(part, "workspace");
  for (const [name, lines] of Object.entries(s.changes)) {
    const slot = field(effects, name === "Nodes" ? "Node changes" : name, "");
    if (!lines.length)
      slot.textContent =
        name === "Records"
          ? "See submission records below for the request, service and response."
          : "None recorded in this interval.";
    for (const line of lines) add(slot, "p", line);
    if (name === "Shared storage")
      for (const operation of operations) raw(slot, "Workspace command and result", operation);
  }
  field(
    effects,
    "Service",
    s.service.elapsed_s.toFixed(3) + " s · " + s.service.turn + " timing category",
  );
  if (s.service.turn === "incomplete")
    add(
      effects,
      "small",
      "A reply was recorded. The timing sample did not count as a completed answer.",
    );
  raw(effects, "Submission records in order", part);
  raw(
    effects,
    "Run records in this interval",
    d.trace.run_events.filter((e) => s.controller.includes(e.id)),
  );
}

function finish(id, row) {
  const d = row.data,
    direct = row.arm === "D";
  const result = box(panel, "What the caller received", "intro");
  const body = direct ? d.record.content : d.returned;
  if (body != null) {
    add(result, "p", "Recorded response · the download name is supplied by this reader.");
    files(result, { [id + "-reply.txt"]: body }, true);
  } else field(result, "Caller error", d.error || "No text returned.");
  if (!direct) {
    field(result, "Run status", d.trace.run?.status || "No run");
    if (d.trace.run?.error) literal(result, d.trace.run.error, "prompt");
    field(result, "Published to caller", d.delivered.length + " results");
    field(
      result,
      "Remaining calls",
      d.trace.balance.uncommitted + " free · " + d.trace.balance.held + " held",
    );
    raw(result, "Saved drafts and summaries", d.drafts);
    if (d.cancelled.length)
      raw(result, "Cancelled before dispatch · excluded from calls", d.cancelled);
    raw(result, "Full trace", d.trace);
  }
  const totals = box(panel, "Recorded costs and scoring", "intro");
  field(totals, "Calls", d.calls + " · " + d.seconds.toFixed(3) + " s elapsed");
  field(
    totals,
    "Tokens",
    d.input +
      " input · " +
      d.generated +
      " generated · " +
      (d.cached ?? "unknown") +
      " cached input · reasoning " +
      (d.reasoning ?? "unreported"),
  );
  field(totals, "Provider charge", "$" + d.usd);
  field(
    totals,
    "Evaluation",
    row.score.malformed
      ? "Malformed prediction. No formatting repair."
      : row.score.full.missing
        ? "Missing prediction."
        : "Scored on the returned text. See the report for independent support checks.",
  );
  raw(totals, "Native scores and automatic checks", row.score);
}

function render() {
  if (!keys.length) {
    box(panel, "No recorded assignments", "intro");
    return;
  }
  const [key, index] = location.hash.slice(1).split("/");
  const id = keys.includes(key) ? key : keys[0];
  if (records[id].status) {
    startStep(id, 0, ["Assignment status"], () => "");
    field(panel, "Coverage", records[id].status);
    nav.replaceChildren();
    return;
  }
  const row = records[id],
    d = row.data,
    last = d.calls + 1;
  const n = key === id && /^\d+$/.test(index) && Number(index) <= last ? Number(index) : 0;
  const labels = [
    "Original request",
    ...(row.arm === "D" ? ["Direct Qwen"] : d.steps.map((s) => s.title)),
    "Caller outcome",
  ];
  const title = (j) => (j > 0 && j < last ? labels[j] + " · Call " + j : labels[j]);
  startStep(
    id,
    n,
    labels.map((_, j) => title(j)),
    title,
  );
  document.querySelectorAll(".rail span").forEach((v, j) => {
    v.textContent = j > 0 && j < last ? j : "·";
    step.options[j].text = title(j);
  });
  document.querySelector("#meter").textContent =
    n > 0 && n < last ? "Call " + n + " of " + d.calls : d.calls + " calls";
  if (!n) {
    if (row.arm === "D") {
      const intro = box(panel, "Benchmark question and format", "intro");
      literal(intro, row.source.prompt, "goal");
      add(intro, "p", "One direct request. The paper follows inline. No planner or checker.");
      literal(details(intro, "Full paper"), row.source.inputs["paper.txt"], "file");
      raw(intro, "Exact user message including the paper", d.record.payload.messages[0]);
    } else request(d, row.source);
    const switcher = box(panel, "Same question", "intro");
    for (const other of keys.filter((k) => k !== id && k.split("-")[0] === id.split("-")[0]))
      btn(switcher, titleOf(other), () => move(other, 0));
  } else if (n === last) finish(id, row);
  else showCall(id, row, n - 1);
  document.querySelector("footer").textContent =
    "Private · QASPER training · Observed calls in order. A saved draft is not a delivered answer.";
}
for (const key of keys) example.add(new Option(titleOf(key), key));
example.onchange = () => move(example.value, 0);
step.onchange = () => move(example.value, step.value);
window.addEventListener("hashchange", render);
render();
