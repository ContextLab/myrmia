"""Draft a split, inspect it and submit it. Defaults to an offline chat fixture."""

import argparse
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from myrmia import Client, Job, LM_STUDIO, OLLAMA

GOAL = (
    "Combine two independent bird surveys. Delegate one count per site as two subtasks. "
    "North recorded 3 and 4 sightings. South recorded 5 and 6 sightings. "
    "Each counter returns just the site and its total. "
    "Use both subtotals to write counts.txt formatted exactly as North=N, South=N, Total=N. "
    "Replace each N with its value."
)


def survey(client, worker, live=False):
    try:
        fields = client.draft(GOAL, worker, max_calls=16)
    except ValueError as error:
        if not live:
            raise
        print(error)
        return fixed_plan(client, worker)
    parts = fields["subtasks"]
    print(len(parts), "proposed subtasks")
    if live:
        print(json.dumps(fields, indent=2))
        if len(parts) != 2:
            print("Expected one task for each site.")
            return fixed_plan(client, worker)
        choice = input("Run this draft (16 calls), use a fixed plan, or stop? [draft/fixed/stop] ")
        if choice == "fixed":
            return fixed_plan(client, worker)
        if choice != "draft":
            return
    else:
        assert len(parts) == 2

    # The caller owns the answer key. This replaces the planner's suggested rubric.
    fields.update(filename="counts.txt", check="North=7, South=11, Total=18")
    job = Job(GOAL, worker, **fields)
    print(client.preview(job)["minimum"], "minimum calls including drafting")
    run = client.submit(job).wait()
    assert len(run.snapshot()["tasks"]) == len(parts) + 1
    show_result(run)


def fixed_plan(client, worker):
    """Use stricter handoffs if the model cannot produce a usable draft."""
    tasks = []
    for site, counts, total in [("North", "3 and 4", 7), ("South", "5 and 6", 11)]:
        tasks.append(
            dict(
                id=site,
                worker=worker,
                goal=f"Sum {counts}. Return only {site}=N with N replaced by the sum.",
                expected=dict(name="site.txt", content=f"{site}={total}"),
            )
        )

    # Addition and formatting have exact rules. Use Python for that part.
    def combine(request):
        folder = Path(request.workspace)
        rows = sorted(p.read_text().strip() for p in folder.glob("child-*.txt"))
        total = sum(int(row.split("=")[1]) for row in rows)
        report = ", ".join([*rows, f"Total={total}"])
        (folder / "counts.txt").write_text(report)
        return report

    root = dict(
        id="survey",
        worker=client.scripted("report writer", combine),
        children=["North", "South"],
        goal="Add the two checked counts and write counts.txt.",
        expected=dict(name="counts.txt", content="North=7, South=11, Total=18"),
    )
    print("The fixed plan checks two model counts and uses Python to combine them.")
    if input("Run this plan with a 6-call limit? [y/N] ") == "y":
        run = client.submit_plan(GOAL, dict(root=root, tasks=tasks), max_calls=6).wait()
        show_result(run)


def show_result(run):
    state = run.snapshot()
    print(state["run"]["calls_made"], "run calls + 1 draft")
    if run.status != "completed":
        raise SystemExit(state["run"]["error"] or run.status)
    assert all(t["status"] == "done" for t in state["tasks"])
    print(run.artifacts()[0].read_text().strip())


class Fixture(BaseHTTPRequestHandler):
    """Play the planner, two counters, their reviewers and the owner over HTTP."""

    def log_message(self, *args):
        pass

    def reply(self, data):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def do_GET(self):
        if self.path == "/props":
            self.reply(
                {"model_alias": "survey-fixture", "default_generation_settings": {"n_ctx": 16384}}
            )
            return
        assert self.path == "/v1/models"
        self.reply({"data": [{"id": "survey-fixture"}]})

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        messages = request["messages"]
        prompt = messages[-1]["content"].split('\n\nMYRMIA {"note"', 1)[0]
        if messages[0]["role"] == "system" and "Draft a small" in messages[0]["content"]:
            assert prompt == GOAL
            answer = json.dumps(
                dict(
                    title="Combine surveys",
                    instructions="Sum the checked counts.",
                    check="Report both sites and the total.",
                    subtasks=[
                        dict(goal="Count North sightings from 3 and 4", check="Return North=7"),
                        dict(goal="Count South sightings from 5 and 6", check="Return South=11"),
                    ],
                )
            )
        elif "acceptance checker" in prompt:
            criterion, review = prompt.split("OUTPUT:\n", 1)
            # The fixture expects a single file header and its complete answer.
            output = review.rsplit("\nRecompute from evidence.", 1)[0].partition("\n")[2]
            expected = "North=7" if "Count North" in criterion else "South=11"
            answer = f'PASS "{expected}"' if output.strip() == expected else "FAIL"
        elif "Count North" in prompt or "Sum 3 and 4" in prompt:
            answer = "North=7"
        elif "Count South" in prompt or "Sum 5 and 6" in prompt:
            answer = "South=11"
        else:
            # Require both handoffs, even though the original goal includes the data.
            files = prompt.split("# Workspace files\n", 1)[1]
            north, south = [
                int(files.split(site + "=")[1].split()[0]) for site in ("North", "South")
            ]
            answer = f"North={north}, South={south}, Total={north + south}"
        self.reply(
            {
                "choices": [
                    {"message": {"role": "assistant", "content": answer}, "finish_reason": "stop"}
                ]
            }
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    local = parser.add_mutually_exclusive_group()
    local.add_argument("--lm-studio", metavar="MODEL")
    local.add_argument("--ollama", metavar="MODEL")
    args = parser.parse_args()
    with TemporaryDirectory() as folder, Client(folder, max_workers=1) as client:
        if args.lm_studio or args.ollama:
            endpoint = LM_STUDIO if args.lm_studio else OLLAMA
            model = args.lm_studio or args.ollama
            if model not in client.discover(endpoint=endpoint):
                parser.error("Choose a model listed by the local server.")
            survey(client, client.add_worker(model, endpoint=endpoint), live=True)
        else:
            with HTTPServer(("127.0.0.1", 0), Fixture) as server:
                thread = Thread(target=server.serve_forever)
                thread.start()
                try:
                    endpoint = f"http://127.0.0.1:{server.server_port}/v1"
                    (model,) = client.discover(endpoint=endpoint)
                    survey(client, client.add_worker(model, endpoint=endpoint))
                finally:
                    server.shutdown()
                    thread.join()
