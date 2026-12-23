const roles = {
  draft: "Planner",
  solve: "Writer",
  repair: "Reviser",
  verify: "Reviewer",
  integrate: "Integrator",
};

const group = (row, i) => row.trace.events.slice(...row.steps[i].span);
const named = (events, kind) => events.filter((x) => x.kind === kind).map((x) => x.data);
const task = (row, i) => group(row, i)[0].data.role;
function nodeName(role, flow) {
  const name =
    role.kind === "solve" && role.task?.endsWith(":part-1")
      ? "Search worker"
      : roles[role.kind] || role.kind;
  return (flow?.node || name) + (role.task ? " · " + role.task.split(":").at(-1) : "");
}
function callName(row, i) {
  const role = task(row, i);
  const part = group(row, i),
    w = named(part, "workspace")[0]?.result;
  const flow = row.flow?.[i];
  const action = () => {
    if (flow?.sent === false) return "Canceled before dispatch";
    if (named(part, "receive")[0]?.withheld) return "Withheld reply";
    if (w?.files) return "List files";
    if (w?.path) return "Read " + w.path + " at byte " + w.start;
    if (w?.notes) return "Read notes";
    if (w?.shared) return "Share a note";
    if (w?.error) return "Command rejected";
    if (named(part, "question").length) return "Ask the user";
    if (flow?.node)
      return row.steps[i].changes.Artifacts.length ? "Return summary" : "Stopped without a summary";
    return (
      {
        draft: "Plan work",
        solve: "Draft response",
        integrate: "Combine results",
        verify: "Check draft",
        repair: "Revise draft",
      }[role.kind] || role.kind
    );
  };
  return nodeName(role, flow) + " · " + action();
}
function request(row, c) {
  const t = row.trace;
  const card = box(panel, "User prompt", "intro");
  add(card, "p", "Myrmia received this request before any model call.", "sub");
  literal(card, c.prompt, "goal");
  raw(card, "Original interface and commands", row.entry.commands);
  field(card, "User interface", row.interface);
  field(
    card,
    "Input files",
    Object.keys(c.inputs).join(" · ") ||
      (named(t.events, "input_names")[0]?.names?.join(", ")
        ? named(t.events, "input_names")[0].names.join(", ") + " · requested but missing"
        : "None supplied"),
  );
  for (const [path, body] of Object.entries(c.inputs))
    literal(details(card, path + " · full input"), body, "file");
  const intake = box(panel, "What Myrmia did", "intro");
  field(
    intake,
    "Output names recognized",
    named(t.events, "requested_files")[0]?.filenames.join(", ") || "None",
  );
  field(intake, "Document estimate", estimate(t));
  const errors = named(t.events, "error");
  if (!row.steps.length) {
    field(intake, "Model", "None. Myrmia stopped before calling a model.");
    field(
      intake,
      "Stopped before inference",
      errors.map((e) => e.message).join(" ") || "No call was recorded.",
    );
    field(intake, "Shared storage and nodes", "No model writes or tasks recorded.");
    field(intake, "Records", "Saved submission " + t.id + ". No published artifact.");
  } else add(intake, "p", "The next step is the first recorded call.");
  raw(intake, "Original request settings and intake events", {
    request: t.request,
    events: t.events.slice(0, row.steps[0]?.span[0] ?? t.events.length),
  });
}
function estimate(t) {
  const p = named(t.events, "preview")[0]?.estimate;
  return p
    ? p.minimum + " calls minimum · " + p.sections + " readers · " + p.merges + " merges"
    : "No document preview recorded.";
}
function info(id, row, i, c) {
  const t = row.trace,
    part = group(row, i),
    s = row.steps[i],
    send = part[0].data,
    p = send.payload,
    role = send.role,
    flow = row.flow?.[i],
    reply = named(part, "receive")[0] ?? named(part, "not_sent")[0];
  const {
    input: left,
    effects,
    evidence,
  } = callView(
    send,
    reply,
    nodeName(role, flow) + (role.task ? " · " + role.task : " · Before task assignment"),
  );
  const files = promptView(left, c, send);
  if (flow) {
    add(
      files,
      "small",
      "Byte ranges start at zero and exclude the end. Raw prompt labels are unchanged.",
    );
    if (flow.node) {
      const commandBox = Array.from(left.querySelectorAll(".input")).find(
        (n) => n.firstChild.textContent === "Text commands",
      ).lastElementChild;
      const lines = p.messages
        .filter((m) => m.role === "user")
        .flatMap((m) => m.content.split("\n"))
        .filter((line) => /MYRMIA|LOOKUP|Finish now|No spare calls/.test(line));
      const labels = [
        ["list", "list files"],
        ["read", "read a file"],
        ["notes", "read notes"],
        ["note", "share a note"],
      ]
        .filter(([key]) => lines.some((s) => s.includes('{"' + key + '":')))
        .map((a) => a[1]);
      if (lines.some((l) => l.includes("LOOKUP {"))) labels.push("search documents");
      commandBox.textContent = "Mentioned in instructions · " + (labels.join(", ") || "None") + ".";
      if (lines.some((l) => /Finish now|No spare calls/.test(l)))
        add(commandBox, "p", "The final instruction rules out another request.");
      else if (send.balance?.optional === 0)
        add(commandBox, "p", "No optional calls remained at dispatch.");
      raw(commandBox, "Command instructions and mentions", lines);
    }
  }
  raw(evidence, "Original user prompt", c.prompt);
  field(
    evidence,
    "Project files",
    t.files.map((f) => f.path + " (" + f.size + " bytes)").join(", ") || "No input files",
    "input",
  );
  if (reply.withheld || flow?.sent === false) {
    const answer = panel.querySelector(".reply");
    answer.querySelector("p").textContent = reply.withheld
      ? "Myrmia withheld this reply and any tool requests after detecting a reasoning marker."
      : "Canceled before dispatch. The planned messages below were never sent.";
    answer.querySelector("summary").textContent = "Recorded terminal event";
  }
  if (!s.ranges.length && !flow?.passage && !flow?.ranked.length)
    add(files, "p", "No direct original excerpts identified.");
  if (flow) {
    const { passage, children, ranked } = flow;
    if (passage) {
      const { file, start, end, message } = passage;
      if (message) {
        const bytes = new TextEncoder().encode(c.inputs[file]);
        literal(
          details(
            files,
            file + " · section bytes [" + start + ", " + end + ") · message " + message,
          ),
          new TextDecoder().decode(bytes.slice(start, end)),
          "file passage",
        );
      } else add(files, "p", "Could not verify the entire assigned passage in this prompt.");
    }
    if (children.length) {
      const linked = field(left, "Child summaries", "", "input");
      for (const child of children) {
        const label = child.task.split(":").at(-1);
        if (!child.message) {
          add(linked, "p", label + " · complete transfer unverified");
          continue;
        }
        const origin = row.steps.findIndex((_, k) => group(row, k)[0].data.call === child.call);
        const d = details(
          linked,
          label + " · from call " + (origin + 1) + " · message " + child.message,
        );
        literal(d, row.drafts[child.path], "prompt linked-summary");
        btn(d, "Back to call " + (origin + 1), () => move(id, origin + 1));
      }
    }
    if (ranked.length) {
      const direct = field(
        left,
        "Original excerpts",
        "Supplied separately from summaries. Offsets identify exact matches only.",
        "input",
      );
      for (const item of ranked) {
        const where = item.range
          ? "source line " +
            item.physical_line +
            " · bytes [" +
            item.range[0] +
            ", " +
            item.range[1] +
            ")"
          : "transformed or ambiguous · exact range unverified";
        literal(
          details(
            direct,
            item.file +
              " · excerpt label " +
              item.line +
              " · " +
              where +
              " · message " +
              item.message,
          ),
          item.text,
          "prompt ranked",
        );
      }
    }
    raw(evidence, "Recorded context windows for this submission", named(t.events, "window"));
  }
  const excerpts = [];
  for (const [fid, a, b, , m] of s.ranges) {
    const name = t.files.find((v) => v.id === fid).path;
    const body = new TextDecoder().decode(new TextEncoder().encode(c.inputs[name]).slice(a, b));
    excerpts.push(body);
    literal(
      details(
        files,
        name +
          (a === 0
            ? b === t.files.find((v) => v.id === fid).size
              ? " · full input"
              : " · initial context"
            : " · lookup") +
          " · bytes [" +
          a +
          ", " +
          b +
          ") · message " +
          m,
      ),
      body,
      "file range",
    );
  }
  if (flow?.candidate) {
    literal(
      details(files, flow.candidate + " · earlier draft"),
      row.drafts[flow.candidate],
      "prompt draft",
    );
  }
  if (!flow)
    for (const pth of new Set(
      row.steps
        .slice(0, i)
        .flatMap((item) =>
          item.changes.Artifacts.filter((x) => x.startsWith("Draft · ")).map((x) =>
            x.slice("Draft · ".length),
          ),
        ),
    )) {
      const text = row.drafts[pth];
      if (text && p.messages.some((m) => m.role !== "assistant" && m.content.includes(text)))
        literal(details(files, pth.split("/").at(-1) + " · earlier draft"), text, "prompt draft");
    }
  if (role.kind === "repair") {
    const marker = "Review feedback (check against the original evidence):\n";
    for (const msg of p.messages)
      if (msg.content.includes(marker))
        raw(left, "Review feedback in this prompt", msg.content.split(marker).at(-1));
  }
  if (flow) {
    effects.querySelector("p").textContent =
      "Observed before the next send or end. Dispatch and reservation events can prepare a different task. Check the attempt IDs below.";
    if (send.balance?.required != null) {
      const b = send.balance;
      field(
        effects,
        "At dispatch",
        b.required +
          " required · " +
          b.optional +
          " optional · " +
          (b.held ?? "unreported") +
          " held",
      );
    }
    if (
      flow.node &&
      named(part, "receive").length &&
      !named(part, "workspace").length &&
      s.changes.Artifacts.some((line) => line.startsWith("Draft · "))
    ) {
      field(
        effects,
        "Document handling",
        "Myrmia stored the reply as summary text. No workspace operation was recorded on this call.",
      );
    }
  }
  const changes = s.changes;
  const sourceAccess = (line) => line.startsWith("Logged source access · ");
  const interval = (text) => {
    if (!flow) return text;
    // Saved section labels are one-based. Logged reads are zero-based.
    if (text.startsWith("Local summary check · "))
      return text.replace(
        /bytes (\d+)–(\d+)$/,
        (_, a, b) => "bytes [" + (Number(a) - 1) + ", " + b + ")",
      );
    if (sourceAccess(text) || text.startsWith("Read "))
      return text.replace(
        /bytes (\d+)–(\d+)/,
        (_, a, b) => "bytes [" + a + ", " + (Number(b) + 1) + ")",
      );
    return text;
  };
  for (const line of changes.Records.filter(sourceAccess))
    field(left, "Prompt access", interval(line) + " Recorded before the reply.", "input");
  left.append(evidence);
  const current = (msg) => role.task && msg.startsWith(role.task + " · ");
  const show = (label, items) => {
    const list = field(effects, label, "");
    if (!items.length) list.textContent = "No recorded change.";
    for (const line of items) add(list, "p", interval(line));
  };
  show("Shared storage", changes["Shared storage"]);
  show(
    "Other nodes",
    changes.Nodes.filter((msg) => !current(msg)),
  );
  if (changes.Nodes.some(current)) show("This node", changes.Nodes.filter(current));
  show("Artifacts", changes.Artifacts);
  show(
    "Records",
    changes.Records.filter((line) => !sourceAccess(line)),
  );
  const log = details(effects, "Inspect the underlying records");
  const ledger = details(
    log,
    "Run records · " + s.controller.length + (s.controller.length === 1 ? " event" : " events"),
  );
  const controller = t.run_events.filter((e) => s.controller.includes(e.id));
  for (const e of controller) {
    const data = JSON.parse(e.detail);
    if (flow && e.type === "attempt_failed" && data.attempt === role.attempt)
      field(effects, "Attempt stopped", data.error);
    if (flow && (e.type === "reserve" || e.type === "dispatch") && data.attempt !== role.attempt)
      add(ledger, "small", "Preparation for another attempt · " + data.attempt);
    const item = data.attempt || data.review || data.id || e.task_id || e.run_id;
    const amount = data.actual_cost ?? data.cost ?? data.est_cost;
    add(
      ledger,
      "p",
      "#" +
        e.id +
        " · " +
        e.type.replaceAll("_", " ") +
        " · " +
        item +
        (amount == null ? "" : " · $" + amount),
    );
  }
  for (const w of named(part, "workspace")) raw(log, "Command and returned result", w);
  if (role.kind === "draft") {
    raw(
      effects,
      "Proposal and assigned work",
      part.filter((e) =>
        ["draft", "assignment", "discarded_suggestion", "proposal_tree"].includes(e.kind),
      ),
    );
    for (const a of named(part, "allocation")) {
      field(
        effects,
        a.manual ? "Allocation check" : "Allocation proposal",
        (a.selected == null ? "No selection. " : a.selected + " non-document parts selected. ") +
          (flow ? estimate(t) + " · " : "") +
          a.options
            .map(
              (o) =>
                o.parts +
                (o.parts === 1 ? " child required at least " : " children required at least ") +
                o.minimum +
                " calls" +
                (o.rejected ? " (" + o.rejected + ")" : ""),
            )
            .join(". ") +
          ".",
      );
      raw(effects, "Allocation record", a);
    }
  }
  const service = named(part, "service")[0];
  field(
    effects,
    "Other activity",
    t.balance.ceiling -
      (flow?.spent ?? i + 1) +
      " of " +
      t.balance.ceiling +
      " calls left, including reservations",
  );
  if (send.balance) raw(effects, "Balance recorded at send", send.balance);
  if (flow?.sent !== false)
    field(
      effects,
      "This call",
      reply.usage.prompt_tokens +
        " input and " +
        reply.usage.completion_tokens +
        " generated tokens · " +
        service.elapsed_s.toFixed(2) +
        " s service",
    );
  raw(log, "Submission events from this send until the next send or end", part);
  raw(log, "Run events after this reply until the next send or end", controller);
  effects.append(log);
  if (c.inputs["orchard-log.txt"] && !flow) {
    const comparison = details(effects, "Observer comparison · contains later evidence");
    comparison.className = "comparison";
    const markers = [
      "pears",
      "14 crates",
      "east gate",
      "Booking RB-482",
      "Dispatch note for RB-482",
    ];
    const found = (term) => excerpts.some((text) => text.includes(term));
    field(comparison, "In source excerpts", markers.filter(found).join(" · ") || "None");
    field(
      comparison,
      "Absent from excerpts",
      markers.filter((x) => !found(x)).join(" · ") || "None",
    );
  }
  if (row.notes[i])
    add(details(effects, "Observer note · contains later outcomes"), "p", row.notes[i]);
}
