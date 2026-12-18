"""Development-only direct arm for local text projects. No grading in the model loop."""

from dataclasses import dataclass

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
        session.limits(*board.limits(dict(max_calls=calls, deadline=seconds)))
        selected = board.selected_worker(client._controller, dict(worker=worker))
        session.select(selected, False, True)
        session.capture(project.directory(folder, client._store.state_dir))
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


def exact_text(result, reference):
    """Only for controls with a predeclared, unique literal answer."""
    if reference is None:
        return "ungradable"
    if result is None or not result.strip():
        return "missing"
    return "correct" if result == reference else "incorrect"
