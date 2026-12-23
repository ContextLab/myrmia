const row = records.row;
const study = records.scores;
const sourceCase = records.source;
const id = "0-A";
const assignees = { A: "Myrmia · original", B: "Myrmia · revised", D: "Direct Qwen" };
const last = row.steps.length + 1;
const labels = ["Original request", ...row.steps.map((_, i) => callName(row, i)), "Caller error"];
labels[6] = nodeName(task(row, 5), row.flow[5]) + " · Local check failed";
labels[8] = nodeName(task(row, 7), row.flow[7]) + " · List request saved as text";
labels[10] = nodeName(task(row, 9), row.flow[9]) + " · No verdict";
function selection() {
  const navCard = box(panel, "Study coverage", "intro");
  add(
    navCard,
    "p",
    "The study stopped during the second assignment. Only 0-A has a complete record. There is no paired result.",
  );
  const list = details(navCard, "All 18 assignments in scheduled order");
  for (const [index, paper] of study.rows.entries()) {
    for (const arm of paper.item.order) {
      const name = index + "-" + arm;
      const state = paper[arm].status;
      field(
        list,
        name + " · " + assignees[arm],
        state === "quarantined"
          ? "Stopped with one uncertain call. No replay or score."
          : state === "observed"
            ? "Closed · this walkthrough"
            : "Never started",
      );
    }
  }
}
function outcome() {
  const t = row.trace;
  const result = box(panel, "What the user received", "intro");
  field(result, "Python result", row.error);
  field(result, "Saved run error", t.run.error);
  field(result, "Publication", "No answer or download. The drafts below are intermediate records.");
  for (const [path, text] of Object.entries(row.drafts)) raw(result, "Draft · " + path, text);
  const budget = box(panel, "Calls and outcome", "intro");
  field(
    budget,
    "Calls",
    t.balance.dispatched +
      " spent · " +
      t.balance.held +
      " held · " +
      t.balance.uncommitted +
      " left",
  );
  field(
    budget,
    "Usage",
    row.input +
      " input · " +
      row.generated +
      " generated · reasoning count unavailable · $0 provider charge",
  );
  field(budget, "Caller time", row.seconds.toFixed(2) + " seconds");
  field(
    budget,
    "Evaluation",
    "Missing prediction. Answer and evidence scores are zero. No answer qualified for blind grading.",
  );
  const audit = details(budget, "Observer note · why the transfer check was insufficient");
  add(
    audit,
    "p",
    "The automated check matched the transferred text and found no bare command flag. On inspection, the merge contained only a list command under a heading. It fails the study’s rule for a clean summary.",
  );
  raw(budget, "Submission trace", t);
  raw(budget, "Usage by call", row.usage);
  raw(budget, "Assignment and native scores", study.rows[0]);
  selection();
}
function render() {
  const [key, index] = location.hash.slice(1).split("/");
  const n = key === id && /^\d+$/.test(index) && Number(index) <= last ? Number(index) : 0;
  const next = (j) =>
    j === last ? "Caller outcome" : nodeName(task(row, j - 1), row.flow[j - 1]) + " · Call " + j;
  startStep(id, n, labels, next);
  const badges = document.querySelectorAll(".rail span");
  for (let i = 0; i < labels.length; i++) {
    const call = i > 0 && i < last;
    badges[i].textContent = call ? i : "·";
    step.options[i].text = i > n ? next(i) : call ? "Call " + i + " · " + labels[i] : labels[i];
  }
  document.querySelector("#meter").textContent =
    n > 0 && n < last ? "Call " + n + " of " + (last - 1) : last - 1 + " calls";
  if (!n) {
    request(row, sourceCase);
    const intro = panel.querySelector(".intro");
    field(
      intro,
      "Benchmark framing",
      "The original question is followed by the required JSON format. The study supplied paper.txt separately.",
    );
  } else if (n === last) outcome();
  else {
    info(id, row, n - 1, sourceCase);
    field(panel.querySelector(".identity"), "Context", row.windows[n - 1] + " tokens", "model");
    const events = group(row, n - 1);
    const first = panel.querySelector(".flow section");
    if (n === 10)
      btn(first.querySelector(".draft").parentElement, "Back to writer · Call 9", () =>
        move(id, 9),
      );
    if (n === 7) {
      const origin = "Myrmia repair instructions after a local check";
      first.querySelector(".source").textContent = origin;
      first.querySelector(".sequence span").lastChild.textContent = " · " + origin;
    }
    if (n >= 9) {
      const slot = Array.from(first.querySelectorAll(".input")).find(
        (el) => el.firstChild.textContent === "Text commands",
      ).lastElementChild;
      slot.textContent =
        "List files, read a file, read notes, share a note" +
        (n === 9
          ? ", ask the user, request permission, request a revised brief, search documents."
          : ".");
      const commands = events[0].data.payload.messages
        .flatMap((m) => m.content.split("\n"))
        .filter((l) => l.includes("MYRMIA {") || l.includes("LOOKUP {"));
      raw(slot, "Command instructions", commands);
    }
    field(panel.querySelector(".flow section:last-child"), "Operations executed", "None recorded.");
    const allowance = row.trace.events
      .slice(0, row.steps[n - 1].span[0])
      .filter((e) => e.kind === "allowance")
      .at(-1);
    if (allowance) {
      const slot = field(
        panel.querySelector(".flow section"),
        "Time limit",
        events[0].data.timeout_s.toFixed(3) + " seconds at send",
        "input",
      );
      raw(slot, "Recorded time allocation", allowance.data);
    }
  }
  document.querySelector("footer").textContent =
    "Private · QASPER training · Observed order. Linked summaries show verified transfers.";
}
example.add(new Option("0-A · Original Myrmia", id));
example.disabled = true;
step.onchange = () => move(id, step.value);
window.addEventListener("hashchange", render);
render();
