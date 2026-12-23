"""Verify the sealed child diagnostic and replay its exact model requests offline."""

from pathlib import Path
import sys
from benchmarks.work_order import report as previous, protocol
from . import run, capture

HERE = Path(__file__).parent
PAGE = capture.ROOT / "walkthrough.html"
STAMP = "d5cd82749b720c0a726f77d01188467fed88319acf7c42d20ae5f412c7244773"
REVISION = "61127b492ac68868de8f164035dab846a5fd1d06"


def assemble():
    return dict(
        **run.assemble(),
        tasks=run.tasks(),
        drafts={c["id"]: capture.draft(c) for c in capture.cases()},
    )


def record():
    return protocol.decode(PAGE.read_text().split(previous.START, 1)[1].split("</script>", 1)[0])


def render(data):
    return previous.render(
        data,
        script=HERE / "view.js",
        navigation=("child-role", '"User request"', "variant(n)"),
        selector="Call pair",
        next_label="Next pair",
        option="pairLabel(id)",
        title="Who delivers a child’s work?",
        subtitle="Offline replay · Controlled child calls",
        footer="Local Qwen4 35B · Scripted assignments and samples. Only the selected child calls ran live. No model reply entered another call or produced a user file.",
    )


def verify(data, *, recapture=False):
    assert (
        previous.digest(data) == STAMP
        and data["tasks"] == run.tasks()
        and data["cases"] == capture.cases()
    )
    assert data["drafts"] == {c["id"]: capture.draft(c) for c in capture.cases()}
    record = data["record"]
    f = record["freeze"]
    assert f["head"] == REVISION
    assert all(run.trial.digest(Path(k).read_bytes()) == v for k, v in f["inputs"].items())
    assert list(record["replies"]) == f["order"] == list(f["calls"])
    assert 0 < record["elapsed"] <= f["seconds"] == 900
    if recapture:
        capture.historical()
        bodies, parsed = capture.collect(record["replies"])
        assert bodies == f["calls"] and list(bodies) == f["order"] and parsed == data["parsed"]
    assert sum(b["max_tokens"] for b in f["calls"].values()) == 49152
    for k, b in f["calls"].items():
        assert run.trial.digest(run.batch.service.encoded(b)) == f["wire"][k]
        r = record["replies"][k]
        assert r["model"] == run.trial.MODEL == b["model"] and r["finish"] in ("length", "stop")
        assert 0 < r["elapsed"] <= 30
        run.batch.service.check_signal(r["reasoning"], "none")
        u = r["usage"]
        assert (
            0 < u["completion_tokens"] <= b["max_tokens"]
            and 0 < u["prompt_tokens"] <= 262144 - b["max_tokens"]
        )
        assert u["total_tokens"] == u["completion_tokens"] + u["prompt_tokens"]
    assert data["grade"] == run.score(record, data["parsed"], data["order"], data["votes"])
    assert render(data) == PAGE.read_text()
    return data["grade"]


if __name__ == "__main__":
    if not __debug__ or sys.argv[1:] not in ([], ["--recapture"]):
        raise RuntimeError("Use Python with assertions and optional --recapture")
    data = record()
    grade = verify(data, recapture=len(sys.argv) > 1)
    print("Total seconds", data["record"]["elapsed"])
    for arm in "AB":
        print(arm, previous.costs(data, arm))
    for key in data["record"]["freeze"]["order"]:
        print(key, grade["results"][key])
    print({k: v for k, v in grade.items() if k != "results"})
