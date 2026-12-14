"""Resume a stopped job across two controller sessions."""

from tempfile import TemporaryDirectory
from myrmia import Client

with TemporaryDirectory() as folder:
    with Client(folder) as client:
        run = client.demo(max_calls=3).wait(30)
        assert run.status == "failed" and not run.artifacts()
        print(run.status, run.snapshot()["run"]["calls_made"])
        run_id = run.id
        readers = {t["id"] for t in run.snapshot()["tasks"] if t["status"] == "done"}
        assert len(readers) == 2
    with Client(folder) as client:
        run = client.run(run_id)
        run.resume("Keep milliseconds.", max_calls=2, deadline="1m").wait(30)
        state = run.snapshot()
        assert sum(a["task_id"] in readers for a in state["attempts"]) == 2
        assert state["guidance"][0]["acked_at"]
        print(run.status, state["run"]["calls_made"])
        assert run.artifacts()[0].read_text().endswith("B,1500\nA,2000\n")
