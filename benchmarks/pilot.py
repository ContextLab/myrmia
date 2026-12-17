"""Reproduce the local, server and hosted comparison. Paid collection requires explicit flags."""

from benchmarks import study_gate
import argparse
import json
import os
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import time

from myrmia import Client, openjev_choice
from myrmia.workers.openai_compat import _post_json
from examples.books import novels
from . import compute, confirm, frontier, haystack, needles, server

KIMI = "moonshotai/Kimi-K3.1-Pro:deepinfra"
RATE_IN = 1.90
RATE_OUT = 9.50
CUTOFF = 0.90


def fresh(folder):
    study_gate.legacy_entry("pilot.fresh")
    width = frontier.COUNT + 2 * confirm.N
    previous = set()
    rows = []
    for i, case in enumerate(frontier.cases(folder, count=width)):
        if i % width < width - confirm.N:
            previous.add(" ".join(case[2].lower().split()))
        else:
            rows.append(case)
    prompts = {" ".join(r[2].lower().split()) for r in rows}
    if len(prompts) != len(frontier.SOURCES) * confirm.N or previous & prompts:
        raise ValueError("Repeated question in new sample")
    return rows


def prompts(folder, stage):
    study_gate.legacy_entry("pilot.prompts")
    cases = confirm.cases(folder) if stage == "pilot" else fresh(folder)
    for d, key, q, choices, _ in cases:
        yield d, key, frontier.prompt(q, choices, False)[0], 64
    files = novels(True)
    with TemporaryDirectory() as tmp, Client(tmp, max_workers=8) as client:
        run = needles.index(client, files) if stage == "repeat" else None
        for i, c in enumerate(needles.CASES):
            if run:
                source = haystack.lookup(run, c.question)
            else:
                source = haystack.bundle(files, c.question, i)[0]
            yield "oz", i + 1, haystack.prompt(c.question, source), 128


def usd(r):
    return (r["tokens_in"] * RATE_IN + r["tokens_out"] * RATE_OUT) / 1e6


def hosted(folder, stage, output, org, budget):
    study_gate.legacy_entry("pilot.hosted")
    if not org or not 0 < budget <= 1:
        raise ValueError("Specify the billing organization and a positive estimate limit up to $1")
    headers = {"Authorization": "Bearer " + os.environ["HF_TOKEN"], "X-HF-Bill-To": org}
    spent = 0
    with output.open("x") as out:
        for d, key, p, limit in prompts(folder, stage):
            if spent + ((len(p.encode()) + 512) * RATE_IN + limit * RATE_OUT) / 1e6 > budget:
                raise ValueError("Next request could exceed the estimated budget")
            start = time.monotonic()
            a = _post_json(
                "https://router.huggingface.co/v1/chat/completions",
                dict(
                    model=KIMI,
                    messages=[dict(role="user", content=p)],
                    temperature=0,
                    reasoning_effort="none",
                    max_tokens=limit,
                ),
                headers=headers,
                timeout=150,
            )
            u = a["usage"]
            c = a["choices"][0]
            row = dict(
                dataset=d,
                id=key,
                model=KIMI,
                text=c["message"]["content"] or "",
                finish=c["finish_reason"],
                seconds=round(time.monotonic() - start, 3),
                tokens_in=u["prompt_tokens"],
                tokens_out=u["completion_tokens"],
            )
            row["reported_model"] = a.get("model")
            row["reported_provider"] = a.get("provider")
            validate_call(row)
            print(json.dumps(row), file=out, flush=True)
            spent += usd(row)
            print(d, key, round(spent, 6), flush=True)


def local_flash(cases, output):
    study_gate.legacy_entry("pilot.local_flash")
    with output.open("x") as out:
        for d, key, q, choices, gold in cases:
            start = time.monotonic()
            label, score = openjev_choice(q, dict(zip(frontier.LETTERS, choices)))
            print(
                json.dumps(
                    dict(
                        dataset=d,
                        id=key,
                        options=len(choices),
                        gold=gold,
                        text=label,
                        score=score,
                        seconds=round(time.monotonic() - start, 4),
                    )
                ),
                file=out,
                flush=True,
            )


def duration(value):
    return type(value) in (float, int) and math.isfinite(value) and value >= 0


