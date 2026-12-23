"""Private chronological view of isolated reviews, separate from actual user runs."""

import os
from pathlib import Path

from benchmarks import guided
from benchmarks.field_return import report

from . import review_grade, role_trial

PAGE = role_trial.inputs.PRIVATE / "reviews.html"


def data():
    frozen, terminal, closed = role_trial.inspect()
    calls = []
    for name, (item, capture, stats) in closed.items():
        key, arm = name.rsplit("-", 1)
        calls.append(
            {
                "key": key,
                "arm": arm,
                "name": name,
                "model": capture["reported_model"],
                "question": item["packet"]["question"],
                "candidate": item["body"],
                "history": item["history"],
                "record": capture["record"],
                "stats": stats,
            }
        )
    stop = review_grade.stopped_usage(role_trial.SERIES, terminal)
    if stop:
        directory = role_trial.SERIES / stop["case"]
        for phase in ("before", "after"):
            path = directory / (phase + ".json")
            if path.exists():
                state = role_trial.load(path)
                stop[phase] = {k: state[k] for k in ("connected", "unresolved")}
        if (directory / "capture.json").exists():
            # A transport or service error cannot establish a gradeable turn.
            # Include a screened reply only if it passes the same local receipt checks.
            key, arm = stop["case"].rsplit("-", 1)
            item = role_trial.inputs.cases()[key]
            receipt = role_trial.load(directory / "capture.json")
            role_trial.review_trial.validate(receipt, item, arm, frozen["timeout"])
            stop.update(record=receipt["record"], model=receipt["reported_model"])
    return {
        "calls": calls,
        "stop": stop,
        "error": terminal.get("error"),
        "planned": len(frozen["order"]),
        "order": frozen["order"],
    }


def render(records):
    page = guided.present(report.render(records, reader=Path(__file__).with_suffix(".js")))
    assert report.record(page) == records
    return page


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    os.umask(0o077)
    PAGE.write_text(render(data()))
    print(PAGE)
