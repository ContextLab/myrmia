(() => {
  const el = (id) => document.getElementById(id);
  if (!el("frontier")) return;
  const source = el("frontier-data").dataset;
  const data = JSON.parse(source.results);
  const timing = JSON.parse(source.timing);
  const report = JSON.parse(source.report);
  const fmt = (n) => n.toLocaleString("en-US");
  const pct = (n) => (100 * n).toFixed(1) + "%";
  const usd = (n) => "$" + n.toFixed(5);
  const write = (id, text) => {
    el(id).textContent = text;
  };
  const sum = (rows, key) => rows.reduce((n, row) => n + row[key], 0);

  function bars(id, rows, total, unit = "") {
    el(id).replaceChildren(
      ...rows.map(([label, count, color]) => {
        const row = document.createElement("div");
        const name = document.createElement("span");
        name.textContent = label;
        const value = document.createElement("strong");
        value.textContent = unit
          ? fmt(count) + unit
          : count + "/" + total + " · " + pct(count / total);
        const track = document.createElement("div");
        track.className = "track";
        const fill = document.createElement("div");
        fill.style.width = (100 * count) / total + "%";
        fill.className = color;
        track.append(fill);
        row.append(name, value, track);
        return row;
      }),
    );
  }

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
      ["Flash 9B · local", sum(rows, "flash"), "solo"],
      ["Flash + Kimi", mixed, "team"],
      ["Kimi K3.1 Pro · paid", sum(rows, "kimi"), "paid"],
    ];
    if (first)
      scores.push(["Qwen4 35B · server", sum(rows, "server"), "server"]);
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
    const pair = (rows, label, key) =>
      rows.map((r) =>
        r.mode === "long"
          ? [label + " · long prompt", r[key], "solo"]
          : [label + " + Myrmia lookup", r[key], "team"],
      );
    bars(
      "books",
      [
        ...pair(llama, "Llama 3B", "correct"),
        ...pair(kimi, "Kimi", "correct"),
        ["Qwen4 35B · long prompt", server.correct, "server"],
      ],
      16,
    );
    bars(
      "volume",
      pair(kimi, "Kimi", "tokens_in"),
      Math.max(...kimi.map((r) => r.tokens_in)),
      " tokens",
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
    bars(
      "local-results",
      [
        ["Llama alone", rows[1].correct, "solo"],
        ["Llama + Qwen", r.correct, "team"],
        ["Qwen alone", rows[0].correct, "paid"],
      ],
      r.n,
    );
    write("amount", 100 * r.loss + "%");
    write("price", ratio + "×");
    write(
      "help",
      "Llama took " +
        r.small[0] +
        " calls. " +
        r.large[0] +
        " questions went to Qwen. " +
        (r.cutoff === null
          ? "No score qualified."
          : "Minimum score for Llama: " + r.cutoff.toFixed(6) + "."),
    );
    write(
      "runtime",
      "Time for 32 questions on an M2 Max with models loaded · " +
        timing[key][rows.indexOf(r)].toFixed(1) +
        " s combined vs " +
        timing[key][0].toFixed(1) +
        " s for Qwen alone.",
    );
    write("use", parts(r.small));
    write("big-use", parts(r.large));
    write("sum", fmt(tokens(r.small) + tokens(r.large)) + " tokens");
    write("base-use", parts(base));
    const change =
      (tokens(r.small) / ratio + tokens(r.large)) / tokens(base) - 1;
    write(
      "spend",
      "Estimated change versus Qwen alone at " +
        ratio +
        "× the price per token: " +
        (change > 0 ? "+" : "") +
        pct(change) +
        ".",
    );
  }
  for (const id of ["sample", "subject", "confidence", "rate-in", "rate-out"])
    el(id).addEventListener("input", compare);
  for (const id of ["bench", "strategy", "risk", "ratio"])
    el(id).addEventListener("input", local);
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
