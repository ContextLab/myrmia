"""Try both reading strategies on an eight-part report and two original Oz passages."""

from benchmarks import study_gate
import argparse
import json
from pathlib import Path
import time
from zipfile import ZipFile

from myrmia import Client, DocumentOptions, Job
from myrmia.freight import freight


def cases():
    study_gate.legacy_entry("paged_reader.cases")
    for category, answer in (("B", "West"), ("A", "East")):
        yield (
            f"Freight {category}",
            freight(category),
            "Which depot is approved to ship chilled food? Apply the rules in all eight parts. Return just one word, East or West.",
            answer,
        )
    with ZipFile(Path(__file__).parents[1] / "examples/oz/oz.zip") as archive:
        book = archive.read(archive.namelist()[0]).decode()
    yield (
        "Dorothy’s journey",
        {"Arrival.txt": book[8840:11600], "Departure.txt": book[202200:204950]},
        (
            "What color were the shoes under the house and how many times did Dorothy clap the heels together to go home? Return only the color and count in lowercase English words separated by a comma and space."
        ),
        "silver, three",
    )


def main():
    study_gate.legacy_entry("paged_reader.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint", default="http://127.0.0.1:18194/v1")
    parser.add_argument("--model", default="llama3.2:3b")
    parser.add_argument("--state", required=True)
    parser.add_argument("--fractions", type=float, nargs="+", default=[0.6, 0.15])
    args = parser.parse_args()
    with Client(args.state, max_workers=1, repair_limit=0) as client:
        worker = client.add_worker(args.model, endpoint=args.endpoint)
        for fraction in args.fractions:
            for title, files, goal, expected in cases():
                options = DocumentOptions(
                    evidence_fraction=fraction, tokenizer="llama.cpp", summary_bytes=400
                )
                job = Job(
                    goal,
                    worker,
                    expected,
                    title=f"{title} · {fraction:.0%}",
                    files=files,
                    filename="answer.txt",
                    max_calls=40,
                    documents=options,
                )
                start = time.monotonic()
                plan = client.preview(job)
                print(title, fraction, plan, flush=True)
                run = client.submit(job).wait(600)
                state = run.snapshot()["run"]
                usage = [e["detail"] for e in run.events() if e["type"] == "document_call"]
                tokens = sum(
                    (u["prompt_tokens"] or 0) + (u["completion_tokens"] or 0) for u in usage
                )
                print(
                    json.dumps(
                        dict(
                            tokens=tokens if usage else None,
                            title=title,
                            fraction=fraction,
                            run=run.id,
                            status=run.status,
                            expected=expected,
                            answer=run.artifacts()[0].read_text() if run.artifacts() else None,
                            calls=state["calls_made"],
                            seconds=round(time.monotonic() - start, 2),
                            error=state["error"],
                        )
                    ),
                    flush=True,
                )


if __name__ == "__main__":
    study_gate.legacy_entry("paged_reader.main")
    main()
