// The board renderer reads the recorded events, with no connection to a worker.
const study = JSON.parse(document.querySelector("#study").textContent);
const pick = document.querySelector("#cases"), steps = document.querySelector("#steps");
const panel = document.querySelector("article"), order = study.freeze.order;
function move(id, n) {
  const tag = "#" + id + "/" + n;
  if (location.hash === tag) render();
  else location.hash = tag;
}
function jump(row, name, element) {
  if (!element) return;
  button(row, name, () => {
    if (element.tagName === "DETAILS") element.open = true;
    element.tabIndex = -1;
    element.focus({ preventScroll: true });
    element.scrollIntoView({ block: "start" });
  });
}
function callTitle(step) {
  const messages = step.event.data.payload.messages;
  if (messages.at(-1).role === "tool") return "Read the tool results";
  if (messages.some(m => m.role === "assistant"))
    return step.event.data.role.kind === "verify" ? "Continue review after feedback" : "Continue after feedback";
  return roleTitle(step);
}
function render() {
  const [key_, num] = location.hash.slice(1).split("/");
  const id = order.includes(key_) ? key_ : order[0];
  const row = study.records[id], trace = row.trace;
  const history = historyFor(trace), last = history.steps.length + 1;
  const n = /^\d+$/.test(num) && Number(num) <= last ? Number(num) : 0;
  const titles = ["Original request", ...history.steps.map(callTitle), "Outcome"];
  const current = history.steps[n - 1];
  pick.value = id;
  steps.replaceChildren();
  panel.replaceChildren();
  const meter = document.querySelector(".progress");
  meter.replaceChildren();
  titles.forEach((t, j) => {
    steps.add(new Option(j + 1 + " · " + t, j));
    add(meter, "div", null, j <= n ? "done" : "");
  });
  steps.selectedIndex = n;
  function nav(parent) {
    const bar = add(parent, "nav");
    button(bar, "← Back", () => move(id, n - 1)).disabled = n === 0;
    button(bar, n === last ? "Start again" : "Next · " + titles[n + 1] + " →",
      () => move(id, n === last ? 0 : n + 1), "primary");
  }
  const top = add(panel, "div", null, "top");
  add(top, "span", id + " / Step " + (n + 1) + " of " + (last + 1), "cap");
  nav(top);
  const heading = add(panel, "h1", titles[n]);
  heading.id = "title";
  if (!n) {
    start(panel, trace, history);
    add(panel, "p", "One ordinary Client submission with experimental child preflight enabled. No operator supplied a plan or answered a question.", "hint");
  } else if (current) {
    const shortcuts = add(panel, "div", null, "row");
    callView(panel, current, trace);
    const tools = panel.querySelector(".walk-tools");
    if (tools) tools.closest("details").open = true;
    const reply = panel.querySelector(".walk-reply");
    if (reply && !reply.textContent) {
      reply.hidden = true;
      reply.before(add(document.createDocumentFragment(), "p", "No text. The response contains tool calls."));
    }
    const inputsBox = panel.querySelector(".walk-grid .walk-box");
    const toolInfo = current.event.data.payload.tools || [];
    const info = add(inputsBox, "p", "No attachments. Native tools · " +
      (toolInfo.map(t => t.function.name).join(", ") || "none"));
    inputsBox.firstChild.after(info);
    const allowances = trace.events.filter(e => e.kind === "allowance" && e.id < current.event.id);
    const price = allowances.at(-1);
    if (price) raw(panel,"Allowance recorded before this call",price);
    const elapsed = current.linked.find(e => e.kind === "service");
    if (elapsed) raw(panel, "Service and queue timing", elapsed);
    for (const e of current.linked.filter(e => e.kind === "tool_result" && e.data.write))
      add(panel, "p", "Write receipt · " + e.data.write.path + " · " +
        e.data.write.size + " bytes. See the outcome for publication.", "note");
    jump(shortcuts, "Exact prompt", panel.querySelector(".walk-message")?.closest("details"));
    jump(shortcuts, "Model response", panel.querySelector(".walk-grid .walk-box:last-child"));
    jump(shortcuts, "What changed", panel.querySelector(".walk-row")?.parentElement);
    if (current.event.data.role.kind === "draft") {
      const group = box(panel, "How Myrmia assigned the work");
      for (const {kind, data} of current.interval) {
        if (kind === "child_preflight") {
          add(group, "p", data.reason, "note");
          raw(group, "Harness decision and proposed replacement fields", data);
        }
        if (kind === "draft") raw(group, "Parsed planner fields", data);
        if (kind === "assignment") raw(group, "Accepted assignment", data);
        if (kind === "allocation") raw(group, "Options, price and decision", data);
        if (kind === "discarded_plan") raw(group, "Why the split was dropped", data);
        if (kind === "error") literal(group, data.message);
      }
      add(group, "p", "Recorded children at the snapshot · " + trace.tasks.filter(t => t.parent_id).length);
    }
  } else {
    outcome(panel, trace);
    const recovered = box(panel, "After reopening Myrmia");
    if (!Object.keys(row.files).length) add(recovered, "p", "No published file was available.");
    for (const [name, body] of Object.entries(row.files)) {
      add(recovered, "h2", name);
      literal(recovered, body, "walk-result");
      button(recovered, "Download " + name, () => save(name, body, "text/plain"));
    }
    const verdict = study.scores[id];
    const grade = box(panel, "Independent evaluation");
    add(grade, "p", verdict.passed ? "Full credit" : "No full credit", "note");
    verdict.votes.forEach((vote, i) => add(grade, "p", "Reviewer " + (i + 1) + " · " + vote.reason));
    raw(grade, "Scores and evidence", verdict);
    raw(grade, "Usage and call charges", row.usage);
  }
  if (n < last) {
    const next = box(panel, "What happened next");
    const following = history.steps[n];
    if (following) {
      const messages = following.event.data.payload.messages;
      const feedback = messages.some(m => m.role === "assistant");
      add(next, "p", "Recorded call " + (n + 1) + " of " + history.steps.length + " · " + titles[n + 1]);
      if (feedback) raw(next, "Feedback or tool results in that call", messages.slice(messages.findLastIndex(m => m.role === "assistant") + 1));
    } else add(next, "p", "No more calls. Inspect the saved outcome, downloads and independent grades.");
  }
  nav(panel);
  panel.focus({ preventScroll: true });
  window.scrollTo(0, 0);
}
for (const item of study.cases)
  pick.add(new Option(item.id + " · " + item.prompt.slice(0, 60), item.id));
pick.onchange = () => move(pick.value, 0);
steps.onchange = () => move(pick.value, steps.selectedIndex);
function save(name, value, type) {
  const url = URL.createObjectURL(new Blob([value], {type}));
  const link = document.createElement("a");
  link.download = name;
  link.href = url;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
document.querySelector("#save").onclick = () =>
  save("child-assignment.json", JSON.stringify(study, null, 2), "application/json");
window.onhashchange = render;
render();