def validate_call(row):
    if (
        not duration(row["seconds"])
        or any(type(row[k]) is not int or row[k] <= 0 for k in ("tokens_in", "tokens_out"))
        or not isinstance(row["text"], str)
        or (row["model"] == KIMI and row["finish"] != "stop")
    ):
        raise ValueError("Invalid call record")


def pair(questions, hosted_calls):
    seen = set()
    for row, paid in zip(questions, hosted_calls, strict=True):
        validate_call(paid)
        key = row["dataset"], row["id"]
        if (
            key in seen
            or key != (paid["dataset"], paid["id"])
            or paid["model"] != KIMI
            or not duration(row["seconds"])
            or type(row["options"]) is not int
            or type(row["gold"]) is not int
            or row["dataset"] not in frontier.SOURCES
            or not 0 <= row["gold"] < row["options"] <= 5
            or (
                row["score"] is not None
                and (
                    not duration(row["score"])
                    or row["score"] > 1
                    or frontier.answer(row, row["options"]) is None
                )
            )
        ):
            raise ValueError("Invalid or mismatched records")
        seen.add(key)
        yield dict(row, kimi=paid)


def summarize(rows, cutoff=CUTOFF):
    result = {}
    for mode in ["flash", "mixed", "paid"]:
        correct = calls = inputs = outputs = wins = losses = 0
        seconds = 0
        for r in rows:
            hosted = r["kimi"]
            refer = mode == "paid" or (
                mode == "mixed" and (r["score"] is None or r["score"] < cutoff)
            )
            if mode != "paid":
                seconds += r["seconds"]
            if refer:
                calls += 1
                inputs += hosted["tokens_in"]
                outputs += hosted["tokens_out"]
                seconds += hosted["seconds"]
            target = frontier.answer(hosted, r["options"]) == r["gold"]
            ok = target if refer else frontier.answer(r, r["options"]) == r["gold"]
            correct += ok
            wins += ok and not target
            losses += target and not ok
        result[mode] = dict(
            n=len(rows),
            correct=correct,
            calls=calls,
            tokens_in=inputs,
            tokens_out=outputs,
            seconds=round(seconds, 3),
            wins=wins,
            losses=losses,
        )
        result[mode]["usd"] = usd(result[mode])
    return result


def book_scores(records):
    expected = {
        ("llama3.2:3b", "long"),
        ("llama3.2:3b", "lookup"),
        (server.MODEL, "long"),
        (KIMI, "long"),
        (KIMI, "lookup"),
    }
    if {(r["model"], r["mode"]) for r in records} != expected:
        raise ValueError("Unexpected model or strategy")
    for row in records:
        validate_call(row)
        if row["model"] == KIMI and (row["id"] != row["case"] or row["dataset"] != "oz"):
            raise ValueError("Unexpected hosted book question")
    for model, mode in sorted(expected):
        group = sorted(
            (r for r in records if (r["model"], r["mode"]) == (model, mode)),
            key=lambda r: r["case"],
        )
        if [r["case"] for r in group] != list(range(1, len(needles.CASES) + 1)):
            raise ValueError("Expected each question exactly once")
        scores = [
            r["finish"] == "stop"
            and "|" not in r["text"]
            and needles.score(c, r["text"], [])["answer"]
            for c, r in zip(needles.CASES, group, strict=True)
        ]
        yield dict(
            model=model,
            mode=mode,
            correct=sum(scores),
            cross=sum(scores[-2:]),
            tokens_in=sum(r["tokens_in"] for r in group),
            tokens_out=sum(r["tokens_out"] for r in group),
            seconds=round(sum(r["seconds"] for r in group), 3),
            usd=sum(usd(r) for r in group) if model == KIMI else 0,
        )


