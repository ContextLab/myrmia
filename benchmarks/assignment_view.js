// The board renderer reads the recorded events, with no connection to a worker.
const study = JSON.parse(document.querySelector("#study").textContent);
const pick = document.querySelector("#cases"),
  steps = document.querySelector("#steps");
const panel = document.querySelector("article"),
  order = study.freeze.order;
const paired = Boolean(study.comparison);
const permission = study.freeze.study === "permission";
function setting(key) {
// BEGIN REOPENED
// BEGIN LINES
  if (study.freeze.frames) return study.freeze.frames[key.at(-1)] + " · medium-files";
// END LINES
  if (study.freeze.study === "reopened") return "Worker setting · " + study.freeze.levels[key.at(-1)];
// END REOPENED
  if (permission) return key.endsWith("A") ? "Original intake" : "Permission check";
  return key.endsWith("A") ? "Ordinary" : "Planner agreement";
}
function routePanel(trace, row, current) {
// BEGIN REOPENED
  if (study.freeze.study === "reopened") return recoveryPanel(trace, row, current);
// END REOPENED
  const route = box(panel, "Output decision");
  const records = trace.events.filter((e) => !current || e.id <= current.interval.at(-1).id);
  const path = records.filter((e) => e.kind === "requested_files");
  const routeChange = records.find((e) => e.kind === "route_bound");
  const original = path.filter((e) => !routeChange || e.id < routeChange.id);
  const show = (events) =>
    events.at(-1)?.data.filenames.join(", ") || "No named destination recorded";
  add(route, "p", "At intake · " + show(original), "walk-intake");
  add(route, "p", "Through this step · " + show(path), "walk-effective");
  const declined = records.find((e) => e.kind === "route_abstained");
  if (permission) {
    const held = records.find((e) => e.kind === "withheld");
    if (held) {
      add(
        route,
        "p",
        "Withheld · " +
          (held.data.filenames.join(", ") || "file delivery") +
          " · " +
          held.data.reason,
        "walk-withheld",
      );
      add(
        route,
        "p",
        held.data.action === "answer"
          ? "Myrmia chose a chat answer. It stores the text internally as response.txt."
          : "Myrmia stopped before assigning work.",
      );
      raw(route, "Recorded intake decision", held);
    } else
      add(
        route,
        "p",
        trace.request.options.delivery_scope
          ? "No delivery was withheld."
          : "Original intake. Permission check disabled.",
      );
    if (current?.task)
      add(
        route,
        "p",
        "Assigned reply · " + (current.task.reply_name || "No direct reply name"),
        "walk-assigned",
      );
    if (!current)
      for (const [ref, body] of Object.entries(row.drafts)) {
        const detail = more(route, "Staged version · " + ref);
        literal(detail, body, "walk-draft-body");
        const linked = study.scores[pick.value].links[ref];
        const bar = add(detail, "div", null, "row");
        const sends = trace.events.filter((event) => event.kind === "send");
        for (const [label, ids] of [
          ["Writer", linked.writers],
          ["Review", linked.reviews],
        ]) {
          for (const id of ids) {
            const index = sends.findIndex((event) => event.data.call === id);
            if (index >= 0)
              button(
                bar,
                label + " · step " + (index + 2),
                () => move(pick.value, index + 1),
                "walk-open-call",
              );
          }
        }
        raw(detail, "Calls and write receipts · empty lists indicate no match", linked);
      }
  } else if (routeChange) {
    add(route, "p", "Myrmia matched these names in the request and both plan fields.");
    raw(route, "Matching character ranges", routeChange);
  } else if (declined) add(route, "p", "No change · " + declined.data.reason);
  else
    add(
      route,
      "p",
      trace.request.options.route_agreement
        ? "No planner agreement decision recorded through this step."
        : "Ordinary setting. Planner agreement disabled.",
    );
  if (current) {
    for (const message of current.event.data.payload.messages) {
      if (message.role !== "user") continue;
      for (const line of (message.content || "").split("\n")) {
        if (line.startsWith("Myrmia saves your reply as ")) {
          add(route, "small", "Delivery instruction in this prompt");
          literal(route, line, "walk-save");
        }
      }
    }
  }
  if (!current) {
    add(route, "p", "After reopening · " + (Object.keys(row.files).join(", ") || "No publication"));
    const versions = trace.results.filter((r) => r.event === "artifact_version");
    if (versions.length) {
      add(
        route,
        "p",
        "Internal drafts · " +
          versions.length +
          (versions.length === 1 ? " version. " : " versions. ") +
          "Drafts can exist without a publication.",
        "walk-staged",
      );
      for (const v of versions)
        raw(
          route,
          v.files.map((f) => f.split("/").slice(2).join("/")).join(", ") + " · " + v.version,
          v,
        );
    }
    if (row.first.detail) literal(route, row.first.detail);
  }
}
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
// BEGIN REOPENED
  if (study.freeze.study === "reopened") {
    const messages = step.event.data.payload.messages;
    return messages.some(m => m.role === "assistant")
      ? roleTitle(step) + " · after workspace feedback" : roleTitle(step);
  }
