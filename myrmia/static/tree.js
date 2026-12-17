// The scheduler owns one tree. Additional reads are edges, never duplicate subtrees.
export function topology(tasks) {
  const nodes = new Map(
    tasks.map((t) => [t.id, { t, children: [], incoming: [], outgoing: [] }]),
  );
  const root = [...nodes.values()].find((n) => n.t.root);
  const extra = new Map();
  for (const node of nodes.values()) {
    const t = node.t;
    const parent = nodes.get(t.parent_id);
    if (parent) {
      node.parent = parent;
      parent.children.push(node);
    }
    const connect = (id, label) => {
      const source = nodes.get(id);
      if (!source || source === node) return;
      const key = JSON.stringify([id, t.id]);
      if (!extra.has(key)) {
        const edge = { source, target: node, labels: new Set() };
        extra.set(key, edge);
        node.incoming.push(edge);
        source.outgoing.push(edge);
      }
      extra.get(key).labels.add(label);
    };
    if (t.digest) connect(t.digest, "Shared summary");
    for (const link of t.source_links || [])
      connect(link.node, link.labels.join(", "));
    const recent = t.events.findLast((e) => e.type === "evidence_packed");
    for (const e of t.events) {
      if (recent && recent.attempt !== e.attempt) continue;
      if (e.type === "document_lookup") {
        const key = t.run_id + ":" + e.node;
        connect(
          nodes.has(key) ? key : /^doc-000000-\d+$/.test(e.node)
            ? root?.t.id : key.replace(/-\d+$/, ""),
          e.version ? "Summary lookup" : "Passage lookup",
        );
      }
      if (e.type === "document_scan")
        for (const id of e.producers || []) connect(id, "Summary search");
    }
  }
  for (const node of nodes.values())
    node.children.sort((a, b) => a.t.id.localeCompare(b.t.id));
  return { root, nodes, extra: [...extra.values()] };
}

function caption(node) {
  const t = node.t,
    doc = t.documentInfo;
  const seq = t.id.match(/:doc-0*(\d+)$/)?.[1];
  if (t.root) return "Root";
  if (!doc) return t.title;
  const stage =
    doc.stage === "Merge" && doc.pass === 2
      ? "Reconcile"
      : doc.stage || (doc.level ? "Merge" : "Read");
  return stage + (seq ? " " + seq : "");
}

