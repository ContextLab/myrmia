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
  field(out, "Requested name", c.target || "No output requested from the missing input");
  if (Object.keys(row.files).length)
    files(
      out,
      Object.fromEntries(Object.entries(row.files).map(([k, v]) => [k.split("/").at(-1), v])),
      true,
    );
  else field(out, "Publication", "None. No download.");
  for (const [path, body] of Object.entries(row.drafts)) raw(out, "Draft · " + path, body);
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
      (b.uncommitted == null ? "no limit recorded" : b.uncommitted + " remaining"),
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
  field(stats, "Caller time", row.seconds == null ? "Unavailable" : row.seconds.toFixed(2) + " s");
  field(stats, "Assessment", row.passed ? "Passed" : "Did not pass");
  raw(stats, "Independent grades", row.votes);
  raw(stats, "Recovery checks and evidence", row.recovery);
  raw(stats, "Setup, original interface and commands", row.entry);
  raw(stats, "Study settings and input hashes", records.meta);
  raw(stats, "Complete public submission trace", t);
  if (row.comment) field(stats, "Observer note", row.comment);
  const alt = (id[0] === "A" ? "B" : "A") + id[1];
  const options = add(panel, "div", null, "choices");
  if (records.rows[alt]) btn(options, "Other operator · same request", () => move(alt, 0));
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
  const upcoming = (j) =>
    j === labels.length - 1
      ? labels[j]
      : nodeName(task(row, j - 1), row.flow?.[j - 1]) + " · Call " + j;
  startStep(id, n, labels, upcoming);
  // The request and outcome bookend the numbered calls. Keep the visible
  // numbers aligned with the deep links, including on the mobile selector.
  const count = row.steps.length;
  const badges = document.querySelectorAll(".rail button span");
  for (let i = 0; i < labels.length; i++) {
    const call = i > 0 && i <= count;
    badges[i].textContent = call ? i : "·";
    step.options[i].text = !call
      ? labels[i]
      : i > n
        ? upcoming(i)
        : "Call " + i + " · " + labels[i];
  }
  document.querySelector("#meter").textContent =
    n > 0 && n <= count ? "Call " + n + " of " + count : count + (count === 1 ? " call" : " calls");
  if (n === 0) request(row, c);
  else if (n === labels.length - 1) outcome(row, c, id);
  else info(id, row, n - 1, c);
  document.querySelector("footer").textContent =
    "Recorded first attempt · " +
    row.label +
    " · Operator B is a fresh agent. Observer notes were added after settlement.";
}
for (const [id, row] of Object.entries(records.rows))
  example.add(new Option(id + " · " + row.label, id));
example.onchange = () => move(example.value, 0);
step.onchange = () => move(example.value, step.value);
window.addEventListener("hashchange", render);
render();
