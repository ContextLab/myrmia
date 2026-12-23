// Isolated readings. The second model request never includes the first answer.
const { record, cases } = records;
const order = record.freeze.order;
const topics = [
  "Saturday shifts",
  "Welcome for Kim",
  "Gate checklist",
  "Recruitment",
  "Lightning notice",
  "Seed table",
  "Tomato team",
  "Coverage",
  "Closing sign",
  "Friday check-in",
  "Pending reply",
  "Two audiences",
  "Original schedule",
  "Shift table",
  "Message for Bea",
  "Format choice",
  "Printed copies",
  "Eli's spot",
  "Handout name",
  "Reminder",
  "Handout",
  "Departures",
  "Path crew",
  "Path coverage",
  "Weather update",
  "Malik's experience",
];
const idFor = (i) => String(i + 1).padStart(2, "0");
const callName = (call) =>
  call + (call.endsWith("A") ? " · Prose reading" : " · Structured reading");
const explain = "Diagnostic only · No public Myrmia submission or worker node.";
const time = (seconds) => seconds.toFixed(2) + " s";
const yes = (v) => (v ? "Yes" : "No");
function opening(goal, sent) {
  const request = box(panel, "User prompt");
  literal(request, goal, "goal");
  add(request, "p", explain);
  add(
    request,
    "p",
    sent
      ? "Incomplete study · No grades. The driver stopped on call 32 of 52."
      : "No send recorded · The study driver stopped before this request.",
  );
  if (sent)
    add(
      request,
      "p",
      "The study sends this request twice in separate calls. Only the instructions and response format change. Neither call sees the other answer.",
    );
  const card = box(panel, "Original attachments");
  add(
    card,
    "p",
    sent
      ? "The model gets filenames and byte counts only. Open the original text here for comparison."
      : "Study inputs only. This driver recorded no call for this request.",
  );
  for (const [name, text] of Object.entries(cases.files)) {
    literal(details(card, name + " · original text"), text, "file");
  }
}
function reading(call, goal) {
  const position = order.indexOf(call);
  const payload = record.freeze.calls[call];
  const received = record.replies[call];
  const send = { call, payload, role: { kind: "draft" } };
  // The common reader uses content for display. The expandable record keeps
  // the exact exported keys and values.
  const reply = Object.defineProperty({ ...received }, "content", { value: received.reply });
  const view = callView(
    send,
    reply,
    "No node · isolated call " + (position + 1) + " of " + order.length,
  );
  const { input, evidence, effects } = view;
  const inventory = JSON.parse(payload.messages[1].content).inventory;
  const names = promptView(input, { prompt: goal }, send);
  const origins = input.querySelectorAll(".sequence span, .transcript .source");
  const senders = ["Study instructions", "Original request with input inventory"];
  origins.forEach((origin, i) => {
    if (i < 2) origin.lastChild.textContent = " · " + senders[i];
    else origin.textContent = senders[i - 2];
  });
  names.textContent =
    Object.entries(inventory)
      .map(([name, size]) => name + " (" + size + " bytes)")
      .join(" · ") + ". Names and sizes only.";
  field(input, "Workspace", "No access to file contents, shared notes or other answers.", "input");
  field(input, "Driver", "Study driver · one local inference request.", "input");
  literal(details(evidence, "Original request"), goal, "prompt");
  if (payload.response_format) raw(input, "Required JSON format", payload.response_format);
  field(
    input,
    "Settings",
    "Temperature " +
      payload.temperature +
      " · output limit " +
      payload.max_tokens +
      " · reasoning effort " +
      payload.reasoning_effort,
    "input",
  );
  const answer = panel.querySelector(".reply");
  if (received.withheld) {
    answer.querySelector("p").textContent =
      "Reply withheld in full. The driver detected an inline reasoning marker and stopped the study. The service had reported a normal finish.";
  }
  answer.querySelector("summary").textContent = "Exported response record";
  field(answer, "Service finish", received.finish);
  if (received.withheld) {
    field(answer, "Transport", "HTTP 200 · The service returned a response.");
    field(
      answer,
      "Study checks",
      "No post-call snapshot or original response digest. The batch has no postflight check or completion seal.",
    );
  }
  effects.querySelector("p").textContent = explain;
  field(effects, "Shared storage", "No access or writes.");
  field(effects, "Other nodes", "None created or updated. The calls are independent.");
  field(effects, "Artifacts", "No work product created, staged or published.");
  field(
    effects,
    "Records",
    received.withheld
      ? "Stop recorded. The private response is excluded from this report. No further calls recorded by this driver."
      : "The study logged the request, reply and usage for " +
          call +
          ". No operation was executed.",
  );
  field(
    effects,
    "Timing",
    time(received.elapsed) +
      " for the response · " +
      (received.reading === null
        ? "full reading time unavailable"
        : time(received.reading) + " including admission and checks."),
  );
  const u = received.usage;
  field(
    effects,
    "Usage",
    u.prompt_tokens +
      " input · " +
      u.completion_tokens +
      " completion · reasoning tokens " +
      (received.reasoning?.reported ?? "unreported"),
  );
}
function outcome(i, sent) {
  const stopped = i === 15;
  const card = box(panel, sent ? "Recorded outcome" : "Not attempted");
  add(
    card,
    "p",
    !sent
      ? "The driver stopped at request 16. It recorded no call or reply for this request."
      : stopped
        ? "16A returned a marked reply. Nothing from that answer was used. The driver did not retry it."
        : "Two independent replies passed the transport checks. Neither was graded or used to perform the task.",
  );
  field(
    card,
    "Driver records",
    "32 of 52 calls sent · 31 replies available · 1 withheld · 20 with no recorded send",
  );
  field(card, "Result", "No comparison score and no work product.");
  if (i < 15) btn(card, "Next request · " + topics[i + 1], () => move(idFor(i + 1), 0), "primary");
  if (i !== 15) btn(card, "Inspect the stop · 16A", () => move("16", 2));
}
function render() {
  const [hash, pos] = location.hash.slice(1).split("/");
  const i = Math.max(
    0,
    topics.findIndex((_, index) => hash === idFor(index)),
  );
  const calls = order.slice(2 * i, 2 * i + 2).filter((call) => Object.hasOwn(record.replies, call));
  const sent = calls.length > 0;
  const labels = [
    "Original request",
    ...calls.map(callName),
    sent ? "Recorded outcome" : "Not attempted",
  ];
  const n = /^[0-3]$/.test(pos) && Number(pos) < labels.length ? Number(pos) : 0;
  startStep(idFor(i), n, labels, (j) => labels[j]);
  const goal = cases.requests[i].goal;
  if (n === 0) opening(goal, sent);
  else if (n === labels.length - 1) outcome(i, sent);
  else reading(calls[n - 1], goal);
  document.querySelector("footer").textContent = explain + " Incomplete study · No scores.";
}
topics.forEach((name, i) =>
  example.add(
    new Option(idFor(i) + " · " + name + (i >= 16 ? " · No send recorded" : ""), idFor(i)),
  ),
);
example.onchange = () => move(example.value, 0);
step.onchange = () => move(example.value, step.value);
window.addEventListener("hashchange", render);
render();
