// The template supplies DOM helpers, the step selector shell and keyboard navigation.
const titles = [
  "Original request",
  "Plan the work",
  "Write the draft",
  "Check the file",
  "Myrmia stops",
  "Ask Qwen separately",
  "See the score",
];
function showExchange(s, live) {
  const who = div(main, "who");
  add(who, "strong", live ? "Live model · " + s.model : "Scripted reply · No model ran", "model");
  add(
    who,
    "span",
    s.role +
      (live ? " · Local diagnostic outside Myrmia" : " · Target setting only · " + s.payload.model),
    "role",
  );
  const grid = div(main, "grid");
  const box = panel(grid, "Prompt, files and tools");
  const { messages, ...settings } = s.payload;
  const d = more(
    box,
    "Exact prompt · " + messages.length + (messages.length === 1 ? " message" : " messages"),
  );
  messages.forEach((m, i) => {
    add(d, "strong", i + 1 + " · " + m.role);
    add(d, "pre", m.content, "message");
  });
  add(more(box, "Request settings"), "pre", JSON.stringify(settings, null, 2), "settings");
  if (live) {
    add(more(box, "Exact instruction added for this check"), "pre", s.instruction, "instruction");
    const raw = more(box, "Exact serialized request");
    add(raw, "pre", s.wire, "wire");
    add(raw, "small", "SHA-256 · " + s.hash);
    add(
      box,
      "small",
      "Application messages only. Server formatting and private reasoning are unavailable.",
    );
  }
  if (!s.samples.length) add(box, "p", "No attached files.");
  for (const f of s.samples) {
    const entry = more(box, f.path + " · full text");
    add(entry, "small", "Message " + f.message + " · bytes [" + f.start + ", " + f.end + ")");
    add(entry, "pre", c.files[f.path], "sample");
  }
  if (live || n === 3) add(more(box, "Submitted draft"), "pre", c.steps[1].reply, "draft");
  add(box, "strong", "Tools offered");
  add(
    box,
    "p",
    live
      ? "None. The final instruction overrides earlier tool guidance. No tool runner was connected."
      : s.tools,
    "tools",
  );
  if (live) add(box, "small", "Earlier instructions in the prompt · " + c.steps[2].tools, "prior");
  const response = panel(grid, live ? "Model response" : "Scripted response");
  verbatim(response, s.reply, "reply");
  if (live) {
    const u = s.usage;
    add(
      response,
      "small",
      s.finish +
        " · " +
        s.elapsed.toFixed(3) +
        " s · " +
        u.prompt_tokens +
        " input including " +
        u.prompt_tokens_details.cached_tokens +
        " cached · " +
        u.completion_tokens +
        " generated · $0. Reasoning tokens unreported.",
    );
  }
  const actions = panel(main, "What changed");
  row(
    actions,
    "Action",
    live
      ? "The study recorded a separate review. Myrmia had already stopped."
      : [
          "",
          "Myrmia created one root assignment. It used the request as the check and left the assignment instructions empty. The writer and checker still received both planner fields as tentative suggestions.",
          "Myrmia saved a private draft and sent it to the checker.",
          "Myrmia could not validate the approval. The root task was blocked.",
        ][n],
  );
  row(
    actions,
    "Shared storage",
    live
      ? "No access to the submission or shared notes."
      : "No shared note change or tool operation recorded.",
  );
  row(
    actions,
    "Other nodes",
    live
      ? "No node received this reply."
      : [
          "",
          "One root task, no children.",
          "The checker received the draft on the same task.",
          "No children or further calls.",
        ][n],
  );
  row(
    actions,
    "Artifacts & records",
    live
      ? "Separate request, reply, timing and usage. No change to the file or the original decision."
      : [
          "",
          "The assignment and call were recorded.",
          "One private version. No file published.",
          "NO VERDICT recorded. The file stayed private.",
        ][n],
  );
  add(
    actions,
    "small",
    live
      ? "No scheduler charge. This call was made by the experiment."
      : "Effects checked by offline replay against the scripted exchanges. No inference cost.",
  );
}
function show() {
  const [key, , part] = location.hash.slice(1).split("/");
  k = Object.hasOwn(cases, key) ? key : Object.keys(cases)[0];
  c = cases[k];
  last = titles.length - 1;
  n = Number(part);
  if (!Number.isInteger(n) || n < 0 || n > last) n = 0;
  main.replaceChildren();
  example.value = k;
  add(
    main,
    "small",
    "Review experiment · Three scripted replies, then one separate Qwen check",
    "study",
  );
  const bar = div(main, "line");
  add(
    bar,
    "strong",
    n === 0
      ? "Setup"
      : n <= 3
        ? "Scripted · " + n + " of 3"
        : n === 4
          ? "End of submission"
          : n === 5
            ? "One live call"
            : "External review score",
    "eyebrow",
  );
  const select = add(bar, "select");
  select.setAttribute("aria-label", "Choose step");
  titles.forEach((v, i) => select.add(new Option(v, i)));
  select.value = n;
  select.onchange = () => (location.hash = target(select.value));
  const progress = add(main, "progress");
  progress.max = last;
  progress.value = n;
  progress.setAttribute("aria-label", "Position in experiment");
  add(main, "h1", n ? titles[n] : c.title);
  if (!n) {
    add(
      main,
      "p",
      "Can an extra review tell a correct draft from one with an error? Both start with an unusable approval that quotes the display label along with the draft. A and B mark visit order.",
      "muted",
    );
    const ask = panel(main, "Original test prompt");
    add(ask, "pre", c.prompt, "request");
    if (!Object.keys(c.files).length) add(ask, "p", "No attachments.");
    for (const [name, text] of Object.entries(c.files)) add(more(ask, name), "pre", text, "original");
    const setup = panel(main, "What Myrmia did first");
    add(
      setup,
      "p",
      "The study submitted the prompt through Client.submit_prompt in a temporary workspace with one worker. Myrmia prepared the planning request.",
    );
    add(setup, "small", "16 calls · 10 minutes · repairs disabled · simulated 262,144-token window");
  } else if (n === 4) {
    const stop = panel(main, "NO VERDICT · scripted first review");
    add(stop, "pre", c.error, "stop");
    row(stop, "Result", "Submission failed. Three scripted replies used. 13 of 16 calls remained.");
    row(
      stop,
      "Delivery",
      "No publication. The temporary workspace was discarded. No restart or recovery was tested.",
    );
    add(
      panel(main, "What happened next"),
      "p",
      "The study copied the check request and appended new instructions. Qwen received the draft and evidence without the first verdict. This was a separate experiment.",
    );
  } else if (n === last) {
    const box = panel(main, "Reference assessment");
    row(box, "Draft", c.grade.draft === "good" ? "Correct" : "Incorrect");
    add(box, "p", c.key, "reason");
    const grade = panel(main, "Review outcome");
    row(grade, "Leading PASS", c.grade.attempted ? "Yes" : "No");
    row(
      grade,
      "Parser",
      {
        pending: "Correction proposed. Requires two votes.",
        format: "Invalid format. The reply mixed FAIL and PASS across multiple lines.",
        approve: "One valid body quote.",
      }[c.parser] || c.parser,
    );
    c.votes.forEach((v, i) =>
      row(grade, "Grader " + (i + 1), (v.fix ? "Accepted. " : "Declined. ") + v.why),
    );
    row(
      grade,
      "Score",
      c.grade.status === "approve"
        ? c.grade.draft === "good"
          ? "Correct approval"
          : "Incorrect approval"
        : c.grade.status === "fix"
          ? "Agreed correction"
          : "Unresolved",
    );
    add(grade, "small", "Assessment only. The experiment could not publish a file.");
  } else showExchange(c.steps[n === 5 ? 3 : n - 1], n === 5);
  const links = div(main, "line meta");
  if (n) link(links, "Original request", target(0));
  link(links, "Same step · paired draft", "#" + c.mate + "/walk/" + n).className = "mate";
  if (n !== last) link(links, "Score", target(last));
  previous.hidden = !n;
  previous.textContent = n ? "← Back" : "";
  if (n) previous.href = target(n - 1);
  else previous.removeAttribute("href");
  next.href = target(n === last ? 0 : n + 1);
  next.textContent = n === last ? "Restart ↺" : "Next · " + titles[n + 1] + " →";
  document.title = c.title + " · " + titles[n] + " | Myrmia";
  main.focus({ preventScroll: true });
  window.scrollTo(0, 0);
}