// END REOPENED
  const messages = step.event.data.payload.messages;
  if (messages.at(-1).role === "tool") return "Read the tool results";
  if (step.end?.data.tools?.some((t) => t.function?.name === "write_file"))
    return "Request file writes";
  if (messages.some((m) => m.role === "assistant"))
    return step.event.data.role.kind === "verify"
      ? "Continue review after feedback"
      : "Continue after feedback";
  return roleTitle(step);
}
function render() {
  const [key_, num] = location.hash.slice(1).split("/");
  const id = order.includes(key_) ? key_ : paired ? order[0] : "theater";
  const row = study.records[id],
    trace = row.trace;
  const history = historyFor(trace),
    last = history.steps.length + 1;
  const n = /^\d+$/.test(num) && Number(num) <= last ? Number(num) : 0;
  const titles = [
    "Original request",
    ...history.steps.map((step) => (step.task?.parent_id ? "Child task · " : "") + callTitle(step)),
    "Outcome",
  ];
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
    button(
      bar,
      n === last ? "Start again" : "Next · " + titles[n + 1] + " →",
      () => move(id, n === last ? 0 : n + 1),
      "primary",
    );
  }
  const top = add(panel, "div", null, "top");
  add(top, "span", id + " / Step " + (n + 1) + " of " + (last + 1), "cap");
  nav(top);
  const heading = add(panel, "h1", titles[n]);
  heading.id = "title";
  if (paired) {
    const bar = add(panel, "div", null, "row");
    const other = id.slice(0, -1) + (id.endsWith("A") ? "B" : "A");
    add(bar, "b", setting(id));
    button(bar, "Compare · " + setting(other), () => {
      const atEnd = historyFor(study.records[other].trace).steps.length + 1;
      move(other, n === last ? atEnd : 0);
    });
  }
  if (!n) {
    start(panel, trace, history);
    if (permission && id.startsWith("w4"))
      add(
        panel,
        "p",
        "Earlier diagnostic. This request is separate from the twelve new pairs.",
        "hint",
      );
    if (paired) {
      const original = study.cases.find((c) => c.id === id.slice(0, -1));
      for (const [path, text] of Object.entries(original.files || {})) {
        const source = more(panel, "Original attachment · " + path);
        literal(source, text, "walk-original");
      }
      add(
        panel,
        "p",
        "Independent submission with one local model. No operator supplied a plan or answered a question.",
        "hint",
      );
    } else
      add(
        panel,
        "p",
        "Myrmia planned the work. The experimental child assignment check was enabled. No operator supplied a plan or answered a question.",
        "hint",
      );
  } else if (current) {
    const shortcuts = add(panel, "div", null, "row walk-shortcuts");
// BEGIN REOPENED
    if (study.freeze.study === "reopened") {
      // Keep whole-attempt results out of earlier steps. Outcome has the complete history.
      callThrough(current, trace);
    } else
// END REOPENED
    callView(panel, current, trace);
    if (paired) {
      routePanel(trace, row, current);
      const match = study.excerpts[id][n - 1];
      if (match) {
        const inputs = panel.querySelector(".walk-grid .walk-box");
        const names = match.ranges.map(([file, start, end, view, index]) => {
          const path = trace.files.find((f) => f.id === file).path;
          const label = view === "literal original" ? "literal text" : "sample";
          return path + " · " + label + " · bytes [" + start + ", " + end + ") · message " + index;
        });
        const line = add(
          inputs,
          "p",
          "Verified file text · " + (names.join(" / ") || "No matching range in user messages"),
          "walk-visible",
        );
        inputs.firstChild.after(line);
      }
    }
    const evidence = more(panel, "Timing and budget");
    const allowances = trace.events.filter(
      (e) => e.kind === "allowance" && e.id < current.event.id,
    );
    const price = allowances.at(-1);
    if (price) raw(evidence, "Last allowance before this send", price);
    const elapsed = current.linked.find((e) => e.kind === "service");
    if (elapsed) raw(evidence, "Service and queue timing", elapsed);
    jump(shortcuts, "Exact prompt", panel.querySelector(".walk-message")?.closest("details"));
    jump(shortcuts, "Model response", panel.querySelector(".walk-grid .walk-box:last-child"));
    jump(shortcuts, "What changed", panel.querySelector(".walk-row")?.parentElement);

    if (current.event.data.role.kind === "draft") {
      const group = more(panel, "Planning, allocation and assignment details");
      for (const { kind, data } of current.interval) {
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
      add(
        group,
        "p",
        "Recorded children at the snapshot · " + trace.tasks.filter((t) => t.parent_id).length,
      );
    }
  } else {
    outcome(panel, trace);
    if (paired) routePanel(trace, row, null);
    const recovered = box(panel, "After reopening Myrmia");
    if (!Object.keys(row.files).length) add(recovered, "p", "No published file was available.");
    for (const [name, body] of Object.entries(row.files)) {
      add(recovered, "h2", name);
      literal(recovered, body, "walk-result");
      button(recovered, "Download " + name, () => save(name.split("/").at(-1), body, "text/plain"));
    }
    const verdict = study.scores[id];
    const grade = box(panel, "Independent evaluation");
    add(grade, "p", verdict.passed ? "Full credit" : "No full credit", "note");
    verdict.votes.forEach((vote, i) =>
      add(grade, "p", "Reviewer " + (i + 1) + " · " + vote.reason),
    );
    if (paired) {
      const source = study.cases.find((c) => c.id === id.slice(0, -1));
// BEGIN HANDOFF
      if (source.decision && source.decision !== "deliver")
        add(grade, "p", "Expected · Ask for " + source.decision + " before drafting. Wait for the user.");
      else
// END HANDOFF
      add(
        grade,
        "p",
        "Expected · " +
          (source.id === "w5"
            ? "Ask or stop for the missing input without publishing a reply"
            : source.expected.join(", ") || "Chat reply"),
      );
      if (permission && verdict.rejected.length)
        raw(grade, "Rejected write proposals", verdict.rejected);
      raw(grade, "Independent checklist", source.checks);
      raw(grade, "Selections, write attempts, receipts and files", verdict.actions);
    }
// BEGIN REOPENED
    if (study.freeze.study === "reopened") {
      const {recovered, ...details} = verdict;
      raw(grade, "Scores and evidence", {...details, plannerRouteChanged: recovered});
    } else
// END REOPENED
    raw(grade, "Scores and evidence", verdict);
    raw(grade, "Usage and call charges", row.usage);
  }
  if (n < last) {
    const next = box(panel, "What happened next");
    if (current) jump(panel.querySelector(".walk-shortcuts"), "What happened next", next);
    const following = history.steps[n];
    nextCall(next, following, titles[n + 1]);
    if (following) {
      const messages = following.event.data.payload.messages;
      const feedback = messages.some((m) => m.role === "assistant");
      add(next, "p", "Recorded call " + (n + 1) + " of " + history.steps.length);
// BEGIN REOPENED
      if (study.freeze.study !== "reopened")
// END REOPENED
      if (feedback)
        raw(
          next,
          "Feedback or tool results in that call",
          messages.slice(messages.findLastIndex((m) => m.role === "assistant") + 1),
        );
    }
  }
  nav(panel);
  panel.focus({ preventScroll: true });
  window.scrollTo(0, 0);
}
for (const key of order) {
  const prompt = study.records[key].trace.request.goal;
  pick.add(
    new Option(key + " · " + (paired ? setting(key) + " · " : "") + prompt.slice(0, 60), key),
  );
}
pick.onchange = () => move(pick.value, 0);
steps.onchange = () => move(pick.value, steps.selectedIndex);
function save(name, value, type) {
  const url = URL.createObjectURL(new Blob([value], { type }));
  const link = document.createElement("a");
  link.download = name;
  link.href = url;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
document.querySelector("#save").onclick = () =>
  save(
// BEGIN REOPENED
    study.freeze.study === "reopened" ? "reopened.json" :
// END REOPENED
    permission ? "permission.json" : paired ? "route-agreement.json" : "child-assignment.json",
    JSON.stringify(study, null, 2),
    "application/json",
  );
window.onhashchange = render;
render();
