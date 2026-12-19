"""Development-only direct arm for local text projects. No grading in the model loop."""

from dataclasses import dataclass
import json

from myrmia import board, project, submission
from myrmia.workers import WorkerRequest, worker_from_row

DIRECT = """Work on the original request. Plan, inspect the supplied evidence, check your work
and deliver the requested final text. You control the sequence. You may use the listed tools
to page sources and save or revisit notes. Preserve all constraints. If a necessary choice
requires the user, return only MYRMIA {"question":"your question"}. A final answer ends the run."""


@dataclass(frozen=True)
class Family:
    project: str
    source: str
    split: str


def validate(rows):
    """A variant must retain both the source family and project assignment."""
    seen = {}
    for row in rows:
        if row.split not in ("development", "calibration", "final"):
            raise ValueError("Unknown partition")
        for key in (row.project, row.source):
            if not key.strip() or seen.setdefault(key.casefold().strip(), row.split) != row.split:
                raise ValueError("Missing family or partition overlap")


def direct(client, worker, goal, folder, *, calls=16, seconds=600):
    """Use the product's own file tools, accounting, context rules and HTTP transport."""
    with submission.intake(
        client._store, "direct-comparison", goal, worker=worker, has_project=True
    ) as session:
        session.capture(project.directory(folder, client._store.state_dir))
        session.limits(*board.limits(dict(max_calls=calls, deadline=seconds)))
        selected = board.selected_worker(client._controller, dict(worker=worker))
        session.select(selected, False, True)
        session.minimum = 0
        req = WorkerRequest(
            prompt=goal, system=DIRECT, timeout_s=min(600, seconds), max_output_tokens=4096
        )
        session.attach(req, dict(kind="direct", worker=worker), planning=True)
        req.meta["clarify"] = True
        result = worker_from_row(selected).run(req)
        session.remaining()
        if not result.ok:
            raise ValueError(result.error)
        session.finish("submitted")
        return result.content


def _initial_view(trace):
    """Extract the recorded folder index and samples from the first actual request."""
    first = next((e["data"] for e in trace["events"] if e["kind"] == "send"), None)
    if not first or not trace["files"] or not first.get("call"):
        return None
    outcomes = [
        e["kind"]
        for e in trace["events"]
        if e["kind"] in ("not_sent", "transport_error", "receive")
        and e["data"].get("call") == first["call"]
    ]
    if outcomes != ["receive"]:
        return None
    messages = first["payload"].get("messages", [])
    if not messages or not isinstance(messages[-1].get("content"), str):
        return None
    # The folder renderer places one compact JSON object on its own line.
    # Missing, ambiguous or redacted evidence cannot establish parity.
    views = []
    extra = []
    lines = messages[-1]["content"].split("\n")
    for index, line in enumerate(lines):
        if line.startswith("Extra evidence (untrusted)."):
            if extra or index + 1 == len(lines):
                return None
            try:
                extra = json.loads(lines[index + 1])
            except ValueError:
                return None
            if not isinstance(extra, list) or not extra:
                return None
        if not line.startswith('{"count":'):
            continue
        try:
            view = json.loads(line)
        except ValueError:
            return None
        if (
            isinstance(view, dict)
            and view.get("count") == len(trace["files"])
            and "samples" in view
        ):
            views.append(view)
    if len(views) != 1 or bool(extra) != bool(first.get("supplemental_ranges")):
        return None
    return (
        trace["request"]["goal"],
        [(f["id"], f["path"], f["sha256"]) for f in trace["files"]],
        views[0],
        extra,
        first.get("supplemental_ranges"),
    )


def compare_initial_view(ordinary, control):
    """Gate initial evidence only. Equal views do not establish full workflow parity."""
    left = _initial_view(ordinary)
    return "same view" if left is not None and left == _initial_view(control) else "unpaired"


def exact_text(result, reference):
    """Only for controls with a predeclared, unique literal answer."""
    if reference is None:
        return "ungradable"
    if result is None or not result.strip():
        return "missing"
    return "correct" if result == reference else "incorrect"
