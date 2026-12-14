(() => {
  const view = document.querySelector("#oz-reading");
  if (!view) return;
  const [one, linked] = JSON.parse(
    document.querySelector("#oz-trace").dataset.runs,
  );
  const stages = [
    [
      "Index 14 novels",
      "Each row is a whole book. Python split its chapters into overlapping passages. The bars show the number of passages in each book.",
    ],
    [
      "Search by question",
      "The first passages contain her name and the Woodman’s story. The model tries three searches, including a wrong guess about Captain Fyter.",
    ],
    [
      "Follow the name",
      "Open P04187. Nimmie names her husband in the text. Only now does Chopfyt appear in a search.",
    ],
    [
      "Check the answer",
      "Compare P00063 in book 1 with P04187 in book 12. The final call can use both passages together.",
    ],
    [
      "Compare one call",
      "With only the original question to guide the search, the reader reaches the right chapter but stops short of the answer.",
    ],
  ];
  const el = (tag, text) => {
    const node = document.createElement(tag);
    node.textContent = text;
    return node;
  };
  const controls = el("div", "");
  const detail = el("div", "");
  controls.className = "oz-steps";
  detail.setAttribute("aria-live", "polite");
  function render(step) {
    [...controls.children].forEach((b, i) =>
      b.setAttribute("aria-pressed", String(step === i)),
    );
    const [title, guide] = stages[step];
    const run = step === 4 ? one : linked;
    const call = run.calls[step === 4 ? 0 : step - 1];
    detail.replaceChildren(el("h4", title), el("p", guide));
    if (!call) {
      const max = Math.max(...Object.values(run.counts));
      for (const [name, count] of Object.entries(run.counts)) {
        const row = el("div", "");
        row.className = "oz-book";
        const bar = el("span", "");
        bar.style.width = (100 * count) / max + "%";
        row.append(el("span", name.slice(0, -4)), bar, el("strong", count));
        detail.append(row);
      }
    } else {
      const { prompt_tokens: input, completion_tokens: output } = call.usage;
      detail.append(
        el(
          "strong",
          call.sources.length +
            " passages · " +
            input.toLocaleString("en-US") +
            " input tokens · " +
            output +
            " output tokens",
        ),
      );
      if (step < 3) {
        const ul = el("ul", "");
        run.searches[step].forEach((q) => ul.append(el("li", q)));
        detail.append(el("p", "Qwen’s next searches"), ul);
      }
      const reply = el("details", "");
      reply.append(el("summary", "Raw response"), el("pre", call.reply));
      detail.append(
        reply,
        el("p", "Open any passage sent to the model, in prompt order."),
      );
      call.sources.forEach((id) => {
        const [file, chapter, start, end, , , text] = run.locations[id];
        const item = el("details", "");
        item.dataset.passage = id;
        item.append(
          el("summary", id + " · " + file.slice(0, -4) + " · " + chapter),
          el("small", "UTF-8 bytes " + start + "–" + end + " (end excluded)"),
          el("pre", text),
        );
        detail.append(item);
      });
    }
  }
  stages.forEach(([label], i) => {
    const button = el("button", i + 1 + " · " + label);
    button.type = "button";
    button.onclick = () => render(i);
    controls.append(button);
  });
  view.append(controls, detail);
  render(0);
  view.hidden = false;
})();
