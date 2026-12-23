"""Replay the interrupted study. This produces no interpretation scores."""

import json
import sys
from pathlib import Path

from myrmia.workers.openai_compat import marked_text

from .run import PACKET, ROOT, manifest, read, trial
from .stopped import HEAD, LAST, PREFIX

PAGE = ROOT / "walkthrough.html"
HERE = Path(__file__).resolve().parent
RECORD = ROOT / "interrupted.json"
DIGEST = "734c961db055bbfbee8c16fab0f5fee53947b598d46b911a0416e9ee00691a10"


def study():
    if not __debug__:
        raise RuntimeError("Assertions required")
    assert trial.digest(RECORD.read_bytes()) == DIGEST
    record = read(RECORD)
    frozen = record["freeze"]
    assert frozen == manifest({"head": HEAD, "python": frozen["python"]})
    order = frozen["order"]
    assert record["stop"]["finished"] == order[:PREFIX]
    assert record["stop"]["stage"] == order[PREFIX] == LAST
    assert list(record["replies"]) == order[: PREFIX + 1]
    for call, reply in record["replies"].items():
        assert reply["model"] == trial.MODEL
        if call == LAST:
            assert set(reply) == {"model", "finish", "usage", "withheld", "elapsed", "reading"}
            assert reply["withheld"] == "inline marker" and reply["reading"] is None
        else:
            assert not marked_text(reply["reply"])
            assert reply["reading"] >= reply["elapsed"]
    return {"record": record, "cases": read(PACKET)}


def summarize(data):
    record = data["record"]
    replies = list(record["replies"].values())
    return {
        "seconds": record["stop"]["elapsed"],
        "response_seconds": sum(r["elapsed"] for r in replies),
        "sent": len(replies),
        "withheld": record["stop"]["stage"],
        "unsent": record["freeze"]["order"][len(replies) :],
        "empty_load": record["preload"],
        "tokens": {
            k: sum(a["usage"][k] for a in replies)
            for k in ("prompt_tokens", "completion_tokens", "total_tokens")
        },
        "reasoning_tokens": None,
    }


def render(data):
    template = (HERE.parent / "guided.html").read_text()
    head, rest = template.split("// Guide examples")
    _, controls = rest.split("// Shared reader controls")
    helpers, _ = controls.split("// Guide rendering")
    script = (HERE / "reader.js").read_text()
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    head = head.replace("Follow a request", "Interpretation study")
    return (
        head.rstrip().replace("@@RECORDS@@", payload)
        + helpers
        + script
        + "\n</script></body></html>\n"
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    data = study()
    summary = json.dumps(summarize(data), ensure_ascii=False, indent=2) + "\n"
    page = render(data)
    if sys.argv[1:] == ["build"]:
        PAGE.write_text(page)
        (ROOT / "summary.json").write_text(summary)
    else:
        assert not sys.argv[1:]
        assert PAGE.read_text() == page and (ROOT / "summary.json").read_text() == summary
    sys.stdout.write(summary)
