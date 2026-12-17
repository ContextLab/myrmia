import { cap, esc, formatted } from "./views.js";

const $ = (selector) => document.querySelector(selector);
let params = new URLSearchParams(location.search);
const id = params.get("id");
const count = (number) =>
  number == null ? "—" : Number(number).toLocaleString();
const runURL = (key) => "?id=" + encodeURIComponent(key);
let selected = params.has("node") ? Number(params.get("node")) : null;
let zoom = Math.min(180, Math.max(70, Number(params.get("zoom")) || 100));
let after = -1;
let nextCursor;
let timer;
let generation = 0;
let previousBudget;
let pageSize;
let previousFiles;
let previousTree;
let evidence = false,
  published = false,
  archived = false;
let lastTile = "",
  sectionGeneration = 0,
  inspectorGeneration = 0;
const active = (status) => ["planning", "running", "checking"].includes(status);
const proofLabel = (mode) => {
  if (mode === "replay")
    return "Local receipt replay checks delivery and recorded inputs. The model judges support.";
  const [property, checker] = mode.split("-");
  const what = {
    delivery: "Checks delivery through the reading tree.",
    closure: "Checks delivery and closure of the recorded dependencies.",
    diagnostic:
      "Only an unresolved diagnostic can be published with this choice.",
  }[property];
  const how =
    checker === "kernel"
      ? "Requests a Lean kernel check."
      : "Uses the compiled checker and trusts its compiler and runtime.";
  return (
    what +
    " " +
    how +
    " Starting may install Lean on demand. No check proves a factual answer true."
  );
};

function notice(message = "") {
  $("#error").hidden = !message;
  $("#error").textContent = message;
}

function connected(ok) {
  $("#connection").textContent = ok ? "Local controller" : "Disconnected";
  $("#connection").classList.toggle("live", ok);
}

