"use strict";
const find = (s) => document.querySelector(s),
  data = JSON.parse(find("#study").textContent);
const { freeze: f, replies } = data.record,
  rows = f.rows,
  panel = find("article");
const pick = find("#cases"),
  steps = find("#steps");
function add(p, t, s, cls) {
  const el = document.createElement(t);
  if (s != null) el.textContent = s;
  if (cls) el.className = cls;
  p.append(el);
  return el;
}
const write = (p, s, cls) => add(p, "pre", s, cls);
const literal = (p, s) => write(p, s, "message");
const say = (s, cls) => add(panel, "p", s, cls);
const title = (s) => {
  const el = add(panel, "h1", s);
  el.id = "title";
};
const heading = (s) => add(panel, "h2", s);
const paths = (v) =>
  v === null
    ? "No valid decision"
    : v.length
      ? v.map((x) => "“" + x + "”").join(", ")
      : "No new files";
function fact(label, s) {
  const dl = add(panel, "dl", null, "fact");
  add(dl, "dt", label);
  add(dl, "dd", s);
}
function box(label) {
  const el = add(panel, "details");
  add(el, "summary", label);
  return el;
}
function raw(label, value) {
  write(box(label), JSON.stringify(value, null, 2));
}
function button(p, s, fn, cls) {
  const b = add(p, "button", s, cls);
  b.onclick = fn;
  return b;
}
function jump(row, label, el) {
  button(row, label, () => {
    if (label === "Exact prompt")
      panel.querySelectorAll(".prompt").forEach((p) => (p.open = true));
    if (el.tagName === "DETAILS") el.open = true;
    el.tabIndex = -1;
    el.focus({ preventScroll: true });
    el.scrollIntoView({ block: "start" });
  });
}
