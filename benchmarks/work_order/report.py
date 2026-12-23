"""Verify and explore the frozen comparison without network or model access."""

import json
from pathlib import Path
import sys

from benchmarks import queued_trial as trial, group_review as service
from benchmarks.spending.checked_access import digest
from . import audit, protocol, run

HERE = Path(__file__).parent
ROOT = protocol.ROOT
START = '<script id="study" type="application/json">'
STAMP = "67c0213558c0095ce21ff5f70b32012ca355bb65979c82dfe7ae3609bae0d9b1"
REVISION = "fa127825cce91ef4e17adb3f2d66701b270d7760"


def render(
    data,
    *,
    script=HERE / "view.js",
    navigation=None,
    selector="Original request",
    next_label="Next request",
    option='id + " · " + prompt(id).slice(0, 74)',
    title="Inside a work order · Myrmia",
    subtitle="Offline replay · First planner calls only",
    footer="""Local Qwen4 35B · A uses the ordinary planner messages. B adds a request for paths and supporting text. The calls are independent. Neither response was sent to a worker. The saved JSON contains the study record for all requests.""",
):
    code = (HERE / "widgets.js").read_text() + script.read_text()
    if navigation:
        name, first, variant = navigation
        code += (
            (HERE / "navigate.js")
            .read_text()
            .replace("firstLabel(id)", first)
            .replace("variant(n)", variant)
            .replace("Next request", next_label)
            .replace("pickLabel(id)", option)
            .replace("link.download = filename;", f'link.download = "{name}.json";')
        )
    template = (HERE / "view.html").read_text()
    template = (
        template.replace("@@TITLE@@", title)
        .replace("Original request<select", selector + "<select")
        .replace("@@SUBTITLE@@", subtitle)
        .replace("@@FOOTER@@", footer)
    )
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    return template.replace("@@CODE@@", code).replace("@@DATA@@", body)


def record():
    html = (ROOT / "walkthrough.html").read_text()
    return protocol.decode(html.split(START, 1)[1].split("</script>", 1)[0])


def assemble():
    folder = run.BASE
    return dict(
        record=run.read(folder / "verified.json"),
        suffix=protocol.REQUEST,
        order=run.read(folder / "order.json"),
        labels=[run.read(folder / f"labels-{i}.json") for i in (1, 2)],
        opinions={
            k: [run.read(folder / f"{k}-{i}.json") for i in (1, 2)] for k in ("plans", "proposals")
        },
        grade=audit.summary(folder),
    )


def verify(data, *, recapture=False):
    """Check every wire body, recorded receipt, grade and prior decision."""
    assert data["suffix"] == protocol.REQUEST
    study = data["record"]
    frozen = study["freeze"]
    cases = run.questions(ROOT / "questions")
    rows = frozen["rows"]
    assert frozen["head"] == REVISION and cases == [r["case"] for r in rows]
    calls = run.schedule(rows)
    assert frozen["calls"] == calls and frozen["order"] == list(calls) == list(study["replies"])
    assert frozen["wire"] == {n: trial.digest(service.encoded(body)) for n, body in calls.items()}
    assert 0 < len(calls) <= 48 and 0 < study["elapsed"] <= frozen["seconds"] == 1800
    if recapture:
        run.controls()
        assert [run.capture(c) for c in cases] == rows
    for name, body in calls.items():
        r = study["replies"][name]
        assert body["model"] == r["model"] == trial.MODEL and body["reasoning_effort"] == "none"
        service.check_signal(r["reasoning"], "none")
        u = r["usage"]
        assert 0 < u["completion_tokens"] <= body["max_tokens"] == 1800
        assert 0 < u["prompt_tokens"] <= 262144 - 1800
        assert u["total_tokens"] == u["prompt_tokens"] + u["completion_tokens"]
        assert r["finish"] in {"stop", "length"} and 0 < r["elapsed"] <= 30
    expected = audit.evaluate(
        study, audit.key(ROOT), data["labels"], data["order"], data["opinions"]
    )
    assert expected == data["grade"]
    assert digest(data) == STAMP
    assert render(data) == (ROOT / "walkthrough.html").read_text()
    return expected


def costs(data, arm):
    replies = [v for k, v in data["record"]["replies"].items() if k.endswith(arm)]
    cached = [r["usage"].get("prompt_tokens_details", {}).get("cached_tokens") for r in replies]
    return dict(
        calls=len(replies),
        inputs=sum(r["usage"]["prompt_tokens"] for r in replies),
        generated=sum(r["usage"]["completion_tokens"] for r in replies),
        cached=sum(n for n in cached if n is not None),
        cache_reports=len(cached) - cached.count(None),
        seconds=round(sum(r["elapsed"] for r in replies), 3),
    )


def show(data, grade):
    print("Numerical criteria", grade["numerical"], "selected", grade["selected"])
    print("Elapsed", data["record"]["elapsed"])
    for arm in "AB":
        print(arm, costs(data, arm), grade["scores"][arm])
    for row in grade["items"]:
        if not row["intake"] == row["A"]["paths"] == row["B"]["paths"] == row["expected"]:
            print(row["id"], row["expected"], row["intake"], row["A"]["paths"], row["B"]["paths"])
    print("Vetoes", grade["vetoes"])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    data = record()
    show(data, verify(data, recapture=sys.argv[1:] == ["--recapture"]))
