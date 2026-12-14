(() => {
  const el = (id) => document.getElementById(id);
  const fmt = (n) => n.toLocaleString("en-US");
  const pct = (n) => (100 * n).toFixed(1) + "%";
  const usd = (n) => "$" + n.toFixed(5);
  const write = (id, text) => {
    el(id).textContent = text;
  };
  const sum = (rows, key) => rows.reduce((n, row) => n + row[key], 0);

  // Model types stay visible alongside the text. The bird marks coordination.
  const icons = {
    small: "M5 6 12 2 19 6 12 10Z M5 6V14L12 18 19 14V6 M12 10V18",
    large: "M2 6 12 1 22 6 12 11Z M2 11 12 16 22 11 M2 16 12 21 22 16",
    cloud: "M6 19a5 5 0 0 1-1-10 7 7 0 0 1 13.5 1A4.5 4.5 0 0 1 18 19Z",
    server: "M3 3H21V10H3Z M3 14H21V21H3Z M7 6H8 M7 17H8",
  };

  function modelLabel(label, models) {
    const name = document.createElement("span");
    name.className = "model-label";
    const marks = document.createElement("span");
    marks.className = "model-marks";
    marks.setAttribute("aria-hidden", "true");
    for (const model of models) {
      if (model === "myrmia") {
        const bird = document.createElement("span");
        bird.className = "bird";
        marks.append(bird);
        continue;
      }
      const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      const path = document.createElementNS(svg.namespaceURI, "path");
      svg.setAttribute("viewBox", "0 0 24 24");
      svg.setAttribute("class", model);
      path.setAttribute("d", icons[model]);
      svg.append(path);
      marks.append(svg);
    }
    const text = document.createElement("span");
    text.textContent = label;
    name.append(marks, text);
    return name;
  }

  if (el("model-key")) {
    for (const [model, label] of Object.entries({
      small: "Small local model",
      large: "Large local model",
      cloud: "Paid API",
      server: "GPU server",
      myrmia: "Myrmia",
    })) {
      el("model-key").append(modelLabel(label, [model]));
    }
  }

  function bars(id, rows, total, format = null) {
    el(id).replaceChildren(
      ...rows.map(([label, count, color, models]) => {
        const row = document.createElement("div");
        const name = modelLabel(label, models);
        const value = document.createElement("strong");
        value.textContent = format
          ? format(count)
          : count + "/" + total + " · " + pct(count / total);
        const track = document.createElement("div");
        track.className = "track";
        track.setAttribute("aria-hidden", "true");
        const fill = document.createElement("div");
        fill.style.width = (100 * count) / total + "%";
        fill.className = color;
        track.append(fill);
        row.append(name, value, track);
        return row;
      }),
    );
  }

  function reviews() {
    // Read the displayed table so the chart and the offline figures stay in sync.
    const table = document.querySelector("table.review-results");
    const picker = el("review-metric");
    const metrics = [
      [
        "Accuracy",
        "Qwen alone was most accurate. Asking Qwen to settle disagreements fixed seven of Llama’s mistakes.",
      ],
      [
        "Qwen calls",
        "The mixed plan sent 35 reviews to Qwen. They came from 11 different batches, so it needed 11 calls.",
      ],
      [
        "All model calls",
        "The mixed plan needed 48 Llama calls and 11 Qwen calls.",
      ],
      [
        "Qwen tokens",
        "Checking only disputed reviews cut Qwen’s token use by 78%.",
      ],
      [
        "Total tokens",
        "Llama alone used the fewest tokens. Running both Llama attempts plus Qwen checks used the most.",
      ],
      [
        "Time in seconds",
        "Llama alone was fastest. The mixed time adds up the three stages, with Qwen already loaded for the checks.",
      ],
    ];
    const styles = [
      ["solo", ["small"]],
      ["split", ["myrmia", "small"]],
      ["team", ["myrmia", "small", "large"]],
      ["large-model", ["large"]],
    ];
    const rows = Array.from(table.tBodies[0].rows, (row) =>
      Array.from(row.cells, (cell) => cell.textContent.trim()),
    );
    metrics.forEach(([label], i) => picker.add(new Option(label, i)));
    function render() {
      const metric = +picker.value;
      const [label, note] = metrics[metric];
      const results = rows.map((row, i) => [
        row[0],
        parseFloat(row[metric + 1].replaceAll(",", "")),
        ...styles[i],
      ]);
      const max =
        metric === 0
          ? Number(rows[0][1].split("/")[1])
          : Math.max(...results.map((r) => r[1]));
      const direction = document.createElement("span");
      direction.textContent =
        metric === 0 ? "↑ Higher is better" : "↓ Lower is better";
      el("review-legend").replaceChildren(label, direction);
      bars(
        "review-bars",
        results,
        max,
        metric === 0 ? null : (n) => fmt(n) + (metric === 5 ? " s" : ""),
      );
      write("review-note", note);
    }
    picker.addEventListener("change", render);
    render();
  }

  if (el("reviews")) reviews();
  if (!el("frontier")) return;
  const source = el("frontier-data").dataset;
  const data = JSON.parse(source.results);
  const timing = JSON.parse(source.timing);
  const report = JSON.parse(source.report);

  function compare() {
    const first = el("sample").value === "pilot";
    const test = el("subject").value;
    const rows = report[el("sample").value].filter(
      (r) => test === "all" || r.dataset === test,
    );
    const n = rows.length;
    const cutoff = +el("confidence").value / 100;
    const sent = rows.filter((r) => r.score === null || r.score < cutoff);
    const mixed = sum(rows, "flash") - sum(sent, "flash") + sum(sent, "kimi");
    const scores = [
      ["Flash 9B alone · local", sum(rows, "flash"), "solo", ["small"]],
      ["Myrmia · Flash + Kimi", mixed, "team", ["myrmia", "small", "cloud"]],
      ["Kimi K3.1 Pro alone · paid", sum(rows, "kimi"), "paid", ["cloud"]],
    ];
    if (first)
      scores.push([
        "Qwen4 35B · server",
        sum(rows, "server"),
        "server",
        ["server"],
      ]);
    bars("answers", scores, n);
    write("threshold", cutoff.toFixed(2));
    write(
      "setting",
      cutoff !== 0.9
        ? "Exploring another cutoff"
        : first
          ? "Used to choose the rule"
          : "Rule set before testing",
    );
    write("requests", sent.length + " of " + n);
    write(
      "explanation",
      "Keep " +
        (n - sent.length) +
        " Flash answers. Ask Kimi for the other " +
        sent.length +
        ". " +
        "That gives " +
        mixed +
        " correct, compared with " +
        sum(rows, "kimi") +
        " for Kimi alone.",
    );
    const rates = ["rate-in", "rate-out"].map((id) => el(id).valueAsNumber);
    if (
      !rates.every((rate) => Number.isFinite(rate) && rate >= 0 && rate <= 1e9)
    ) {
      write("invoice", "Enter both prices between 0 and 1 billion.");
      write("reduction", "—");
      write("projection", "—");
      return;
    }
    const cost = (group) =>
      (rates[0] * sum(group, "inputs") + rates[1] * sum(group, "outputs")) /
      1e6;
    const total = cost(rows),
      bill = cost(sent);
    write("reduction", total ? pct(1 - bill / total) : "—");
    write("projection", "$" + ((bill * 1000) / n).toFixed(3));
    const parts = (group) =>
      fmt(sum(group, "inputs")) +
      " in + " +
      fmt(sum(group, "outputs")) +
      " out = " +
      usd(cost(group));
    write(
      "invoice",
      "Flash + Kimi · " +
        parts(sent) +
        "\nKimi alone · " +
        parts(rows) +
        "\nAt this rate, 1,000 questions with Kimi alone would cost $" +
        ((total * 1000) / n).toFixed(3) +
        ".",
    );
  }

  function books() {
    const llama = report.books.filter((r) => r.model.startsWith("llama"));
    const kimi = report.books.filter((r) => r.model.startsWith("moonshot"));
    const server = report.books.find((r) => r.model.startsWith("qwen"));
    const pair = (rows, label, model, key) =>
      rows.map((r) =>
        r.mode === "long"
          ? [
              label + " · long prompt",
              r[key],
              model === "cloud" ? "paid" : "solo",
              [model],
            ]
          : [label + " + Myrmia lookup", r[key], "team", ["myrmia", model]],
      );
    bars(
      "books",
      [
        ...pair(llama, "Llama 3B", "small", "correct"),
        ...pair(kimi, "Kimi K3.1 Pro", "cloud", "correct"),
        ["Qwen4 35B · long prompt", server.correct, "server", ["server"]],
      ],
      16,
    );
    bars(
      "volume",
      pair(kimi, "Kimi K3.1 Pro", "cloud", "tokens_in"),
      Math.max(...kimi.map((r) => r.tokens_in)),
      (count) => fmt(count) + " tokens",
    );
  }

  function local() {
    const key = el("bench").value;
    const rows = data[key];
    const r = rows.filter((item) => item.method === el("strategy").value)[
      +el("risk").value
    ];
    const base = rows[0].large;
    const tokens = (a) => a[1] + a[2];
    const parts = (a) => fmt(a[1]) + " + " + fmt(a[2]) + " = " + fmt(tokens(a));
    const ratio = +el("ratio").value;
    const reorder = r.method === "double";
    const models = [
      ["Llama 3B alone", rows[1], "solo", ["small"]],
      [
        "Myrmia · Llama first, Qwen if needed",
        r,
        "team",
        ["myrmia", "small", "large"],
      ],
      ["Qwen 27B alone", rows[0], "large-model", ["large"]],
    ];
    const plot = (id, measure, total, format) =>
      bars(
        id,
        models.map(([label, item, ...style]) => [
          label,
          measure(item),
          ...style,
        ]),
        total,
        format,
      );
    plot("local-results", (item) => item.correct, r.n);
    const seconds = (item) => timing[key][rows.indexOf(item)];
    plot(
      "local-time",
      seconds,
      Math.max(...timing[key]),
      (n) => n.toFixed(1) + " s",
    );
    write(
      "rule",
      reorder
        ? "Myrmia keeps an answer only if Llama picks it twice with the choices in different orders and both scores reach the cutoff."
        : "Myrmia keeps Llama’s first answer if its score reaches the cutoff. Otherwise Qwen gets the question.",
    );
    write("amount", 100 * r.loss + "%");
    write("price", ratio + "×");
    write("qwen-calls", r.large[0] + " of " + r.n);
    write("saved", pct(1 - tokens(r.large) / tokens(base)));
    const total = tokens(r.small) + tokens(r.large);
    const tokenChange = total / tokens(base) - 1;
    write("overall", (tokenChange > 0 ? "+" : "") + pct(tokenChange));
    const difference = r.correct - rows[0].correct;
    const accuracy =
      difference === 0
        ? "the same number of correct answers as Qwen alone"
        : Math.abs(difference) +
          (difference > 0 ? " more" : " fewer") +
          " correct " +
          (Math.abs(difference) === 1 ? "answer" : "answers") +
          " than Qwen alone";
    const kept = r.n - r.large[0];
    write(
      "help",
      (r.cutoff === null
        ? "No score qualified."
        : "Llama cutoff ≈ " + r.cutoff.toFixed(4) + ".") +
        " Myrmia kept " +
        kept +
        " answers from " +
        r.small[0] +
        " Llama calls and used Qwen for " +
        r.large[0] +
        ". That gave " +
        accuracy +
        ".",
    );
    write(
      "runtime",
      "We timed every eighth question on an M2 Max. Times add up the calls each approach would use with both models already loaded.",
    );
    write("use", parts(r.small));
    write("big-use", parts(r.large));
    write("sum", fmt(total) + " tokens");
    write("base-use", parts(base));
    const change =
      (tokens(r.small) / ratio + tokens(r.large)) / tokens(base) - 1;
    write(
      "spend",
      "Estimated cost change for Myrmia versus Qwen alone at a " +
        ratio +
        "× price ratio is " +
        (change > 0 ? "+" : "") +
        pct(change) +
        ". Lower is better.",
    );
  }
  for (const id of ["sample", "subject", "confidence", "rate-in", "rate-out"])
    el(id).addEventListener("input", compare);
  for (const id of ["bench", "strategy", "risk", "ratio"])
    el(id).addEventListener("input", local);
  el("reset-local").addEventListener("click", () => {
    el("bench").value = "arc";
    el("strategy").value = "single";
    el("risk").value = 2;
    el("ratio").value = 1;
    local();
  });
  el("reset-rule").addEventListener("click", () => {
    el("confidence").value = 90;
    el("sample").value = "repeat";
    el("subject").value = "all";
    el("rate-in").value = "1.90";
    el("rate-out").value = "9.50";
    compare();
  });
  compare();
  books();
  local();
})();
