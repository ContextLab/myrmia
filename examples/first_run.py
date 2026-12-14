"""Check the whole report even when both readers pass."""

from tempfile import TemporaryDirectory
from myrmia import Client

with TemporaryDirectory() as folder, Client(folder) as client:
    run = client.demo().wait(timeout=30)
    state = run.snapshot()
    owner = state["run"]["root_task_id"]
    checks = [e for e in run.events() if e["type"] == "check"]
    readers = [e for e in checks if e["task_id"].startswith(run.id + ":read-")]
    assert len(readers) == 2 and all(e["detail"]["passed"] for e in readers)

    versions = [e["detail"] for e in checks if e["task_id"] == owner]
    assert [v["passed"] for v in versions] == [False, True]
    assert "A,2\nB,1500" in run.file(versions[0]["files"][0]).read_text()
    assert run.status == "completed"
    (report,) = run.artifacts()
    assert report.name == "report.csv"
    assert report.read_text() == "event,time_ms\nB,1500\nA,2000\n"
    print("Both readers passed")
    print("Owner checks", [v["passed"] for v in versions])
    print(state["run"]["calls_made"], "calls including repair")
    print(report.read_text(), end="")