def chart(assets):
    """Compute the browser chart directly from the downloadable responses."""
    study_gate.legacy_entry("pilot.chart")
    previous = compute.read(Path(__file__).resolve().parents[1] / "docs/assets/frontier.jsonl")
    prior = {(r["dataset"], r["id"]) for r in previous}
    result = {"books": list(book_scores(compute.read(assets / "haystack.jsonl")))}
    for name in ("pilot", "repeat"):
        records = compute.read(assets / (name + ".jsonl"))
        rows = list(pair(records, (r["kimi"] for r in records)))
        if any(sum(r["dataset"] == d for r in rows) != confirm.N for d in frontier.SOURCES) or any(
            (r["dataset"], r["id"]) in prior for r in rows
        ):
            raise ValueError("Expected two disjoint samples of 96")
        prior.update((r["dataset"], r["id"]) for r in rows)
        result[name] = []
        for row in rows:

            def correct(answer):
                return frontier.answer(answer, row["options"]) == row["gold"]

            paid = row["kimi"]
            entry = dict(
                dataset=row["dataset"],
                score=row["score"],
                flash=correct(row),
                kimi=correct(paid),
                inputs=paid["tokens_in"],
                outputs=paid["tokens_out"],
            )
            if name == "pilot":
                q = row["server"]
                validate_call(q)
                if q["model"] != server.MODEL or any(q[k] != row[k] for k in ("dataset", "id")):
                    raise ValueError("Mismatched server recording")
                entry["server"] = correct(q)
            result[name].append(entry)
    return result


def rescore(assets):
    study_gate.legacy_entry("pilot.rescore")
    report = chart(assets)
    for name in ("pilot", "repeat"):
        print(name, summarize(compute.read(assets / (name + ".jsonl"))))
    for group in report["books"]:
        print(group)


def pack(folder, raw, destination):
    """Join the seven collection files, checking IDs and keys against the source datasets."""

    study_gate.legacy_entry("pilot.pack")
    def load(name):
        return compute.read(raw / (name + ".jsonl"))

    quiz_size = len(frontier.SOURCES) * confirm.N
    books = load("local") + load("remote")
    files = {}
    for stage, local, mode in (("pilot", "flash", "long"), ("repeat", "fresh", "lookup")):
        calls = load(stage)
        cases = confirm.cases(folder) if stage == "pilot" else fresh(folder)
        records = []
        for r, (d, key, _, choices, gold) in zip(load(local), cases, strict=True):
            if (
                (r["dataset"], r["id"]) != (d, key)
                or r.get("gold", gold) != gold
                or r.get("options", len(choices)) != len(choices)
            ):
                raise ValueError("Mismatched quiz response")
            records.append(dict(r, gold=gold, options=len(choices)))
        if stage == "pilot":
            for r, q in zip(records, load("server"), strict=True):
                r["server"] = q
        files[stage] = list(pair(records, calls[:quiz_size]))
        for r in calls[quiz_size:]:
            books.append(dict(r, case=r["id"], mode=mode))
    files["haystack"] = books
    list(book_scores(books))
    destination.mkdir(parents=True, exist_ok=False)
    for name, rows in files.items():
        (destination / (name + ".jsonl")).write_text(
            "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)
        )


def main():
    study_gate.legacy_entry("pilot.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=Path(".benchmarks/frontier"))
    parser.add_argument("--assets", type=Path, default=Path("docs/assets"))
    parser.add_argument(
        "--pack",
        type=Path,
        metavar="RAW_DIRECTORY",
        help="join collected files into a new --output directory",
    )
    parser.add_argument("--collect", choices=["pilot", "repeat", "server", "flash", "fresh"])
    parser.add_argument("--output", type=Path)
    parser.add_argument("--port", type=int, default=11434)
    parser.add_argument("--bill-to")
    parser.add_argument("--estimated-limit-usd", type=float)
    args = parser.parse_args()
    if args.pack:
        if not args.output or args.collect:
            parser.error("Use --pack with --output, without --collect")
        pack(args.folder, args.pack, args.output)
        rescore(args.output)
        return
    if not args.collect:
        rescore(args.assets)
        return
    if not args.output:
        parser.error("Choose a fresh --output file")
    if args.collect in ("pilot", "repeat"):
        if not args.bill_to or not args.estimated_limit_usd:
            parser.error("Paid requests require --bill-to and --estimated-limit-usd")
        hosted(args.folder, args.collect, args.output, args.bill_to, args.estimated_limit_usd)
    elif args.collect == "fresh":
        local_flash(fresh(args.folder), args.output)
    elif args.collect == "flash":
        local_flash(confirm.cases(args.folder), args.output)
    else:
        server.collect(args.port, args.folder, args.output)


if __name__ == "__main__":
    study_gate.legacy_entry("pilot.main")
    main()
