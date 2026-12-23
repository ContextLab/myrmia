function move(i, k) {
  const tag = "#" + keys[i] + "/" + k;
  if (location.hash === tag) render();
  else location.hash = tag;
}
function render() {
  const [key, num] = location.hash.slice(1).split("/");
  const i = Math.max(0, keys.indexOf(key)),
    id = keys[i],
    k = /^[0-3]$/.test(num) ? Number(num) : 0;
  const names = namesFor(id),
    stage = [
      firstLabel(id),
      ...names.map((n) => variant(n)),
      "Comparison",
    ];
  pick.selectedIndex = i;
  steps.replaceChildren();
  panel.replaceChildren();
  const meter = find(".progress");
  meter.replaceChildren();
  stage.forEach((label, j) => {
    steps.add(new Option(j + 1 + " · " + label, j));
    add(meter, "div", null, j <= k ? "done" : "");
  });
  steps.selectedIndex = k;
  const top = add(panel, "div", null, "top");
  add(top, "span", id + " / Step " + (k + 1) + " of 4", "cap");
  function nav(where) {
    const bar = add(where, "nav");
    button(bar, "← Back", () =>
      k ? move(i, k - 1) : move(i - 1, 3),
    ).disabled = !i && !k;
    button(
      bar,
      k < 3
        ? "Next · " + stage[k + 1] + " →"
        : i === keys.length - 1
          ? "Start over"
          : "Next request →",
      () => (k < 3 ? move(i, k + 1) : move((i + 1) % keys.length, 0)),
      "primary",
    );
  }
  nav(top);
  if (k === 0) start(id);
  else if (k === 3) grade(id, names);
  else call(id, names[k - 1], k === 1);
  nav(panel);
  panel.focus({ preventScroll: true });
  window.scrollTo(0, 0);
}
keys.forEach((id) =>
  pick.add(new Option(pickLabel(id), id)),
);
pick.onchange = () => move(pick.selectedIndex, 0);
steps.onchange = () => move(pick.selectedIndex, steps.selectedIndex);
find("#save").onclick = () => {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};
window.onhashchange = render;
render();
