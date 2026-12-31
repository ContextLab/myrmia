"""Serve the closed writing comparison. Read the physical calls independently of grades."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tarfile
from importlib.util import module_from_spec, spec_from_file_location
from types import SimpleNamespace

from study import HERE, bodies, checked, read, rows, serve, viewer, wire


def verify_protocol(checkout, folder):
    """Verify the old program against its sealed copy and all study data in place."""
    protocol = folder / "protocol.tgz"
    archive_name = protocol.relative_to(checkout).as_posix()
    source = ("myrmia/", "examples/", "benchmarks/", "plans/")
    hashes = {}
    for line in (folder / "frozen.sha256").read_text().splitlines():
        digest, name = line.split("  ", 1)
        checked(name not in hashes and name and len(digest) == 64)
        hashes[name] = digest
    checked(archive_name in hashes)
    for name, digest in hashes.items():
        if not name.startswith(source):
            checked(name.startswith(".benchmarks/") and ".." not in Path(name).parts)
            checked(sha256((checkout / name).read_bytes()).hexdigest() == digest)
    expected = {name for name in hashes if name.startswith(source)}
    checked(expected)
    with tarfile.open(protocol, "r:gz") as archive:
        for item in archive:
            if not item.name.startswith(source) or Path(item.name).name.startswith("._"):
                continue
            checked(item.isfile() and item.name in expected)
            expected.remove(item.name)
            with archive.extractfile(item) as stream:
                checked(sha256(stream.read()).hexdigest() == hashes[item.name])
    checked(not expected)


def verify(root):
    seals = "rehearsal frozen untouched replay packets locked process inspected scores".split()
    files = [root / (k + ".sha256") for k in seals]
    prior = root.resolve().parent / "parity"
    verify_protocol(serve.ROOT, prior)
    files.extend(prior / (k + ".sha256") for k in ("untouched", "grading"))
    subprocess.run(
        ["shasum", "-a", "256", "-c", *files], cwd=serve.ROOT, check=True, stdout=subprocess.DEVNULL
    )


def recorded(folder):
    paired = zip(rows(folder / "replies.jsonl"), bodies(folder), strict=True)
    for i, (row, (number, src, dst)) in enumerate(paired, 1):
        r = row["reply"]
        message = json.loads(src)
        answer = json.loads(dst)
        checked(i == number == row["number"] and r["request"] == message)
        checked(
            message["messages"] == [dict(role="user", content=row["prompt"])]
            and not message.get("tools")
        )
        checked(message["model"] == r["model"] == answer["model"])
        checked(
            answer["message"]["content"] == r["text"]
            and answer["done_reason"] == r["finish"] == row["status"]
        )
        checked(r["input_tokens"] == row["tokens"] + 23 == answer["prompt_eval_count"])
        checked(
            r["output_tokens"] == answer["eval_count"] and message["options"]["num_ctx"] == 4096
        )
        checked(answer["created_at"] == r["created"])
        yield dict(
            number=i,
            model=r["model"],
            prompt=row["prompt"],
            text=r["text"],
            sent=wire(src),
            received=wire(dst),
            tokens=[r["input_tokens"], r["output_tokens"]],
            case=row["case"],
            tag=row["tag"],
            status=row["status"],
            time=r["created"],
        )


def load(root):
    verify(root)
    spec = spec_from_file_location("writing_experiment", HERE.parent / "focus.py")
    method = module_from_spec(spec)
    spec.loader.exec_module(method)
    folder = root / "study"
    calls = {r["number"]: r for r in recorded(folder)}
    done = read(folder / "done.json")
    checked(len(calls) == done["count"] == 82)
    scores = read(root / "scores.json")
    judges = read(root / "locked.json")
    key = read(root / "order.json")
    checks = read(root / "inspected.json")
    cases = {}
    number = 0
    for r in read(root / "inputs.json"):
        name = r["id"]
        case_calls = {v["tag"]: n for n, v in calls.items() if v["case"] == name}
        plan = done["results"][name]
        split = plan["status"] == "split"
        checked(plan["status"] in ("split", "declined"))

        def replay(tag, prompt, limit, schema=None):
            nonlocal number
            number += 1
            recorded_call = calls[number]
            body = json.loads(recorded_call["sent"]["body"])
            checked(recorded_call["case"] == name and recorded_call["tag"] == tag)
            checked(
                recorded_call["prompt"] == prompt
                and body["options"]["num_predict"] == limit
                and body.get("format") == schema
            )
            return recorded_call["text"] if recorded_call["status"] == "stop" else None

        checked(method.compare(r["goal"], r["originals"], r["order"], replay) == plan)
        checked(
            list(case_calls)
            == (
                ["plan"]
                + [k for a in r["order"] for k in (["D"] if a == "D" else [a + "1", a + "2", a])]
                if split
                else ["plan", "D"]
            )
        )
        checked(plan["questions"] == json.loads(calls[case_calls["plan"]]["text"]))
        checked(
            all(
                r["goal"] in calls[n]["prompt"]
                and (k == "plan" or r["originals"] in calls[n]["prompt"])
                for k, n in case_calls.items()
            )
        )
        for k, reply in plan["answers"].items():
            final = calls[case_calls[k if split else "D"]]
            checked((final["text"] if final["status"] == "stop" else None) == reply)
        reviews = {a: [] for a in "DGFOW"}
        answers = {}
        prior = root.parent / "parity"
        original = read(prior / "cases" / (name + ".json"))
        reference = read(prior / "packets" / (name + "-1.json"))["reference"]
        comments = []
        for who in "12":
            tag = name + "-" + who
            raw = read(root / "blind" / (tag + ".json"))
            checked(all(raw[k] == original[k] for k in ("sources", "request")))
            checked(raw["reference"] == reference)
            comments.append(judges[tag]["reference"])
            for a in reviews:
                k = key[tag][a]
                x = raw["answers"][k]
                checked(x == answers.setdefault(a, x))
                reviews[a].append(judges[tag]["answers"][k])
        checked(all(answers[a] == s for a, s in plan["answers"].items()))
        checked(
            all(
                "".join(g["mark"] for g in reports) == scores["marks"][name][a]
                for a, reports in reviews.items()
            )
        )
        for a, old_method in [("O", "relate"), ("W", "single")]:
            events = list(rows(prior / "study" / f"{old_method}-{name}.jsonl"))
            text = [e["text"] for e in events if e["action"] == "result"]
            checked(text == ([] if answers[a] is None else [answers[a]]))
        cases[name] = dict(
            id=name,
            calls=case_calls,
            plan=plan["status"],
            answers=answers,
            reference=reference,
            comments=comments,
            grades=reviews,
            process=checks[name],
            goal=r["goal"],
            originals=r["originals"],
            sources=original["sources"],
            request=original["request"],
        )
    checked(number == len(calls))
    checked(len(cases) == 32 and sum(c["plan"] == "split" for c in cases.values()) == 3)
    info = [
        dict(id=n, plan=c["plan"], calls=c["calls"], goal=c["goal"][:145]) for n, c in cases.items()
    ]
    public = [{k: c[k] for k in ("case", "tag", "number", "status")} for c in calls.values()]
    for name, good in (("complete", "P"), ("substance", "PT")):
        checked(
            scores[name]["totals"]
            == {
                a: sum(all(g["mark"] in good for g in c["grades"][a]) for c in cases.values())
                for a in "DGFOW"
            }
        )
    verify(root)
    return SimpleNamespace(
        cases=cases,
        calls=calls,
        summary=dict(
            kind="writing",
            calls=public,
            cases=info,
            totals={name: scores[name]["totals"] for name in ("complete", "substance")},
            gradable=scores["gradable"],
        ),
    )


def server(root, port, feedback_folder, model=None):
    data = load(root)
    sources = dict(
        focus=(HERE.parent / "focus.py").read_text(), runner=(root / "write.py").read_text()
    )
    events = {f"call-{n}": [c] for n, c in data.calls.items()}
    events.update({f"case-{n}": [c] for n, c in data.cases.items()})

    def review(call):
        item = data.cases[call["case"]]
        return {k: item[k] for k in ("plan", "calls", "grades", "process", "reference", "comments")}

    return viewer(data, events, sources, review, feedback_folder, port, model)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--port", default=47875, type=int)
    args = parser.parse_args()
    server(args.folder, args.port, args.folder / "feedback").serve_forever()