async function post(action, data = {}) {
  const response = await fetch("/api/complete/" + action, {
    method: "POST",
    redirect: "error",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  const result = await response.json();
  if (!response.ok || (result.error && !result.id))
    throw new Error(result.error || response.statusText);
  connected(true);
  return result;
}

async function setup() {
  const { runs, models, native_worker } = await post("list");
  if (native_worker === false)
    $("#native-info").textContent =
      "This controller uses scripted model responses for testing. Results are simulated.";
  $("#recent").innerHTML =
    runs
      .map(
        (run) =>
          `<a href="${esc(runURL(run.id))}"><small>${esc(cap(run.status))}</small>${esc(run.goal)}</a>`,
      )
      .join("") || "<p>No readings yet.</p>";
  const picker = $('select[name="worker"]');
  for (const worker of models) picker.add(new Option(worker.model, worker.id));
  $("fieldset").disabled = false;
  const assurance = $("[name=assurance]");
  $("#method").onchange = assurance.onchange = () => {
    const evidence = $("#method").value !== "text";
    const report = $("#method").value === "report";
    $("#evidence-options").disabled = $("#evidence-options").hidden = !evidence;
    $("#section-field").hidden = $("[name=sections]").disabled = !report;
    $("#worker-field").hidden = $("#pin-field").hidden = evidence;
    $("#native-info").hidden = !evidence;
    $("#missing").hidden = evidence || !!models.length;
    for (const option of assurance.options) {
      option.disabled = report && option.value.startsWith("diagnostic-");
    }
    const incompatible = report && assurance.value.startsWith("diagnostic-");
    $("#proof-scope").textContent = incompatible
      ? "Formal diagnostics require a short answer task. Choose a verification mode for a report."
      : proofLabel(assurance.value);
    $("#upload button").disabled =
      incompatible || (!evidence && !models.length);
    picker.disabled = evidence;
  };
  $("#method").onchange();
}

async function uploadBlock(session, file, offset, slice) {
  const buffer = await slice.arrayBuffer();
  const digest = await crypto.subtle.digest("SHA-256", buffer);
  const sha256 = Array.from(new Uint8Array(digest), (byte) =>
    byte.toString(16).padStart(2, "0"),
  ).join("");
  const bytes = new Uint8Array(buffer);
  let binary = "";
  for (let i = 0; i < bytes.length; i += 8192) {
    binary += String.fromCharCode(...bytes.subarray(i, i + 8192));
  }
  const result = await post("block", {
    id: session.id,
    secret: session.secret,
    file,
    offset,
    data: btoa(binary),
    sha256,
  });
  if (result.offset !== offset + slice.size)
    throw new Error("Upload offset mismatch.");
  return sha256;
}

async function extend(...fields) {
  const bytes = new TextEncoder().encode(JSON.stringify(fields));
  const hash = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(hash), (b) =>
    b.toString(16).padStart(2, "0"),
  ).join("");
}

$("#upload").onsubmit = async (event) => {
  event.preventDefault();
  const fields = event.target.elements;
  const files = Array.from(fields.files.files);
  $("fieldset").disabled = true;
  notice();
  try {
    const session = await post("begin", {
      goal: fields.goal.value,
      ...(fields.namedItem("method").value === "text"
        ? { worker: fields.worker.value, pin: fields.pin.value }
        : {
            worker: "native",
            operation: "evidence",
            format: fields.namedItem("method").value,
            assurance: fields.assurance.value,
            ...(fields.max_seconds.value && {
              max_seconds: fields.max_seconds.valueAsNumber,
            }),
            ...(fields.disk.value && {
              max_disk_bytes: fields.disk.valueAsNumber * 1024 ** 2,
            }),
            ...(!fields.sections.disabled &&
              fields.sections.value && {
                sections: fields.sections.valueAsNumber,
              }),
          }),
      context: fields.context.valueAsNumber,
      fraction: fields.fraction.valueAsNumber / 100,
      slots: fields.slots.valueAsNumber,
      max_calls: fields.max_calls.valueAsNumber,
      files: files.map(({ name, size }) => ({ name, size })),
    });
    const size = 256 * 1024;
    let chain = "";
    for (const [index, file] of files.entries()) {
      chain = await extend(chain, index, file.name, file.size);
      for (let offset = 0; offset < file.size; offset += size) {
        $("#staging").textContent =
          `File ${index + 1} of ${files.length} · ${file.name} · ${count(offset)} of ${count(file.size)} bytes`;
        const hash = await uploadBlock(
          session,
          index,
          offset,
          file.slice(offset, offset + size),
        );
        chain = await extend(chain, index, offset, hash);
      }
    }
    $("#staging").textContent = "Checking files and estimating work…";
    await post("seal", { id: session.id, secret: session.secret, chain });
    location.assign(runURL(session.id));
  } catch (error) {
    notice(error.message);
    $("fieldset").disabled = false;
    $("#staging").textContent = "";
  }
};

function renderFiles(view) {
  $("#coverage").textContent =
    `${count(view.covered)} of ${count(view.documents)} documents read · ${count(view.credited)} of ${count(view.bytes)} original bytes` +
    (["complete", "unresolved"].includes(view.status)
      ? view.native_worker === false
        ? " · Simulated delivery"
        : " · Delivery verified"
      : " · Awaiting final verification");
  $("#meter").max = view.documents || 1;
  $("#meter").value = view.covered;
  // Avoid disturbing keyboard focus or a text selection when polling an unchanged tile.
  const tile = JSON.stringify(view.files);
  if (tile === previousFiles) return;
  previousFiles = tile;
  $("#documents").innerHTML = view.files
    .map((file) => {
      const bytes = file.size
        ? `${count(file.credited)} of ${count(file.size)} bytes`
        : file.complete
          ? "Empty file acknowledged"
          : "Empty file awaiting acknowledgment";
      const gap =
        file.gap && file.size
          ? ` · Missing [${file.gap.map(count).join(", ")})`
          : "";
      return `<div class="file"><strong>Document ${file.id + (view.operation === "evidence" ? 1 : 0)} · ${esc(file.name)}</strong>
      <p>${bytes}${gap}</p>
      ${file.node == null ? "" : `<button class="text" data-node="${file.node}">Trace reading →</button>`}
      ${file.node && evidence ? link("ranges", file.id + 1, "All ranges") : ""}</div>`;
    })
    .join("");
  nextCursor = view.files.at(-1)?.id;
  if (after === -1) pageSize = view.files.length;
  $("#next").hidden = !view.more;
  $("#previous").hidden = after < 0;
}

// Measure just this neighborhood. ResizeObserver also handles zoom and font changes.
function drawEdges() {
  const graph = $(".branches");
  if (!graph) return;
  const box = graph.getBoundingClientRect();
  const current = graph.querySelector("[aria-current]").getBoundingClientRect();
  const paths = [];
  for (const button of graph.querySelectorAll("button:not([aria-current])")) {
    const target = button.getBoundingClientRect();
    const parent = button.closest(".parent");
    const x = (parent ? current.left : current.right) - box.left;
    const y = current.top + current.height / 2 - box.top;
    const endX = (parent ? target.right : target.left) - box.left;
    const endY = target.top + target.height / 2 - box.top;
    const middle = (x + endX) / 2;
    const kind = button.closest("#links") ? "cross" : "branch";
    paths.push(
      `<path class="${kind}" d="M${x},${y} C${middle},${y} ${middle},${endY} ${endX},${endY}"/>`,
    );
  }
  graph.querySelector("svg").innerHTML = paths.join("");
}
const observer = new ResizeObserver(drawEdges);

let previousMap;
function noteStatus(node) {
  if (node.nonanswer === "safety")
    return "Possible refusal citing safety or legality";
  if (node.nonanswer === "context") return "Model says it needs more context";
  if (node.nonanswer) return "Possible model refusal";
  return cap(node.status);
}
function replyWarning(item) {
  return item.nonanswer ? `<p class="note-warning">${esc(noteStatus(item))} · Flagged by wording</p>` : "";
}
function renderMap(view) {
  const rows = view.overview || [];
  const key = JSON.stringify([rows, view.selected, zoom]);
  if (previousMap === key) return;
  previousMap = key;
  const map = $("#map");
  if (!rows.length) {
    map.replaceChildren();
    return;
  }
  const byId = new Map(rows.map((row) => [row.id, { ...row, children: [] }]));
  let root;
  for (const node of byId.values()) {
    const parent = byId.get(node.parent);
    if (parent) parent.children.push(node);
    else root = node;
  }
  let leaves = 0,
    width = 0;
  function layout(node, depth) {
    for (const child of node.children) layout(child, depth + 1);
    node.x = 46 + depth * 122;
    width = Math.max(width, node.x + 46);
    node.y = node.children.length
      ? (node.children[0].y + node.children.at(-1).y) / 2
      : 14 + leaves++ * 26;
  }
  layout(root, 0);
  const edges = [],
    buttons = [];
  function edge(a, b, cross) {
    const x = a.x + 39,
      end = b.x - 39,
      mid = (x + end) / 2;
    const bend = a.x === b.x ? a.x + 75 : mid;
    edges.push(
      `<path ${cross ? `data-node="${b.id}"` : ""} class="${cross ? "cross" : "branch"}" d="M${x},${a.y} C${bend},${a.y} ${bend},${b.y} ${a.x === b.x ? b.x + 39 : end},${b.y}"/>`,
    );
  }
  for (const n of byId.values()) {
    for (const child of n.children) edge(n, child, false);
    for (const id of n.links) {
      const target = byId.get(id);
      if (target && target !== n) edge(n, target, true);
    }
    const label = esc(cap(n.role)) + " #" + n.id;
    buttons.push(`<a href="${runURL(view.id)}&amp;node=${n.id}" data-node="${n.id}" data-status="${esc(n.status)}" ${n.nonanswer ? 'data-warning="true"' : ""} ${n.id === view.selected ? 'aria-current="true"' : ""} transform="translate(${n.x} ${n.y})">
      <title>${label} · ${esc(noteStatus(n))}</title><rect x="-39" y="-10" width="78" height="20" rx="5"/>
      <text text-anchor="middle" y="4">${n.nonanswer ? "! " : ""}${label}</text></a>`);
  }
  const height = leaves * 26 + 2;
  width += 30;
  const scale = zoom / 100;
  const top = map.querySelector(".canvas")?.scrollTop || 0;
  const left = map.querySelector(".canvas")?.scrollLeft || 0;
  const focus =
    document.activeElement?.closest("#map [data-node]")?.dataset.node;
  const flagged = rows.filter((n) => n.nonanswer).length;
  map.innerHTML = `<p>${rows.length === view.total ? "Full tree" : "Selected branch"} · ${count(rows.length)} of ${count(view.total)} nodes · Green means processed · Dashed lines show additional reads</p>
    ${flagged ? `<p class="note-warning"><strong>! ${count(flagged)} of ${count(rows.length)} visible nodes</strong> contain possible refusals or requests for more context. Select a node to read its reply.</p>` : ""}
    <div class="canvas"><svg width="${width * scale}" height="${height * scale}" viewBox="0 0 ${width} ${height}" aria-label="Reading hierarchy">${edges.join("")}${buttons.join("")}</svg></div>`;
  map.querySelector(".canvas").scrollTo(left, top);
  if (focus)
    map
      .querySelector(`a[data-node="${focus}"]`)
      ?.focus({ preventScroll: true });
}

function renderTree(view) {
  renderMap(view);
  $("#root").disabled = view.root == null;
  $("#root").onclick = () => choose(view.root);
  const tile = JSON.stringify([view.selected, view.nodes]);
  if (tile === previousTree) return;
  previousTree = tile;
  observer.disconnect();
  const nodes = new Map(view.nodes.map((node) => [node.id, node]));
  const node = nodes.get(view.selected);
  if (!node) {
    $("#tree").textContent =
      "The tree appears as the controller plans this reading.";
    $("#detail").replaceChildren();
    return;
  }
  function button(key, current = false) {
    const item = nodes.get(key);
    return `<button data-node="${key}" ${current ? 'aria-current="true"' : ""}>
      ${item ? esc(cap(item.role)) : "Node"} #${key}
      ${item ? `<span>${item.nonanswer ? "! " : ""}${esc(noteStatus(item))}</span>` : ""}
    </button>`;
  }
  const links = [...new Set(node.links)];
  $("#tree").innerHTML = `<div class="branches">
      <svg aria-hidden="true"></svg>
      ${node.parent == null ? "" : `<div class="parent">${button(node.parent)}</div>`}
      ${button(node.id, true)}
      <div class="targets">
        ${node.children.map((key) => button(key)).join("")}
        ${links.length ? `<div id="links">Additional reads ${links.map((key) => button(key)).join("")}</div>` : ""}
      </div>
    </div>`;
  observer.observe($(".branches"));
  const open = $("#detail .receipt")?.open;
  $("#detail").innerHTML =
    `<h3>${esc(cap(node.role))} #${node.id} · ${esc(node.status)}</h3>
    ${node.file == null ? "" : `<p>Document ${node.file + (view.operation === "evidence" ? 1 : 0)} · Bytes [${node.start}, ${node.end})</p>`}
    <p>Turn ${count(node.turn + 1)}${node.receipt ? ` · Attempt #${count(node.receipt.attempt)} · ${count(node.receipt.prefill)} prompt tokens` : ""}</p>
    ${node.nonanswer ? `<p class="note-warning"><strong>${esc(noteStatus(node))}</strong> · Flagged by its wording. This is the original model reply. Check the cited sources for the published result.</p>` : evidence && node.summary ? "<p><strong>Preliminary tree finding</strong> · Later checks can change this finding. See the published result above.</p>" : ""}
    <div class="passage">${node.nonanswer ? `<pre>${esc(node.summary)}</pre>` : formatted(node.summary || "No finding yet.")}</div>
    ${node.original != null ? `<details><summary>Original passage</summary><pre class="original"></pre></details>` : ""}
    ${node.receipt ? `<details class="receipt" ${open ? "open" : ""}><summary>Model receipt</summary><pre>${esc(JSON.stringify(node.receipt, null, 2))}</pre></details>` : ""}
    ${evidence ? buttons([link("calls", node.id, "Inspect calls for this node"), node.receipt?.attempt ? callLink({ id: node.receipt.attempt }, "Open receipt") : ""]) : ""}
    <h3>Scratchpad</h3>
    ${evidence && !archived ? link("requests", node.id, "Requests for this node") : ""}
    ${node.messages.map((message, index) => {
      const nonanswer = node.message_warnings?.[index];
      return replyWarning({ nonanswer }) +
        `<p class="passage">${esc(message)}</p>`;
    }).join("") || (evidence && !published ? "" : "<p>No exchanges for this node.</p>")}
    ${node.more_messages ? "<p>Showing the first 16. Open Requests to browse all final replies.</p>" : ""}`;
  if (node.original != null) $("#detail .original").textContent = node.original;
}

function render(view) {
  $("#run").hidden = false;
  $("#goal").textContent = view.goal;
  $("#status").textContent =
    view.status === "ready" ? "Preview" : cap(view.status);
  $("#status").dataset.state = view.status;
  $("#plan").textContent =
    `${view.native_worker === false ? "Scripted model · simulated responses" : view.model} · ${count(view.context)} context tokens · ${count(view.bytes)} bytes · At least ${count(view.bounds?.mandatory_floor ?? view.min_calls)} calls · Limit ${count(view.max_calls)} calls`;
  const stats = view.activity;
  const queued = count(
    Math.max(0, view.total - view.active - view.waiting - view.done),
  );
  const slots = `${stats?.in_flight ?? view.active} of ${view.slots} slots active`;
  $("#tree-work").hidden = $("#scratch-work").hidden = !stats;
  if (stats) {
    $("#work").textContent =
      `Calls · ${slots} · ${count(stats.accepted)} accepted · ${count(view.calls)} used, including probes and retries`;
    $("#tree-work").textContent =
      `Reading tree · ${count(view.done)} of ${count(view.total)} nodes complete · ${queued} queued`;
    $("#scratch-work").textContent =
      `Scratchpad · ${count(stats.pending)} ${stats.unresolved ? "pending · " + count(stats.unresolved) + " unresolved" : "waiting for replies"} · ${count(stats.exchanges)} answered`;
  } else {
    $("#work").textContent =
      `${slots} · ${queued} queued · ${view.waiting} waiting · ${count(view.done)} of ${count(view.total)} instances complete · ${count(view.calls)} calls used`;
  }
  $("#reason").hidden = !view.error;
  $("#reason").textContent = view.error;
  evidence = view.operation === "evidence";
  published = view.status === "complete" && (evidence || view.answer != null);
  archived = evidence && view.version === "evidence-v4";
  const ready = !archived && ["ready", "paused"].includes(view.status);
  $("#authorize").hidden = !ready;
  if (ready) {
    $("#budget").min = Math.max(
      view.min_calls,
      evidence ? view.max_calls : view.calls + view.total - view.done,
    );
    for (const [field, value] of [
      ["seconds", view.max_seconds],
      ["disk", view.max_disk_bytes],
    ]) {
      $("#" + field + "-field").hidden = value == null;
      const input = $("#" + field + "-budget");
      input.required = value != null;
      if (value != null && (!input.value || input.min != value))
        input.value = input.min = value;
    }
    if (view.max_calls !== previousBudget) {
      previousBudget = view.max_calls;
      $("#budget").value = view.max_calls;
    }
    $("#start").textContent =
      view.status === "ready" ? "Start reading" : "Resume reading";
    $("#consent").textContent =
      `Starting or resuming permits Myrmia to send your task and the full text to ${view.endpoint} for tokenization and inference. Use a dedicated local Llama 3 Instruct server. The minimum call count may increase after tokenization or additional reads.`;
  }
  $("#stop").hidden = !active(view.status);
  $("#publication").hidden = !published;
  if (!evidence) {
    $("#answer").innerHTML = formatted(view.answer);
  } else {
    renderEvidence(view, ready);
  }
  $("#diagnostic").hidden = !view.diagnostic;
  if (view.diagnostic) {
    const why = {
      missing_dependency:
        "A required dependency could not be resolved from the supplied text.",
      indeterminate:
        "The evidence does not establish a single supported result.",
      cycle:
        "A circular request could not be grounded in the original documents.",
      disputed: "Competing evidence remains unresolved.",
      insufficient: "The available passages did not establish an answer.",
      incomplete: "The response did not pass the whole-task check.",
    };
    const d = view.diagnostic;
    $("#diagnosis").textContent = [
      why[d.code] || d.code,
      d.kind ? cap(d.kind) + " " + (view.section_decimal ?? d.number) : "",
      d.question && view.format === "report" ? "Section " + d.question : "",
      d.challenges?.length
        ? "Conflicting turns " + d.challenges.join(", ")
        : "",
    ]
      .filter(Boolean)
      .join(" · ");
  }
  if (!view.activity && view.progress?.length) {
    $("#work").textContent +=
      " · Recent calls " +
      view.progress.map((t) => t.role + " " + t.state).join(", ");
  }
  if (view.diagnostic) {
    if (view.diagnostic.dependency) {
      const question = document.createElement("button");
      question.dataset.kind = "history";
      question.dataset.key = view.diagnostic.dependency;
      question.textContent = "Question #" + view.diagnostic.dependency;
      $("#diagnosis").append(document.createElement("br"), question);
    }
    for (const u of view.references) {
      const a = document.createElement("a");
      a.href = runURL(id) + "&node=" + u.node + "&page=source&key=" + u.id;
      a.textContent =
        "Document " + (u.file + 1) + " [" + u.start + ", " + u.end + ")";
      $("#diagnosis").append(document.createElement("br"), a);
    }
  }
  renderFiles(view);
  renderTree(view);
  if (active(view.status) || view.status === "uploading")
    timer = setTimeout(refresh, 1000);
}

let lastView;
async function readTile(sequence) {
  const request = { id, sequence, after, node: selected };
  const base = lastView;
  const result = await post("tile", { ...request, previous: base?.tile });
  if (result.tile?.sequence !== sequence) return post("tile", request);
  for (const [key, tag] of Object.entries(result.tile.tags)) {
    if (Object.hasOwn(result, key)) continue;
    if (
      !base?.tile ||
      base.tile.sequence + 1 !== sequence ||
      base.tile.tags[key] !== tag ||
      !Object.hasOwn(base, key)
    )
      return post("tile", request);
    result[key] = base[key];
  }
  return result;
}

async function refresh() {
  clearTimeout(timer);
  const current = ++generation;
  try {
    const view = await readTile(current);
    if (current !== generation) return;
    lastView = view;
    notice();
    render(view);
  } catch (error) {
    if (current !== generation) return;
    connected(false);
    lastView = null;
    invalidate(error);
    timer = setTimeout(refresh, 4000);
  }
}

function updateLocation() {
  if (selected != null) params.set("node", selected);
  params.set("zoom", zoom);
  history.replaceState(null, "", "?" + params);
  $("#tree").style.fontSize = zoom + "%";
  const svg = $("#map svg");
  if (svg) {
    svg.setAttribute("width", (svg.viewBox.baseVal.width * zoom) / 100);
    svg.setAttribute("height", (svg.viewBox.baseVal.height * zoom) / 100);
    previousMap = null;
  }
}

function choose(node) {
  selected = node;
  updateLocation();
  refresh();
}

$("#run").onclick = (event) => {
  const graphLink = event.target.closest("button[data-kind]");
  if (graphLink) {
    const { kind, key, after } = graphLink.dataset;
    navigate(kind, Number(key) || null, Number(after) || 0);
    return;
  }
  const target = event.target.closest("[data-node]");
  if (target) {
    event.preventDefault();
    choose(Number(target.dataset.node));
    if (target.closest(".file, #turns"))
      $("#trace").scrollIntoView({ block: "start" });
  }
};
$("#minus").onclick = () => {
  zoom = Math.max(70, zoom - 10);
  updateLocation();
};
$("#plus").onclick = () => {
  zoom = Math.min(180, zoom + 10);
  updateLocation();
};
$("#next").onclick = () => {
  after = nextCursor;
  refresh();
};
$("#previous").onclick = () => {
  after = Math.max(-1, after - pageSize);
  refresh();
};

async function control(action, data) {
  clearTimeout(timer);
  ++generation;
  $("#stop").disabled = $("#start").disabled = true;
  try {
    await post(action, { id, ...data });
    await refresh();
  } catch (error) {
    notice(error.message);
    if (action === "stop") timer = setTimeout(refresh, 4000);
  } finally {
    $("#stop").disabled = $("#start").disabled = false;
  }
}
$("#authorize").onsubmit = (event) => {
  event.preventDefault();
  control("start", {
    max_calls: $("#budget").valueAsNumber,
    ...(evidence && {
      max_seconds: $("#seconds-budget").valueAsNumber,
      max_disk_bytes: $("#disk-budget").valueAsNumber,
    }),
  });
};
$("#stop").onclick = () => control("stop");
function save(kind) {
  if (evidence) {
    // The response is an attachment, streamed straight to the browser.
    const a = document.createElement("a");
    a.href = "/api/complete/export?" + new URLSearchParams({ id, kind });
    a.download = "";
    a.click();
  } else {
    post("view", { id })
      .then((view) => {
        if (view.status !== "complete" || view.answer == null)
          throw Error("Result unavailable");
        const link = document.createElement("a");
        link.href = URL.createObjectURL(
          new Blob([view.answer], { type: "text/plain;charset=utf-8" }),
        );
        link.download = "summary.txt";
        link.click();
        setTimeout(() => URL.revokeObjectURL(link.href), 1000);
      })
      .catch((error) => notice(error.message));
  }
}
$("#download").onclick = () => save("markdown");
$("#manifest").onclick = () => save("manifest");
$("#save-diagnostic").onclick = () => save("diagnostic");

const names = {
  events: "Checked events",
  conflicts: "Incompatible relations",
  ranges: "Byte ranges for document",
  issues: "Questions",
  history: "Question history",
  messages: "Exchanges",
  requests: "Scratchpad requests",
  calls: "Calls",
  call: "Call",
  decisions: "Decisions",
  decision: "Decision",
  dissent: "Challenged or unsupported decisions",
  questions: "Searches",
  source: "Original passage",
  relations: "Relations",
  incoming: "Incoming links",
  outgoing: "Outgoing links",
};
const link = (kind, key, label, cursor = 0, style = "") =>
  `<button class="${style}" data-kind="${kind}" data-key="${esc(key)}" data-after="${esc(cursor)}">${esc(label)}</button>`;
const nodeLink = (node) =>
  node
    ? `<button data-node="${esc(node)}">Tree node #${esc(node)}</button>`
    : "";
const callLink = (call, title = "Call") =>
  link(
    "call",
    call.id,
    [title + " #" + call.id, call.role, call.state].filter(Boolean).join(" · "),
  );
const decisionLink = (d) =>
  link(
    "decision",
    d.id,
    "Decision #" + d.id + " · " + d.state,
    0,
    d.state === "SUPPORTED" ? "" : "dissent",
  );
const unitLink = (u) =>
  link(
    "source",
    u.id,
    `Document ${u.file + 1} · ${u.name} · [${u.start}, ${u.end})`,
  );
const buttons = (items) => `<div class="actions">${items.join("")}</div>`;
const group = (title, items) =>
  items.length ? `<h3>${esc(title)}</h3>${buttons(items)}` : "";
const detail = (label, text) =>
  text == null
    ? ""
    : `<details><summary>${esc(label)}</summary><pre>${esc(text)}</pre></details>`;
const paragraph = (text) => (text ? `<p class="passage">${esc(text)}</p>` : "");
const relation = (r) =>
  [
    r.subject,
    r.predicate,
    r.object,
    r.polarity == null ? "" : "polarity " + r.polarity,
    r.scope,
  ]
    .filter(Boolean)
    .join(" · ");
const positions = new Map();
let inspectorStamp;

function renderEvidence(view, ready) {
  const b = view.bounds,
    a = view.activity,
    verification = view.verification;
  $("#resources").hidden = false;
  $("#resources").textContent = [
    cap(view.format) +
      (view.sections ? " · " + count(view.sections) + " sections" : ""),
    view.assurance,
    count(Math.floor(view.context * view.fraction)) +
      " tokens at most for evidence per call",
    b &&
      count(b.used_bytes) +
        " of " +
        count(b.max_disk_bytes) +
        " database bytes",
    b && count(b.max_seconds) + " seconds allowed",
    b && count(b.calls_remaining) + " calls left",
    archived && "Archived reading",
  ]
    .filter(Boolean)
    .join(" · ");
  if (b) {
    const estimate = document.createElement("p");
    estimate.textContent =
      "Estimated calls by phase · " +
      Object.entries(b.phases)
        .map(([phase, range]) => cap(phase) + " " + range.map(count).join("–"))
        .join(" · ") +
      ". " +
      b.warning;
    $("#resources").append(estimate);
    if (ready)
      $("#budget").min = Math.max(Number($("#budget").min), b.mandatory_floor);
  }
  if (ready)
    $("#consent").textContent =
      (view.native_worker === false
        ? "Start runs a scripted test with simulated responses. "
        : "Start authorizes local Llama 3.2 3B inference. Missing weights (about 2 GB) and runtime packages install on demand. The call limit includes probes and checks. Limits apply on this controller. ") +
      proofLabel(view.assurance);
  $("#verification").hidden = !verification;
  if (verification) {
    $("#verification summary").textContent = verification.label
      ? verification.label + " · verification details"
      : "Local receipt replay · verification details";
    $("#verification pre").textContent = JSON.stringify(verification, null, 2);
  }
  $("#ledger").hidden = ready && !view.calls && !view.root;
  $("#ledger-note").textContent = published
    ? (view.native_worker === false
        ? "Support judgments are simulated. "
        : "The model judged support. The controller checked delivery. ") +
      "Input links include context. A decision lists the evidence used for support."
    : "The answer stays private until publication. These links show call status, searches, scratchpad replies and source passages.";
  for (const kind of [
    "relations",
    "issues",
    "messages",
    "requests",
    "conflicts",
  ])
    $('#indexes [data-kind="' + kind + '"]').hidden = archived;
  $("#event-search").hidden = !published || !view.sections;
  $("#live-evidence").hidden = !a || !view.calls;
  if (a) {
    const tile =
      group(
        "Recent calls",
        a.recent.map((t) => callLink(t)),
      ) +
      group("Recent decisions", a.decisions.map(decisionLink)) +
      (a.pending || a.unresolved
        ? link("requests", null, "View requests")
        : "") +
      (a.questions.length
        ? link(
            "questions",
            null,
            "Searches · " +
              a.questions
                .map((q) => "#" + q.id + (q.pending ? " waiting" : " answered"))
                .join(", "),
          )
        : "");
    if (tile !== lastTile) {
      const old = document.activeElement?.closest(
        "#live-evidence button",
      )?.dataset;
      $("#live-evidence").innerHTML = tile;
      if (old)
        Array.from(document.querySelectorAll("#live-evidence button"))
          .find(
            (btn) =>
              btn.dataset.kind === old.kind && btn.dataset.key === old.key,
          )
          ?.focus({ preventScroll: true });
      lastTile = tile;
    }
  }
  if (published) {
    $("#model-warning").hidden = false;
    $("#model-warning").textContent =
      view.native_worker === false
        ? "Scripted test result. These responses are simulated and do not measure model quality."
        : "Delivery was checked. The model can still misinterpret the evidence.";
    $("#download").textContent = "Download " + view.format + ".md";
    $("#manifest").hidden = false;
    loadSections();
  }
  if (params.has("page") && !$("#ledger").hidden) {
    if (!$("#audit").open) $("#audit").open = true;
    else inspect();
  } else if ($("#audit").open) inspect();
}

function invalidate(error) {
  if (evidence) {
    ++sectionGeneration;
    ++inspectorGeneration;
    $("#answer").replaceChildren();
    $("#turns").replaceChildren();
    previousTree = null;
    $("#status").dataset.state = "unavailable";
    $("#status").textContent = "Unavailable";
    $("#coverage").textContent = "Current delivery status unavailable.";
    $("#detail").replaceChildren();
    for (const selector of [
      "#publication",
      "#diagnostic",
      "#verification",
      "#ledger",
    ])
      $(selector).hidden = true;
  }
  notice(error.message);
}

// Sentence boundaries are for navigation only. The controller supplies the
// whole assertion and its decision. Never split or reinterpret the citations.
function sentenceLinks(record) {
  const parts =
    typeof Intl.Segmenter === "function"
      ? Array.from(
          new Intl.Segmenter(undefined, { granularity: "sentence" }).segment(
            record.body,
          ),
          (x) => x.segment.trim(),
        )
      : record.body.split(/(?<=[.?!])\s+/);
  if (parts.length < 2) return "";
  return `<details><summary>Trace a sentence</summary>
    <p>These sentences share one decision for the whole passage.</p>
    ${buttons(parts.map((text) => link("decision", record.decision, text)))}</details>`;
}

const sectionSize = 4;
async function loadSections(focus = false) {
  const cursor = Number(params.get("section")) || 0;
  const token = ++sectionGeneration;
  try {
    const data = await post("evidence", {
      id,
      kind: "sections",
      after: cursor,
      limit: sectionSize,
    });
    if (token !== sectionGeneration) return;
    if (!data.items.length || data.items[0].id !== cursor + 1)
      throw Error("Missing publication page.");
    const body = data.items
      .map((r) => {
        const title =
          r.section && (r.section.start === r.id || r.id === cursor + 1)
            ? `<h3>${esc(r.section.title)}</h3>`
            : "";
        return `<article tabindex="-1">${title}${formatted(r.body)}
        ${buttons([link("decision", r.decision, "Assertion #" + r.id + " · Decision #" + r.decision)])}
        ${sentenceLinks(r)}
        ${group("Sources", r.sources.map(unitLink))}
        ${r.remaining ? link("decision", r.decision, "Show all sources (" + count(r.remaining) + " more)") : ""}</article>`;
      })
      .join("");
    if (
      $("#answer").dataset.cursor !== String(cursor) ||
      !$("#answer").childElementCount
    ) {
      $("#answer").innerHTML = body;
      $("#answer").dataset.cursor = cursor;
    }
    const controls = [];
    if (cursor)
      controls.push(
        link(
          "sections",
          null,
          "Previous assertions",
          Math.max(0, cursor - sectionSize),
        ),
      );
    if (data.next)
      controls.push(link("sections", null, "Next assertions", data.next));
    $("#section-pages").hidden = !controls.length;
    $("#section-pages").innerHTML = controls.join("");
    if (focus) $("#answer article").focus();
  } catch (error) {
    if (token === sectionGeneration) invalidate(error);
  }
}

let eventSearch = "";
$("#event-search").onsubmit = (event) => {
  event.preventDefault();
  // Search text stays local to the inspector and is never added to a URL.
  eventSearch = $("#event-query").value.trim();
  positions.clear();
  navigate("events", null, 0);
};

function navigate(kind, key, cursor) {
  if (kind === "sections") {
    params.set("section", cursor);
    params.delete("page");
    params.delete("key");
    params.delete("cursor");
  } else {
    params.set("page", kind);
    if (key) params.set("key", key);
    else params.delete("key");
    params.set("cursor", cursor);
  }
  history.pushState(null, "", "?" + params);
  if (kind === "sections") {
    $("#audit").open = false;
    loadSections(true);
  } else {
    const alreadyOpen = $("#audit").open;
    $("#audit").open = true;
    if (alreadyOpen) inspect(true);
  }
}
function showRecord(kind, r) {
  if (kind === "source")
    return (
      paragraph(
        `Document ${r.file + 1} · ${r.name} · bytes [${r.start}, ${r.end})`,
      ) +
      '<pre id="source-text"></pre>' +
      detail("SHA-256", r.hash) +
      buttons([
        nodeLink(r.node),
        ...(archived
          ? []
          : [link("relations", r.id, "Relations in this passage")]),
      ])
    );
  if (kind === "call")
    return (
      paragraph(
        `${r.role} · ${r.state} · turn ${r.seq} · generation ${r.generation} · slot ${r.slot + 1} · ${count(r.prefill)} input tokens · ${count(r.generated)} generated`,
      ) +
      paragraph(r.question) +
      replyWarning(r) +
      paragraph(r.finding) +
      buttons([nodeLink(r.node), ...(r.decisions || []).map(decisionLink)]) +
      detail("Exact prompt", r.prompt) +
      detail("Receipt", r.receipt && JSON.stringify(r.receipt, null, 2)) +
      group(
        "Input calls",
        (r.inputs || []).map((t) => callLink(t)),
      ) +
      group("Original inputs", (r.sources || []).map(unitLink))
    );
  if (kind === "decision")
    return (
      paragraph(r.state) +
      paragraph(r.question) +
      paragraph(r.claim) +
      buttons([
        callLink(r.proposal, "Proposal"),
        callLink(r.check, "Support check"),
        ...(r.outputs || []).map((i) =>
          link("sections", null, "Return to assertion #" + i, i - 1),
        ),
      ]) +
      group(
        "Checked premises",
        r.premises.map((t) => callLink(t)),
      ) +
      group("Support", r.sources.map(unitLink))
    );
  return (
    paragraph(relation(r)) +
    buttons([
      unitLink(r.source),
      link("incoming", r.id, "Incoming links"),
      link("outgoing", r.id, "Outgoing links"),
    ])
  );
}

function showItems(kind, items) {
  if (kind === "decision") return "";
  if (kind === "call" || kind === "source")
    return group(
      "Used by",
      items.map((t) => callLink(t)),
    );
  if (!items.length) return "<p>No records on this page.</p>";
  if (kind === "calls") return buttons(items.map((t) => callLink(t)));
  return items
    .map((r) => {
      let body;
      if (kind === "decisions" || kind === "dissent")
        body = decisionLink(r) + paragraph(r.claim);
      else if (kind === "questions")
        body =
          paragraph("Search #" + r.id + " · " + r.question) +
          paragraph(r.reply || "Waiting for a reply") +
          nodeLink(r.source);
      else if (kind === "ranges")
        body =
          paragraph(
            "[" +
              r.start +
              ", " +
              r.end +
              ") · " +
              (r.status === "done" ? "Read" : "Missing · " + r.status),
          ) + buttons([nodeLink(r.id), link("calls", r.id, "Inspect calls")]);
      else if (kind === "conflicts")
        body = buttons([
          link("outgoing", r.src, "Relation #" + r.src),
          link("incoming", r.dst, "Incompatible with #" + r.dst),
          r.call ? callLink(r.call) : "",
        ]);
      else if (kind === "issues")
        body =
          buttons([
            link(
              "history",
              r.id,
              "Question #" + r.id + " · " + r.kind + " · " + r.status,
            ),
            r.call ? callLink(r.call) : "",
          ]) + paragraph(r.question);
      else if (kind === "history")
        body =
          paragraph("Revision " + r.revision + " · " + r.state) +
          buttons([
            r.call ? callLink(r.call) : "",
            ...r.parents.map((t) => callLink(t, "Input")),
          ]);
      else if (kind === "events")
        body =
          paragraph(r.finding) +
          buttons([
            unitLink(r.unit),
            callLink(r.note, "Event note"),
            callLink(r.verdict, "Source check"),
            nodeLink(r.unit.node),
          ]);
      else if (kind === "requests")
        body =
          paragraph(r.command + " #" + r.id + " · " + r.status) +
          paragraph(r.question) +
          replyWarning(r) +
          (r.reply != null ? paragraph((r.final_reply ? "Final reply · " : "Reply · ") + r.reply) : "") +
          buttons([
            nodeLink(r.node),
            r.source && r.source !== r.node ? nodeLink(r.source) : "",
          ]);
      else if (kind === "messages")
        body =
          paragraph("Request · " + (r.question ?? "Withheld")) +
          replyWarning(r) +
          paragraph("Reply " + r.position + " · " + (r.reply ?? "Withheld")) +
          buttons([
            callLink(r.subscriber, "Subscriber"),
            nodeLink(r.subscriber.node),
            callLink(r.answer, "Reply"),
            nodeLink(r.answer.node),
          ]);
      else if (kind === "relations")
        body =
          link("outgoing", r.id, "Relation #" + r.id) + paragraph(relation(r));
      else {
        const next = kind === "incoming" ? r.src : r.dst;
        body = buttons([
          link(kind, next, r.kind + " · Relation #" + next),
          r.call ? callLink(r.call) : "",
        ]);
      }
      return "<article>" + body + "</article>";
    })
    .join("");
}

async function inspect(focus = false) {
  const kind = params.get("page") || "calls",
    key = Number(params.get("key")) || null,
    cursor = Number(params.get("cursor")) || 0;
  const token = ++inspectorGeneration;
  try {
    const query = kind === "events" ? eventSearch : "";
    const data = await post("evidence", {
      id,
      kind,
      key,
      after: cursor,
      query,
    });
    if (token !== inspectorGeneration) return;
    const title = names[kind] + (key ? " #" + key : "");
    const stamp = JSON.stringify([title, data, cursor]);
    if (inspectorStamp !== stamp || !$("#turns").childElementCount) {
      inspectorStamp = stamp;
      $("#page-name").textContent = title;
      $("#turns").innerHTML =
        (data.record ? showRecord(kind, data.record) : "") +
        showItems(kind, data.items || []);
      if (kind === "source") $("#source-text").textContent = data.record.text;
      const controls = [];
      if (cursor)
        controls.push(
          link(
            kind,
            key,
            positions.has([kind, key, cursor].join())
              ? "Previous page"
              : "First page",
            positions.get([kind, key, cursor].join()) || 0,
          ),
        );
      if (data.next) {
        if (positions.size >= 128)
          positions.delete(positions.keys().next().value);
        positions.set([kind, key, data.next].join(), cursor);
        controls.push(link(kind, key, "Next page", data.next));
      }
      $("#page-controls").innerHTML = controls.join("");
      for (const button of document.querySelectorAll("#indexes button")) {
        if (button.dataset.kind === kind)
          button.setAttribute("aria-current", "true");
        else button.removeAttribute("aria-current");
      }
    }
    if (focus) $("#page-name").focus();
  } catch (error) {
    if (token !== inspectorGeneration) return;
    inspectorStamp = null;
    $("#turns").textContent = error.message;
    $("#page-controls").replaceChildren();
    if (published || !$("#diagnostic").hidden) invalidate(error);
  }
}
$("#audit").ontoggle = () => {
  if ($("#audit").open) inspect(true);
  else if (params.has("page")) {
    for (const k of ["page", "cursor", "key"]) params.delete(k);
    history.replaceState(null, "", "?" + params);
  }
};
window.addEventListener("popstate", () => {
  params = new URLSearchParams(location.search);
  selected = params.has("node") ? Number(params.get("node")) : null;
  zoom = Math.min(180, Math.max(70, Number(params.get("zoom")) || 100));
  if (!params.has("page")) $("#audit").open = false;
  updateLocation();
  refresh();
});

if (id) {
  $("#setup").hidden = true;
  $("#new").hidden = false;
  updateLocation();
  refresh();
} else {
  setup().catch((error) => {
    connected(false);
    notice(error.message);
  });
}
