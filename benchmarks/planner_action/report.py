"""Self-contained first-call evidence with an offline, no-inference replay."""

from pathlib import Path
import sys
from benchmarks.work_order import report as previous
from . import audit, codec, probes, run

HERE = Path(__file__).parent
PAGE = run.ROOT / "walkthrough.html"
STAMP = "86ae5591bf487fe66d425b324e0930189dc092d69684b2faf17586f14c851043"
REVISION = "5e42cfd6f40c74c058a574ea42df89df43afa7ce"


def assemble():
    return dict(
        **audit.assemble(), tasks=run.questions(), targets={k: v for k, _, v in probes.PROBES}
    )


def record():
    return codec.protocol.decode(
        PAGE.read_text().split(previous.START, 1)[1].split("</script>", 1)[0]
    )


def render(data):
    return previous.render(
        data,
        script=HERE / "view.js",
        navigation=(
            "planner-action",
            'original(id) ? "User request" : "Control"',
            '(n.endsWith("S") ? "S · Schema" : "P · Prompt")',
        ),
        title="Can a planner choose one action?",
        subtitle="Offline replay · Protocol controls and planning",
        footer="Local Qwen4 35B · Seven scripted tests and four development requests. Each pair uses the same messages. Only S requests a schema. No operation ran and no files were delivered.",
    )


def verify(data, *, recapture=False):
    assert previous.digest(data) == STAMP
    assert data["tasks"] == run.questions() and data["targets"] == {
        k: v for k, _, v in probes.PROBES
    }
    study = data["record"]
    frozen = study["freeze"]
    assert frozen["head"] == REVISION
    assert frozen["service"] == dict(
        endpoint=run.trial.ENDPOINT,
        digest=run.trial.DIGEST,
        version="0.40.25",
        window=262144,
        timeout=30,
    )
    assert 0 < study["elapsed"] <= frozen["seconds"] == 900
    assert all(run.trial.digest(Path(k).read_bytes()) == v for k, v in frozen["inputs"].items())
    if recapture:
        assert run.capture() == frozen["rows"]
    calls = run.schedule(frozen["rows"])
    assert calls == frozen["calls"] and list(calls) == frozen["order"] == list(study["replies"])
    for name, body in calls.items():
        assert frozen["wire"][name] == run.trial.digest(run.service.encoded(body))
        reply = study["replies"][name]
        assert reply["model"] == run.trial.MODEL and reply["finish"] in ("length", "stop")
        assert 0 < reply["elapsed"] <= 30
        run.service.check_signal(reply["reasoning"], "none")
        usage = reply["usage"]
        assert 0 < usage["completion_tokens"] <= body["max_tokens"]
        assert 0 < usage["prompt_tokens"] <= 262144 - body["max_tokens"]
        assert usage["total_tokens"] == usage["prompt_tokens"] + usage["completion_tokens"]
    assert data["grade"] == audit.grade(study, data["order"], data["votes"])
    assert PAGE.read_text() == render(data)
    return data["grade"]


if __name__ == "__main__":
    if not __debug__ or sys.argv[1:] not in ([], ["--recapture"]):
        raise RuntimeError("Use normal Python with optional --recapture")
    data = record()
    grade = verify(data, recapture=len(sys.argv) > 1)
    for arm in "PS":
        print(arm, previous.costs(data, arm))
    print(
        "Format control",
        grade["control"],
        "all tasks and commands",
        grade["passed"],
        "eligible",
        grade["eligible"],
    )
    for name, item in grade["results"].items():
        print(
            name,
            item["shape"],
            item["accepted"],
            item["match"],
            item.get("plans"),
            item.get("proposals"),
        )
