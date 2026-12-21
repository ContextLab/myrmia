"""Generate the private, standalone local walkthrough from frozen captures."""

from pathlib import Path
from html import escape
import json
from audit import audit, read, replay, assignments
from myrmia.balances import reconcile


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")


def page(root, path, case, grade):
    trace = read(path / "trace.json")
    data = dict(
        assignment=path.name,
        request=read(path / "ask.json"),
        user_review=read(root / "experience1.json")[path.name]
        if (root / "experience1.json").exists()
        else None,
        process_review=read(root / "internal1.json")[path.name]
        if (root / "internal1.json").exists()
        else None,
        first=read(path / "first.json"),
        trace=trace,
        artifacts={f.name: f.read_bytes().decode("utf-8") for f in sorted(path.glob("opened-*"))},
        usage=read(path / "usage.json"),
        hardware=read(root / "hardware.json"),
        setup=read(path / "setup.json"),
        balance=reconcile(trace),
        fixtures=replay(trace) if case["id"] >= 9 else [],
        grade=grade,
    )
    shell = Path(__file__).with_name("run.html").read_text()
    return shell.replace("{{title}}", escape(case["title"])).replace("/*RUN*/", compact(data))


def build(root):
    out = root / "report"
    out.mkdir(exist_ok=True)
    grades = read(root / "grades.json") if (root / "grades.json").exists() else {}
    cases = read(root / "text.json") + read(root / "project.json")
    records = audit(root)
    slots = {a["name"]: a for a in assignments(root)}
    for r in records:
        name = r["name"]
        p = root / ("baseline" if r["arm"] == "base" else "paired") / name
        (out / (name + ".html")).write_text(page(root, p, cases[r["case"] - 1], grades.get(name)))
    rows = []
    for c in cases:
        cells = []
        for key in ["16-base", "4-A", "4-B", "16-A", "16-B"]:
            name = f"{c['id']:02}-{key}"
            record = next((r for r in records if r["name"] == name), None)
            if record:
                label = grades.get(name, {}).get("grade", record["status"])
                cells.append(
                    f'<td><a href="{name}.html">{escape(label)}</a><br>{len(record["roles"])} calls · {record["elapsed"]:.0f} s</td>'
                )
            else:
                info = slots.get(name, {"status": "—"})
                cells.append("<td>" + escape(info["status"]) + "</td>")
        rows.append("<tr><th>" + escape(c["title"]) + "</th>" + "".join(cells) + "</tr>")
    style = (
        Path(__file__).with_name("run.html").read_text().split("<style>")[1].split("</style>")[0]
    )
    (out / "index.html").write_text(f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Myrmia allocation trials</title><style>{style}</style>
<main><small>MYRMIA / RESOURCE ALLOCATION</small><h1>Was a planning call worth it?</h1>
<p>{len(records)} ordinary submissions from 52 assignments. Select any result to see its original request, messages, decisions and outcome. Returned means the Client answered. Correctness requires separate grading.</p>
<p>The baseline used the unchanged build. A recorded the proposal. B could act on it. The larger projects had no four-call condition. A dash means the condition was outside the design. One server launch failed before submission. Later assignments stayed unstarted when the executable changed.</p>
<details><summary>Launch failure before submission</summary><pre>{escape(json.dumps([a for a in slots.values() if a["error"]], indent=2))}</pre></details>
<section><table><thead><tr><th>Request</th><th>Baseline · 16</th><th>A · 4</th><th>B · 4</th><th>A · 16</th><th>B · 16</th></tr></thead>
<tbody>{"".join(rows)}</tbody></table></section></main></html>""")


if __name__ == "__main__":
    build(Path.cwd())
