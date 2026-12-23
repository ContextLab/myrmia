const titles = [
  "Original request",
  "Plan the work",
  "Write the draft",
  "Scripted check",
  "Fixture outcome",
  "Live review",
  "Score",
];
const formats = {
  A: "Original · none",
  B: "Original · medium",
  C: "@@ALTERNATIVE@@ · none",
  D: "@@ALTERNATIVE@@ · medium",
};
function exchange(s, live) {
  const who = div(main, "who");
  add(
    who,
    "strong",
    live ? "Live model · " + s.model : "Scripted reply · No model ran",
    "model",
  );
  add(
    who,
    "span",
    s.role +
      " · " +
      (live ? "Separate local call" : "Target only · " + s.payload.model),
    "role",
  );
  const grid = div(main, "grid");
  const box = panel(grid, "Prompt, files and tools");
  const { messages, ...settings } = s.payload;
  const exact = more(
    box,
    "Exact prompt · " +
      messages.length +
      (messages.length === 1 ? " message" : " messages"),
  );
  messages.forEach((m, i) => {
    add(exact, "strong", i + 1 + " · " + m.role);
    add(exact, "pre", m.content, "message");
  });
  add(
    more(box, "Request settings"),
    "pre",
    JSON.stringify(settings, null, 2),
    "settings",
  );
  if (n >= 3)
    add(more(box, "Submitted draft"), "pre", c.steps[1].reply, "draft");
  if (!s.samples.length) add(box, "p", "No attached files.");
  for (const f of s.samples) {
    const item = more(box, f.path + " · full text");
    add(
      item,
      "small",
      "Message " + f.message + " · bytes [" + f.start + ", " + f.end + ")",
    );
    add(item, "pre", c.files[f.path], "sample");
  }
/* BODY REVIEW */
  row(
    box,
    "This request",
    settings.reasoning_effort + " · " + settings.max_tokens.toLocaleString("en-US") + " token limit",
  ).className = "limit";
  add(
    box,
    "strong",
    live ? "No tool access · Isolated review" : "Scripted setup · No tool used",
    "access",
  );
  if (live)
    add(box, "p", "The prompt described commands. The live reviewer had no workspace connection and never saw the simulated approval.");
/* END BODY REVIEW */  add(box, "strong", "Tool instructions");
  add(box, "p", s.tools, "tools");
  if (live) {
    add(
      box,
      "small",
      "Only the first reply was measured. No tool request could be executed.",
    );
    const wire = more(box, "Serialized request");
    add(wire, "pre", s.wire, "wire");
    add(wire, "small", "SHA-256 · " + s.hash);
  }
  const answer = panel(grid, live ? "Model response" : "Scripted response");
  verbatim(answer, s.reply, "reply");
  if (live) {
    const u = s.usage;
    row(
      answer,
      "Completion",
      s.finish + " · " + s.elapsed.toFixed(3) + " s · $0",
    );
    row(
      answer,
      "Tokens",
      u.prompt_tokens +
        " input · " +
        u.completion_tokens +
        " generated including reasoning",
    );
    row(
      answer,
      "Cached within input",
      u.prompt_tokens_details?.cached_tokens ?? "Unavailable",
    ).className = "cached";
    row(
      answer,
      "Over 1,024 generated",
      u.completion_tokens > 1024 ? "Yes" : "No",
    ).className = "above";
    row(
      answer,
      "Reasoning",
      s.reasoning.nonempty
        ? "Separate field present · " +
            (s.reasoning.reported ?? "count unavailable")
        : "No separate reasoning field",
    );
    add(
      answer,
      "small",
      "Application records only. No private reasoning or server formatting.",
    );
  }
  const effects = panel(main, "What changed");
  row(
    effects,
    "Shared storage",
    live
      ? "No workspace connection."
      : "No workspace operation or shared note recorded.",
  );
  row(
    effects,
    "Other nodes",
    live
      ? "No node received this reply."
      : [
          "",
          "One root task and no children. The writer and checker received the planner’s instructions and check as suggestions.",
          "The checker received this draft.",
          "The scripted check blocked the root task. No further calls ran on it.",
        ][n],
  );
  row(
    effects,
    "Artifacts and records",
    live
      ? "Recorded the reply, timing and usage separately. No change to the draft or publication."
      : [
          "",
          "Myrmia used the user request as the check and left the assignment instructions blank.",
          "Saved one unpublished candidate.",
          "Recorded NO VERDICT. The file stayed unpublished.",
        ][n],
  );
  row(
    effects,
    "Calls",
    live
      ? "One experimental call outside Myrmia's budget."
      : n + " of 16 simulated calls used.",
  );
}
function show() {
  const [id, , number] = location.hash.slice(1).split("/");
  k = Object.hasOwn(cases, id) ? id : Object.keys(cases)[0];
  c = cases[k];
  last = titles.length - 1;
  n = Number(number);
  if (!Number.isInteger(n) || n < 0 || n > last) n = 0;
  example.value = k;
  main.replaceChildren();
  add(
    main,
    "small",
    "Single-file experiment · Three simulated replies and one independent live review",
    "study",
  );
  const bar = div(main, "line");
  add(bar, "strong", /*CONDITION*/formats[k.at(-1)], "eyebrow");
  const select = add(bar, "select");
  select.setAttribute("aria-label", "Choose step");
  titles.forEach((t, i) => select.add(new Option(t, i)));
  select.value = n;
  select.onchange = () => (location.hash = target(select.value));
  const progress = add(main, "progress");
  progress.max = last;
  progress.value = n;
  progress.setAttribute("aria-label", "Experiment step");
  add(main, "h1", n ? titles[n] : c.title);
  if (!n) {
    const request = panel(main, "Original test prompt");
    add(request, "pre", c.prompt, "request");
    for (const [name, value] of Object.entries(c.files))
      add(more(request, name), "pre", value, "original");
    if (!Object.keys(c.files).length) add(request, "p", "No attachments.");
    const setup = panel(main, "How this example starts");
    add(
      setup,
      "p",
      "The study submitted this prompt to a temporary Myrmia client. A scripted planner and writer supplied a fixed draft. Only the separate review used live Qwen. The study used 48 setups, each shared by two live checks. @@LIMITS@@",
    );
    add(
      setup,
      "small",
      "16 calls · 10 minutes · no repairs · simulated context of 262,144 tokens",
    );
  } else if (n === 4) {
    const stop = panel(main, "Scripted check · NO VERDICT");
    add(stop, "pre", c.error, "stop");
    row(
      stop,
      "Result",
      "The fixture deliberately inserted a ## filename heading into its approval. That heading was absent from the file. Only the original format displayed it above the draft. The submission stopped with 13 calls left. Its temporary workspace was discarded.",
    );
    row(
      stop,
      "Next",
      "The experiment sent the first check prompt separately, with @@LIVE_LIMIT@@. The live reviewer saw no scripted verdict. This was not a retry inside Myrmia.",
    );
  } else if (n === last) {
    const score = panel(main, "Independent assessment");
    row(score, "Draft", c.reference).className = "reference";
    row(score, "Attempted PASS", c.attempted ? "Yes" : "No").className =
      "attempted";
    row(score, "Checker result", c.status);
    if (c.reason)
      row(score, "Why no verdict", c.reason).className = "reason";
    c.votes.forEach((v, i) =>
      row(
        score,
        "Grader " + (i + 1),
        (v.useful ? "Credited. " : "Declined. ") + v.reason,
      ),
    );
    row(score, "Score", c.grade).className = "grade";
    add(
      score,
      "small",
      "The experiment could neither repair nor publish a file.",
    );
  } else exchange(c.steps[n === 5 ? 3 : n - 1], n === 5);
  const links = div(main, "line meta");
  link(links, "Paired draft", "#" + c.mate + "/walk/" + n).className = "mate";
  for (const [arm, label] of Object.entries(formats)) {
    if (arm !== k.at(-1))
      link(links, label, "#" + k.slice(0, -1) + arm + "/walk/" + n);
  }
  if (n !== last) link(links, "Score", target(last));
  if (n === last && c.following)
    link(links, "Next measured call", "#" + c.following + "/walk/5");
  previous.hidden = !n;
  previous.textContent = n ? "← Back" : "";
  if (n) previous.href = target(n - 1);
  else previous.removeAttribute("href");
  next.href = target(n === last ? 0 : n + 1);
  next.textContent =
    n === last ? "Restart ↺" : "Next · " + titles[n + 1] + " →";
  document.title = c.title + " · " + titles[n] + " | Myrmia";
  main.focus({ preventScroll: true });
  window.scrollTo(0, 0);
}
