"""Read long notes once, then answer two independent questions about them."""

import re
from pathlib import Path
from tempfile import TemporaryDirectory
from myrmia import Client, DocumentOptions, Job


def worker(request):
    text = request.prompt
    if "<source>" in text:
        body = text.split("<source>\n", 1)[1].rsplit("\n</source>", 1)[0]
        records = re.findall(r"Day [1-4] = \d+ birds", body)
        return "\n".join(dict.fromkeys(records)) or "No records"

    if "acceptance checker" in text:
        # A deterministic reviewer checks the output, independent of the computed answer.
        criterion, review = text.split("OUTPUT:\n", 1)
        # The fixture expects a single file header and its complete answer.
        output = review.rsplit("\nRecompute from evidence.", 1)[0].partition("\n")[2]
        expected = "Total 18" if "Sum the counts" in criterion else "Peak day 2"
        return f'PASS "{expected}"' if output.strip() == expected else "FAIL"

    folder = Path(request.workspace)
    inputs = [p.read_text() for p in folder.glob("child-*.txt")]
    if len(inputs) == 1:
        counts = dict(re.findall(r"Day (\d+) = (\d+) birds", inputs[0]))
        assert len(counts) == 4
        if "Sum the counts" in text:
            return f"Total {sum(map(int, counts.values()))}"
        return "Peak day " + max(counts, key=lambda day: int(counts[day]))

    results = sorted(s for s in inputs if s.startswith(("Total", "Peak")))
    report = ", ".join(results)
    (folder / "summary.txt").write_text(report)
    return report


with TemporaryDirectory() as folder, Client(folder, max_workers=2) as client:
    notes = "No change in visibility.\n" * 70
    files = {f"day{i}.txt": f"Day {i} = {n} birds\n{notes}" for i, n in enumerate([3, 6, 4, 5], 1)}
    job = Job(
        "Combine the daily peak and total in summary.txt",
        client.scripted("field team", worker),
        files=files,
        subtasks=[
            dict(goal="Sum the counts", check="Verify total sightings"),
            dict(goal="Identify the busiest day", check="Verify the peak day"),
        ],
        filename="summary.txt",
        check="Peak day 2, Total 18",
        documents=DocumentOptions(context=4096, fanout=2),
        max_calls=12,
    )
    plan = client.preview(job)
    run = client.submit(job).wait(30)
    assert run.status == "completed", run.snapshot()["run"]["error"]
    state = run.snapshot()
    dependencies = [t["digest"] for t in state["tasks"] if t["digest"]]
    assert len(dependencies) == 2 and len(set(dependencies)) == 1
    assert state["run"]["calls_made"] == plan["minimum"] == 12
    print(plan["sections"], "readers and", plan["merges"], "merges shared by both tasks")
    print(run.artifacts()[0].read_text())