export function drawTree(graph, current, path, esc) {
  const { root, nodes, extra } = graph;
  const step = 166;
  let row = 86;
  for (const n of nodes.values()) {
    n.spans =
      n.t.documentInfo?.spans || JSON.parse(n.t.paged || "{}").spans || [];
    if (n.t.documentInfo?.stage === "Revisit") n.spans = [];
    if (n.children.length) row = Math.max(row, 86 + 20 * n.spans.length);
  }
  let leaves = 0,
    height = 0;
  function layout(n, level) {
    n.y = level * row + 31;
    if (n.children.length) {
      for (const child of n.children) layout(child, level + 1);
      n.x = (n.children[0].x + n.children.at(-1).x) / 2;
    } else {
      n.x = (leaves++ + 0.5) * step;
    }
    height = Math.max(height, n.y + 33 + 20 * n.spans.length);
  }
  layout(root, 0);
  const width = leaves * step;
  const shorten = (s, len) => (s.length > len ? s.slice(0, len - 1) + "…" : s);
  const branches = [],
    boxes = [];
  for (const n of nodes.values()) {
    const { t, x, y } = n;
    if (n.parent) {
      const p = n.parent,
        base = p.y + 23 + (p.spans.length ? 5 + p.spans.length * 20 : 0),
        mid = (y - 23 + base) / 2;
      branches.push(
        `<path class="branch${[t, p.t].includes(current) ? " adjacent" : ""}" d="M${p.x} ${base} C${p.x} ${mid + 8} ${x} ${mid - 8} ${x} ${y - 23}"/>`,
      );
    }
    const sub = t.root
      ? "Answer"
      : n.children.length
        ? n.children.length + (n.children.length === 1 ? " child" : " children")
        : t.documentInfo?.spans?.length
          ? `${t.documentInfo.spans.length} passage${t.documentInfo.spans.length === 1 ? "" : "s"}`
          : t.documentInfo?.file || t.role;
    const name = caption(n);
    boxes.push(`<g transform="translate(${x},${y})"><a class="tree-node ${t.status} ${current === t ? "picked" : ""}" href="${path(t)}" aria-label="${esc(name + " · " + t.title + " · " + t.phase)}">
      <title>${esc(t.title + " · " + t.phase)}</title><rect x="-69" y="-23" width="138" height="46" rx="8"/><circle cx="-56" cy="-7" r="4"/>
      <text x="-46" y="-3">${esc(shorten(name, 14))}</text><text class="node-sub" x="-57" y="13">${esc(shorten(sub, 19))}</text></a>
      ${n.spans.map((s, i) => `<a class="tree-source" href="${path(t)}/${i + 1}" aria-label="${esc(s.file)} bytes ${s.start}–${s.end}"><title>${esc(s.file)} · [${s.start}, ${s.end})</title><rect x="-63" y="${30 + i * 20}" width="126" height="18" rx="4"/><text x="-57" y="${43 + i * 20}">${esc(shorten(s.file, 18))}</text></a>`).join("")}
    </g>`);
  }
  const levels = new Map();
  for (const node of nodes.values()) {
    if (!levels.has(node.y)) levels.set(node.y, []);
    levels.get(node.y).push(node.x);
  }
  for (const centers of levels.values()) centers.sort((x, y) => x - y);
  function gutter(y, x, direction) {
    const centers = levels.get(y);
    if (!centers) return x;
    // Locate the nearest occupied column on this level.
    let lo = 0,
      hi = centers.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (centers[mid] < x) lo = mid + 1;
      else hi = mid;
    }
    const center = centers[lo] ?? Infinity,
      previous = centers[lo - 1] ?? -Infinity;
    const closest = center - x < x - previous ? center : previous;
    return Math.abs(x - closest) < 77
      ? closest + 77 * (Math.sign(x - closest) || direction)
      : x;
  }
  const cross = extra
    .map(({ source: a, target: b, labels }) => {
      const picked = [a.t, b.t].includes(current);
      const sign = a.x <= b.x ? 1 : -1;
      const description =
        a.t.title + " → " + b.t.title + " · " + [...labels].join(", ");
      let d;
      if (a.y === b.y) {
        const mid = (a.x + b.x) / 2;
        d = `M${a.x + sign * 42} ${a.y - 23} Q${mid} ${a.y - 76} ${b.x - sign * 42} ${b.y - 23}`;
      } else {
        const offset = a.y < b.y ? 1 : -1;
        const sy = a.y + offset * 23,
          ty = b.y - offset * 23;
        const y = ty - offset * 24;
        // Route longer links through the gutter beside intermediate levels.
        if (Math.abs(a.y - b.y) > row) {
          d = `M${a.x + sign * 48} ${sy}`;
          let last = a.x + sign * 48;
          const depth = (b.y - a.y) / row;
          for (let level = offset; level !== depth; level += offset) {
            const mid = a.y + level * row;
            const lane = gutter(mid, a.x + ((b.x - a.x) * level) / depth, sign);
            d += ` C${last} ${mid - offset * 40} ${lane} ${mid - offset * 48} ${lane} ${mid - offset * 28} V${mid + offset * 28}`;
            last = lane;
          }
          d += ` Q${last} ${y} ${b.x - sign * 48} ${ty}`;
        } else
          d = `M${a.x + sign * 43} ${sy} C${a.x + sign * 78} ${y} ${b.x - sign * 70} ${y} ${b.x - sign * 42} ${ty}`;
      }
      return `<a class="tree-cross${picked ? " adjacent" : ""}" href="${path(current === a.t ? b.t : a.t)}" aria-label="${esc(description)}"><title>${esc(description)}</title><path d="${d}" marker-end="url(#tip-${esc(root.t.run_id)})"/></a>`;
    })
    .join("");
  return `<div class="tree-canvas" data-tree="${esc(root.t.run_id)}">
    <div class="tree-tools"><b>Parse tree · ${nodes.size}</b><span class="key-solid">Children</span>
    <button data-action="tree-links" aria-pressed="true" title="Toggle additional evidence connections">${extra.length} cross-links</button>
    <button data-action="tree-out" aria-label="Zoom out">−</button>
    <button data-action="tree-fit">Fit</button>
    <button data-action="tree-in" aria-label="Zoom in">+</button></div>
    <div class="tree-window" tabindex="0" aria-label="Pan the document tree">
    <svg role="group" aria-label="Full document parse" viewBox="0 0 ${width} ${height}" width="${width}" height="${height}">
    <defs><marker id="tip-${esc(root.t.run_id)}" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto"><path d="M0 0 L6 3 L0 6Z" fill="#ad3867"/></marker></defs>
    ${branches.join("")}${cross}${boxes.join("")}</svg></div>
    <div class="tree-key"><span>● Done</span><span>● Running</span><span>● Waiting</span><span>● Stopped</span><span>Select a node or passage</span></div></div>`;
}

// Keep zoom, pan and edge visibility while SSE replaces live status and summaries.
const settings = new Map();
export function resizeTrees() {
  for (const box of document.querySelectorAll(".tree-canvas")) {
    const id = box.dataset.tree;
    if (!settings.has(id))
      settings.set(id, { scale: null, edges: true, left: 0, top: 0 });
    const controls = settings.get(id);
    const win = box.querySelector(".tree-window"),
      svg = win.querySelector("svg");
    const size = svg.viewBox.baseVal;
    const fit = Math.min(
      win.clientWidth / size.width,
      win.clientHeight / size.height,
    );
    const scale = controls.scale ?? Math.min(1.25, fit);
    svg.setAttribute("width", size.width * scale);
    svg.setAttribute("height", size.height * scale);
    box.classList.toggle("no-links", !controls.edges);
    box
      .querySelector("[data-action=tree-links]")
      .setAttribute("aria-pressed", String(controls.edges));
    win.scrollTo(controls.left, controls.top);
    win.onscroll = () => {
      controls.left = win.scrollLeft;
      controls.top = win.scrollTop;
    };
    box.onclick = (e) => {
      const action = e.target.closest("button")?.dataset.action;
      if (!action) return;
      if (action === "tree-links") controls.edges = !controls.edges;
      else {
        const k =
          action === "tree-fit"
            ? fit
            : Math.max(
                Math.min(1.25, fit),
                Math.min(3, scale * (action === "tree-in" ? 1.5 : 1 / 1.5)),
              );
        controls.scale = action === "tree-fit" ? null : k;
        controls.left = Math.max(
          0,
          ((win.scrollLeft + win.clientWidth / 2) * k) / scale -
            win.clientWidth / 2,
        );
        controls.top = Math.max(
          0,
          ((win.scrollTop + win.clientHeight / 2) * k) / scale -
            win.clientHeight / 2,
        );
      }
      resizeTrees();
    };
  }
}
