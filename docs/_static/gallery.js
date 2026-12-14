(() => {
  const root = document.querySelector("#gallery-viewer");
  if (!root) return;
  const examples = JSON.parse(
    document.querySelector("#gallery-data").dataset.examples,
  );
  const add = (parent, tag, txt, cls) => {
    const el = document.createElement(tag);
    if (txt) el.textContent = txt;
    if (cls) el.className = cls;
    parent.append(el);
    return el;
  };
  function prose(parent, item, key, cls = "g-prose") {
    const el = add(parent, "div", "", cls);
    // Only Sphinx-generated fields. Markdown-it disables embedded HTML.
    if (item[key + "Html"]) el.innerHTML = item[key + "Html"];
    else el.textContent = item[key] || "";
    return el;
  }
  function button(parent, label, fn, cls) {
    const b = add(parent, "button", label, cls);
    b.type = "button";
    b.onclick = fn;
    return b;
  }
  function controls(parent, label, choices, fn) {
    const row = add(parent, "div", "", "g-tabs");
    row.setAttribute("role", "group");
    row.setAttribute("aria-label", label);
    const select = (i) => {
      [...row.children].forEach((b, n) =>
        b.setAttribute("aria-pressed", n === i),
      );
      fn(i);
    };
    choices.forEach((label, i) => button(row, label, () => select(i)));
    return select;
  }
  function disclosure(parent, title, item, key = "text") {
    if (!item[key]) return;
    const details = add(parent, "details");
    add(details, "summary", title);
    if (item[key + "Html"]) prose(details, item, key);
    else add(details, "pre", item[key]);
  }
  function preview(parent, item, label) {
    if (!item.image) return;
    const zoom = button(
      parent,
      "",
      () => {
        const dialog = add(root, "dialog", "", "g-zoom");
        button(dialog, "Close image", () => dialog.close());
        dialog.append(pic.cloneNode());
        dialog.onclose = () => dialog.remove();
        dialog.onclick = (e) => {
          if (e.target === dialog) dialog.close();
        };
        dialog.showModal();
      },
      "g-shot",
    );
    zoom.setAttribute("aria-label", "Enlarge " + label + " preview");
    const pic = add(zoom, "img");
    pic.alt = label + " in Chromium";
    pic.src = "_static/gallery/" + item.image + ".png";
    pic.width = 870;
    pic.height = 755;
  }
  const score = (v) =>
    v.checks.filter((c) => c[1]).length + " / " + v.checks.length;
  const nav = add(root, "nav", "", "g-nav");
  nav.setAttribute("aria-label", "Select a project");
  const card = add(root, "section", "", "g-card");
  // A focused sandbox does not bubble keyboard events to the docs page.
  // A book link opens a parent confirmation. The untrusted frame cannot
  // open windows or provide a destination outside the bundled editions.
  const editions = new Set([
    55, 54, 486, 420, 485, 517, 955, 956, 957, 958, 959, 960, 419, 961,
  ]);
  function editionPrompt(id) {
    if (!editions.has(id) || root.querySelector("dialog[open]")) return;
    const dialog = add(root, "dialog", "", "g-edition");
    add(dialog, "h3", "Read the full book");
    const a = add(dialog, "a", "Project Gutenberg · Edition " + id + " ↗");
    a.href = "https://www.gutenberg.org/ebooks/" + id;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    button(dialog, "Close", () => dialog.close());
    dialog.onclose = () => dialog.remove();
    dialog.showModal();
  }
  const bookLinks = `<script>addEventListener("click", e => {
    const link = e.target.closest("a[href]");
    if (!link || link.hostname !== "www.gutenberg.org") return;
    e.preventDefault();
    parent.postMessage({edition: Number(link.pathname.split("/").pop())}, "*");
  },true)</script>`;
  window.addEventListener("message", (event) => {
    const current = card.querySelector("iframe");
    if (
      current?.dataset.project === "ozatlas" &&
      event.source === current.contentWindow
    )
      editionPrompt(event.data?.edition);
    const frame = card.querySelector(".g-large iframe");
    if (
      frame &&
      event.source === frame.contentWindow &&
      event.data === "myrmia:close-preview"
    ) {
      card.querySelector(".g-expand").click();
    }
  });
  const cache = new Map();
  let resize;
  const showProject = (ex) => {
    resize?.disconnect();
    card.replaceChildren();
    const state = cache.get(ex) || {
      tab: 0,
      step: 0,
      version: ex.default || ex.versions[0].name,
    };
    cache.set(ex, state);
    add(
      card,
      "div",
      "Featured" + "   /   " + ex.kind + "   /   " + ex.model,
      "g-meta",
    );
    const top = add(card, "div", "", "g-top");
    add(top, "h2", ex.title);
    const tabs = add(top, "div");
    prose(card, ex, "description");
    const paths = {
      split: "Split the work",
      single: "One author",
      fallback: "One author by fallback",
    };
    button(
      card,
      "Planner · " + paths[ex.decision.route] + " →",
      () => go(1),
      "g-choice",
    );
    const content = add(card, "div", "", "g-body");
    const versions = ex.versions;
    const stages = ex.flow.flat();
    function reveal(el) {
      el.tabIndex = -1;
      el.focus({ preventScroll: true });
      el.scrollIntoView({ block: "start", behavior: "instant" });
    }
    function go(n) {
      state.step = n;
      tab(1);
      reveal(content.querySelector(".g-pane"));
    }
    function view(name) {
      state.version = name;
      tab(0);
      reveal(content);
    }
    function play() {
      const bar = add(content, "div", "", "g-bar");
      const caseView = add(content, "div", "", "g-play");
      const info = add(caseView, "div", "", "g-notice");
      const stage = add(caseView, "div", "", "g-screen");
      let back;
      const hidden = [];
      const show = controls(
        bar,
        "Preview version",
        versions.map((v) => v.name),
        (i) => {
          const v = versions[i];
          state.version = v.name;
          stage.replaceChildren();
          info.replaceChildren();
          add(info, "strong", score(v) + " checks");
          add(info, "span", v.calls);
          add(
            info,
            "span",
            v.status ||
              (v.name === "One call" ? "Direct response" : "Recorded result"),
          );
          const frame = add(stage, "iframe");
          frame.dataset.project = ex.id;
          frame.title = ex.title + " · " + v.name;
          frame.setAttribute("sandbox", "allow-scripts allow-downloads");
          frame.referrerPolicy = "no-referrer";
          frame.srcdoc =
            "<!doctype html><meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; media-src data: blob:; base-uri 'none'; form-action 'none'\">" +
            "<script>addEventListener('keydown',e=>{if(e.key==='Escape')parent.postMessage('myrmia:close-preview','*')})</script>" +
            (ex.id === "ozatlas" ? bookLinks : "") +
            v.source;
        },
      );
      const expand = button(
        bar,
        "Expand ↗",
        () => {
          const wide = content.classList.toggle("g-large");
          expand.textContent = wide ? "Close preview" : "Expand ↗";
          expand.setAttribute("aria-expanded", wide);
          if (wide) {
            back = window.scrollY;
            for (
              let el = content;
              el !== document.body;
              el = el.parentElement
            ) {
              for (const sibling of el.parentElement.children) {
                if (sibling !== el && !sibling.inert) {
                  sibling.inert = true;
                  hidden.push(sibling);
                }
              }
            }
            expand.focus({ preventScroll: true });
          } else {
            hidden.splice(0).forEach((el) => {
              el.inert = false;
            });
            window.scrollTo({ top: back, behavior: "instant" });
          }
        },
        "g-expand",
      );
      expand.setAttribute("aria-expanded", "false");
      content.onkeydown = (e) => {
        if (e.key === "Escape" && content.classList.contains("g-large"))
          expand.click();
      };
      show(
        Math.max(
          0,
          versions.findIndex((v) => v.name === state.version),
        ),
      );
      const caption = add(content, "div", "", "g-tip");
      add(caption, "strong", "What to notice");
      prose(caption, ex, "takeaway");
      button(caption, "Follow the build →", () => {
        state.step = 0;
        tab(1);
        reveal(tabs);
      });
    }
    function walk() {
      const wrap = add(content, "div", "", "g-walk");
      const map = add(wrap, "div", "", "g-map");
      const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      svg.setAttribute("aria-hidden", "true");
      map.append(svg);
      const pane = add(wrap, "div", "", "g-pane");
      const actions = add(pane, "div", "", "g-travel");
      const detail = add(pane, "div", "", "g-detail");
      const back = button(actions, "← Back", () => move(state.step - 1));
      const counter = add(actions, "span");
      counter.setAttribute("aria-live", "polite");
      const next = button(actions, "Next →", () => move(state.step + 1));
      const nodes = [];
      const edges = [];
      let last = [];
      for (const group of ex.flow) {
        const row = add(map, "div", "", "g-row");
        const current = [];
        for (const node of group) {
          const n = nodes.length;
          const b = button(
            row,
            node.label,
            () => {
              move(n);
              const rect = actions.getBoundingClientRect();
              if (
                wrap.clientWidth < 630 ||
                rect.top < 65 ||
                rect.bottom + 145 > innerHeight
              )
                reveal(pane);
            },
            "g-node g-" + node.state,
          );
          b.setAttribute("aria-label", "Step " + (n + 1) + " · " + node.label);
          nodes.push(b);
          current.push(n);
          const parents = node.parents ?? last;
          for (const from of parents) edges.push([from, n]);
        }
        last = current;
      }
      function draw() {
        const rect = map.getBoundingClientRect();
        if (!rect.width) return;
        svg.replaceChildren();
        const active = new Set([state.step]);
        for (const [a, b] of [...edges].reverse())
          if (active.has(b)) active.add(a);
        for (const [a, b] of edges) {
          const from = nodes[a].getBoundingClientRect(),
            to = nodes[b].getBoundingClientRect();
          const x = from.left + from.width / 2 - rect.left,
            y = from.bottom - rect.top;
          const u = to.left + to.width / 2 - rect.left,
            v = to.top - rect.top;
          const mid = (y + v) / 2;
          const outer = stages[a].state === "solo" && b === stages.length - 1;
          const left = to.left - rect.left,
            center = v + to.height / 2;
          const line = outer
            ? `M${from.left - rect.left},${y - from.height / 2}H8V${center}H${left}`
            : `M${x},${y} C${x},${mid} ${u},${mid} ${u},${v}`;
          const arrow = outer
            ? `M${left - 5},${center - 3}l4,3 -4,3`
            : `M${u - 3},${v - 5}l3,4 3,-4`;
          const path = document.createElementNS(svg.namespaceURI, "path");
          path.setAttribute("d", line + " " + arrow);
          if (active.has(b)) path.classList.add("g-on");
          svg.append(path);
        }
      }
      function move(i) {
        const stage = stages[i];
        if (!stage) return;
        state.step = i;
        nodes.forEach((b, n) => b.setAttribute("aria-pressed", n === i));
        back.disabled = !i;
        next.disabled = i === nodes.length - 1;
        counter.textContent = i + 1 + " / " + nodes.length;
        detail.replaceChildren();
        const labels = {
          fail: "Failure",
          solo: "Direct response",
          decision: "Automatic planning",
          human: "Reviewer guidance",
          warn: "Incomplete",
          ok: "Verified",
          end: "Decision",
          work: "Team",
          input: "Shared input",
        };
        add(
          detail,
          "div",
          [stage.lane, labels[stage.state]].filter(Boolean).join(" / "),
          "g-meta",
        );
        add(detail, "h3", stage.label);
        if (stage.state === "decision") {
          const box = add(detail, "div", "", "g-route");
          add(box, "strong", paths[ex.decision.route]);
          prose(box, ex.decision, "note");
        }
        prose(detail, stage, "commentary");
        if (!i) prose(detail, ex, "prompt", "g-prompt");
        preview(detail, stage, stage.label);
        if (stage.version) {
          const v = ex.versions.find((v) => v.name === stage.version);
          add(detail, "p", v.calls + " · " + score(v) + " checks", "g-sub");

          button(detail, "Open " + v.name + " ↗", () => view(v.name));
          if (v.afterword)
            disclosure(detail, "Notes after the page", v, "afterword");
          if (stage.state === "solo")
            disclosure(detail, "Inspect direct page", v, "source");
        }
        for (const id of stage.steps) {
          const s = ex.steps[id];
          const item = add(detail, "section", "", "g-step");
          add(item, "h4", s.title);
          prose(item, s, "note");
          disclosure(item, s.code ? "Inspect source" : "Inspect output", s);
        }
        if (stage.state === "end")
          button(detail, "Compare the evidence →", () => {
            tab(2);
            reveal(tabs);
          });
        detail.scrollTop = 0;
        draw();
      }
      resize = new ResizeObserver(draw);
      resize.observe(map);

      move(state.step);
    }
    function compare() {
      const lead = add(content, "div", "", "g-tip");
      add(lead, "strong", "The trade-off");
      prose(lead, ex, "takeaway");
      const grid = add(content, "div", "", "g-results");
      for (const v of ex.versions) {
        const col = add(grid, "section", "", "g-result");
        add(col, "h3", v.name);
        add(col, "strong", score(v) + " checks · " + v.calls);
        if (v.tokens)
          add(
            col,
            "p",
            v.tokens.toLocaleString("en-US") + " reported tokens",
            "g-sub",
          );
        preview(col, v, v.name);
        prose(col, v, "note");
        button(col, "Try " + v.name, () => view(v.name));
        const n = stages.findIndex((s) => s.version === v.name);
        if (n >= 0) button(col, "See path", () => go(n));
        if (v.afterword) disclosure(col, "Model notes", v, "afterword");
        const checks = add(col, "details");
        add(checks, "summary", "Browser checks");
        for (const [label, passed] of v.checks)
          add(
            checks,
            "div",
            (passed ? "✓  " : "×  ") + label,
            passed ? "g-pass" : "g-miss",
          );
        disclosure(col, "Page source", v, "source");
        disclosure(col, "Original response", v, "raw");
        add(col, "small", "SHA-256 · " + v.sha256);
      }

      add(
        content,
        "p",
        "Both paths start from the same brief. The team also gets a supplied plan and interface specifications. The walkthrough identifies additional guidance and repairs. Counts cover reported model inputs and outputs for each build. They exclude the separate planning experiment, missing usage and work by independent reviewers.",
        "g-sub",
      );
      add(
        content,
        "p",
        "Checks describe recorded observations. A stopped test covers fewer cases. Compare the actual behavior and visual design before choosing a version.",
        "g-sub",
      );
    }
    const tab = controls(
      tabs,
      "Project view",
      ["Try it", "Walkthrough", "Compare"],
      (i) => {
        state.tab = i;
        resize?.disconnect();
        content.classList.remove("g-large");
        content.replaceChildren();
        [play, walk, compare][i]();
      },
    );
    tab(state.tab);
  };
  const select = controls(
    nav,
    "Projects",
    examples.map((ex) => ex.title),
    (i) => {
      card.querySelector(".g-expand[aria-expanded=true]")?.click();
      showProject(examples[i]);
      const hash = "#" + examples[i].id;
      if (location.hash !== hash && location.protocol !== "file:")
        history.replaceState(null, "", hash);
    },
  );
  const byHash = () =>
    examples.findIndex((ex) => "#" + ex.id === location.hash);
  window.addEventListener("hashchange", () => {
    const i = byHash();
    if (i >= 0) select(i);
  });
  select(Math.max(0, byHash()));
})();
