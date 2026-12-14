(() => {
  const el = (id) => document.getElementById(id);
  const fmt = (n) => n.toLocaleString("en-US");
  const pct = (n) => (100 * n).toFixed(1) + "%";
  const write = (id, text) => {
    el(id).textContent = text;
  };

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

  // Draw from the tables that also work with JavaScript disabled.
  // Score columns use their full denominator. Effort columns use the largest value.
  function tableChart(prefix, { table, styles, metrics, name = (row) => row[0] }) {
    const picker = el(prefix + "-metric");
    const rows = (source) =>
      Array.from(document.querySelector("table." + source).tBodies[0].rows, (row) =>
        Array.from(row.cells, (cell) => cell.textContent.trim()),
      );
    metrics.forEach(({ label }, i) => picker.add(new Option(label, i)));
    function render() {
      const metric = metrics[+picker.value];
      const data = rows(metric.table ?? table);
      const values = data.map((row) =>
        row[metric.column].replaceAll(",", "").split("/").map(Number),
      );
      const results = values.map(([count], i) => [name(data[i]), count, ...styles[i]]);
      const total = metric.total ?? values[0][1];
      const max = total ?? Math.max(1, ...values.map(([count]) => count));
      const direction = document.createElement("span");
      direction.textContent = metric.lower
        ? "↓ Lower is better"
        : "↑ Higher is better";
      el(prefix + "-legend").replaceChildren(metric.label, direction);
      bars(prefix + "-bars", results, max, metric.format ?? (total ? null : fmt));
      write(prefix + "-note", metric.note);
    }
    picker.addEventListener("change", render);
    render();
    picker.closest(".experiment").hidden = false;
  }

  window.MyrmiaCharts = Object.freeze({ el, fmt, pct, write, bars, tableChart });
})();
