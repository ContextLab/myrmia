"""Use a direct computation as a baseline for the survey examples."""

from pathlib import Path
from tempfile import TemporaryDirectory
from myrmia import Client, Job


def count(request):
    folder = Path(request.workspace)
    totals = {}
    for row in (folder / "survey.txt").read_text().splitlines():
        site, sightings = row.split()
        totals[site] = totals.get(site, 0) + int(sightings)
    results = [f"{site}={n}" for site, n in sorted(totals.items())]
    results.append(f"Total={sum(totals.values())}")
    report = ", ".join(results)
    (folder / "counts.txt").write_text(report)
    return report


with TemporaryDirectory() as folder, Client(folder) as client:
    job = Job(
        "Count sightings by site and overall",
        client.scripted("counter", count),
        files={"survey.txt": "North 3\nNorth 4\nSouth 5\nSouth 6\n"},
        filename="counts.txt",
        check="North=7, South=11, Total=18",
        max_calls=1,
    )
    run = client.submit(job).wait(30)
    assert run.status == "completed"
    assert run.snapshot()["run"]["calls_made"] == 1
    print("1 call")
    print(run.artifacts()[0].read_text())
