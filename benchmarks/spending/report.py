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


def diagnostics(root, out, style):
    """Keep the isolated calls separate from ordinary Client deliveries."""
    controls = root / "controls"
    checker = root / "checker"
    if not (controls / "stop.json").exists() or not (checker / "spec.json").exists():
        return ""
    entries = []
    freeze = read(controls / "freeze.json")
    for name, prompt, filename, body in freeze["controls"]:
        record = dict(prompt=prompt, files={filename: body})
        if name == "edit":
            entries.append(
                dict(
                    **record,
                    title="Edit and run · both blocked",
                    turns=[],
                    outcome=read(controls / "edit-blocked.json"),
                    note="Neither workflow sent a model request. No shared execution path was available.",
                )
            )
            continue
        for arm, label in [("D", "Direct"), ("M", "Myrmia")]:
            p = controls / (name + "-" + arm)
            trace = None
            turns = []
            if arm == "D":
                for i in range(len(list(p.glob("ask-*.json")))):
                    turns.append(
                        dict(request=read(p / f"ask-{i}.json"), reply=read(p / f"reply-{i}.json"))
                    )
            else:
                trace = read(p / "trace.json")
                for event in trace["events"]:
                    if event["kind"] != "send":
                        continue
                    sent = event["data"]
                    response = next(
                        e["data"]
                        for e in trace["events"]
                        if e["kind"] in ("transport_error", "receive")
                        and e["data"]["call"] == sent["call"]
                    )
                    turns.append(dict(request=sent["payload"], reply=response))
            entries.append(
                dict(
                    **record,
                    title="Bay log · " + label,
                    turns=turns,
                    outcome=read(p / "first.json"),
                    setup=read(p / "setup.json"),
                    trace=trace,
                    note="Neither worker retrieved the July 19 correction to 42. The workflows used different generation settings. The paper pilot stopped before any question was sent.",
                )
            )
    spec = read(checker / "spec.json")
    archive = Path(__file__).resolve().parents[2] / "plans/allocation"
    for name, i, variant in spec["order"]:
        packet = spec["packets"][i]
        case = read(archive / packet["study"] / "observations.json")["cases"][packet["index"] - 1]
        size = "big" if name == read(root / "hardware.json")["big"]["name"] else "small"
        folder = checker / f"{size}-{i}-{variant}"
        entry = read(folder / "result.json")
        entries.append(
            dict(
                title=f"{case['title']} · {'Qwen' if size == 'big' else '3B'} · {variant}",
                prompt=case["prompt"],
                files=case["files"],
                candidate=case["run"]["calls"][1]["reply"],
                historical_check=case["run"]["calls"][2],
                setup=read(folder / "setup.json"),
                turns=[dict(request=read(folder / "payload.json"), reply=entry)],
                outcome=entry,
                note="Isolated verifier only. The original request and writer answer above are archived. No repair, follow-up tool or delivery ran.",
            )
        )
    shell = Path(__file__).with_name("diagnostics.html").read_text()
    (out / "diagnostics.html").write_text(
        shell.replace("/*STYLE*/", style).replace("/*ENTRIES*/", compact(entries))
    )
    return '<p><a href="diagnostics.html">Explore 3B access controls and 16 isolated checker calls</a></p>'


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
    extra = diagnostics(root, out, style)
    stops = []
    for slot in slots.values():
        if slot["status"] in ("observed", "unstarted"):
            continue
        entry = dict(slot)
        if "first_hash" in slot:
            name = slot["name"]
            folder = "baseline" if name.endswith("-base") else "paired"
            entry["partial_first"] = read(root / folder / name / "first.json")
        stops.append(entry)
    (out / "index.html").write_text(f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Myrmia allocation trials</title><style>{style}</style>
<main><small>MYRMIA / RESOURCE ALLOCATION</small><h1>Was a planning call worth it?</h1>
<p>{len(records)} ordinary submissions from 52 assignments. Select any result to see its original request, messages, decisions and outcome. Returned means the Client answered. Correctness requires separate grading.</p>
<p>The baseline used the unchanged build. A recorded the proposal. B could act on it. The larger projects had no four-call condition. A dash means the condition was outside the design. Unstarted assignments have no model result. Inspect any failed or partial captures below.</p>
<details><summary>Failed or partial captures</summary><pre>{escape(json.dumps(stops, indent=2))}</pre></details>
{extra}<section><table><thead><tr><th>Request</th><th>Baseline · 16</th><th>A · 4</th><th>B · 4</th><th>A · 16</th><th>B · 16</th></tr></thead>
<tbody>{"".join(rows)}</tbody></table></section></main></html>""")


if __name__ == "__main__":
    build(Path.cwd())
