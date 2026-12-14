"""Give each site its own reader. Only the owner combines their checked results."""

from pathlib import Path
from tempfile import TemporaryDirectory
from myrmia import Client


def count_site(request):
    folder = Path(request.workspace)
    (source,) = folder.glob("*.log")
    total = sum(int(value) for value in source.read_text().splitlines())
    return f"{source.stem}={total}"


def combine(request):
    folder = Path(request.workspace)
    rows = sorted(p.read_text() for p in folder.glob("child-*.txt"))
    assert len(rows) == 2
    total = sum(int(row.split("=")[1]) for row in rows)
    report = ", ".join([*rows, f"Total={total}"])
    (folder / "counts.txt").write_text(report)
    return report


with TemporaryDirectory() as folder, Client(folder, max_workers=2) as client:
    reader = client.scripted("site reader", count_site)
    owner = client.scripted("survey owner", combine)
    tasks = []
    for site, data, expected in [("North", "3\n4", 7), ("South", "5\n6", 11)]:
        source = Path(folder, site + ".log")
        source.write_text(data)
        tasks.append(
            dict(
                id=site,
                goal=f"Count sightings at {site}",
                worker=reader,
                inputs=[str(source)],
                expected=dict(name="response.txt", content=f"{site}={expected}"),
            )
        )

    root = dict(
        id="survey",
        goal="Report both sites and the total",
        worker=owner,
        children=[task["id"] for task in tasks],
        expected=dict(name="counts.txt", content="North=7, South=11, Total=18"),
    )
    run = client.submit_plan("Combine surveys", dict(root=root, tasks=tasks), max_calls=3).wait(30)
    assert run.status == "completed"
    state = run.snapshot()
    assert state["run"]["calls_made"] == 3
    assert {a["worker_id"] for a in state["attempts"]} == {reader, owner}
    checks = [e for e in run.events() if e["type"] == "check"]
    assert len(checks) == 3 and all(e["detail"]["passed"] for e in checks)
    assert checks[-1]["task_id"] == state["run"]["root_task_id"]
    print("2 reader calls + 1 owner call")
    print(run.artifacts()[0].read_text())
