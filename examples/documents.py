"""Reduce long field notes to a checked survey without counting overlap twice."""

import re
from pathlib import Path
from tempfile import TemporaryDirectory
from myrmia import Client, DocumentOptions, Job


def summarize(request):
    if "<source>" in request.prompt:
        # Both a passage and a group of earlier summaries have the same contract.
        source = request.prompt.split("<source>\n", 1)[1].rsplit("\n</source>", 1)[0]
        records = re.findall(r"OBS-\d+ (?:North|South) \d+;", source)
        return "\n".join(dict.fromkeys(records)) or "No observations"

    (digest,) = Path(request.workspace).glob("child-*.txt")
    rows = digest.read_text().splitlines()
    assert [row.split()[0] for row in rows] == ["OBS-1", "OBS-2", "OBS-3", "OBS-4"]
    totals = {"North": 0, "South": 0}
    for row in rows:
        _, site, count = row.rstrip(";").split()
        totals[site] += int(count)
    report = f"North={totals['North']}, South={totals['South']}, Total={sum(totals.values())}"
    Path(request.workspace, "counts.txt").write_text(report)
    return report


with TemporaryDirectory() as folder, Client(folder, max_workers=2) as client:
    notes = "Light rain over the meadow.\n" * 65
    job = Job(
        "Count each observation once and report site totals and the overall total",
        client.scripted("reader", summarize),
        files={
            "north.txt": notes + "OBS-1 North 3;\n" + notes + "OBS-2 North 4;\n",
            "south.txt": notes + "OBS-3 South 5;\n" + notes + "OBS-4 South 6;\n",
        },
        filename="counts.txt",
        check="North=7, South=11, Total=18",
        documents=DocumentOptions(
            context=4096, section_bytes=1900, overlap_bytes=180, summary_bytes=400, fanout=2
        ),
        max_calls=16,
    )
    plan = client.preview(job)
    print(plan["sections"], "sections,", plan["merges"], "merges,", plan["levels"], "merge levels")
    assert plan["levels"] >= 2
    run = client.submit(job).wait(30)
    assert run.status == "completed", run.snapshot()["run"]["error"]
    assert run.snapshot()["run"]["calls_made"] == plan["minimum"]
    print(run.snapshot()["run"]["calls_made"], "calls including the owner")
    print(run.artifacts()[0].read_text())
