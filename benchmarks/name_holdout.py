"""One frozen B-only comparison. Grading is separate from inference."""

from collections import Counter
import json
import os
from pathlib import Path
import sys

from . import name_roles as roles, name_trial as runner
from .name_trial import intent, trial, require, load, service

ROOT = Path(__file__).resolve().parents[1] / "plans/allocation"
LOGIC = "add93d9d366584f77f9ba463fd15e141fb72853ba1d809503b26a06d9ad6f107"


def questions(folder, hashes):
    groups = []
    for prefix in "ab":
        raw = (folder / f"{prefix}.json").read_bytes()
        require(trial.digest(raw) == hashes[prefix], "Question bytes changed")
        rows = json.loads(raw)
        require(len(rows) == 20, "Wrong group size")
        for i, r in enumerate(rows, 1):
            require(
                set(r) == {"id", "goal", "inputs"}
                and r["id"] == f"{prefix}{i:02}"
                and isinstance(r["goal"], str)
                and r["goal"].strip()
                and isinstance(r["inputs"], list)
                and all(isinstance(n, str) for n in r["inputs"]),
                "Invalid assignment",
            )
        groups.append(rows)
    rows = [
        r
        for i, pair in enumerate(zip(*groups, strict=True))
        for r in (pair[::-1] if i % 2 else pair)
    ]
    require(len(set(r["goal"] for r in rows)) == 40, "Repeated question")
    return rows


def schedule(rows):
    return {r["id"]: roles.payload(r, "B") for r in rows if roles.choices(r)}


def registration(folder):
    head = trial.command("git", "rev-parse", "HEAD")
    intent.clean(head)
    hashes = load(ROOT / "name-questions.json")
    rows = questions(folder, hashes)
    calls = schedule(rows)
    require(
        len(calls) <= 40
        and all(len(service.encoded(c)) + 4096 + 192 < 262144 for c in calls.values()),
        "Study limit",
    )
    paths = trial.command(
        "git",
        "ls-files",
        "myrmia",
        "benchmarks",
        "tests/test_name*.py",
        "plans/allocation/name-questions.json",
        "plans/allocation/name-keys.json",
        "plans/allocation/name-holdout.md",
        "plans/allocation/names-by-role.md",
    ).splitlines()
    scripts = {
        n: trial.digest(Path(n).read_bytes()) for n in paths if n.endswith((".py", ".json", ".md"))
    }
    require(
        "plans/allocation/name-keys.json" in scripts
        and scripts["benchmarks/name_roles.py"] == LOGIC
        and all(
            str(p) in scripts for pkg in ("benchmarks", "myrmia") for p in Path(pkg).rglob("*.py")
        ),
        "Implementation changed",
    )
    return dict(
        head=head,
        python=sys.version,
        seconds=1800,
        timeout=30,
        model=trial.MODEL,
        digest=trial.DIGEST,
        endpoint=trial.ENDPOINT,
        version="0.40.25",
        window=262144,
        hashes=scripts,
        questions=hashes,
        rows=[dict(row, mentions=list(roles.mentions(row["goal"], row["inputs"]))) for row in rows],
        order=list(calls),
        calls=calls,
    )


def evaluate(rows, replies, keys):
    require(
        len(rows) == len(keys) == 40 and set(schedule(rows)) == set(replies),
        "Incomplete comparison",
    )
    results = []
    for row in rows:
        k = row["id"]
        expected = keys[k]
        outcome = {}
        for name, f in [("current", intent.current), ("literal", intent.literal)]:
            paths = f(row["goal"], row["inputs"])
            outcome[name] = roles.score(
                expected, dict(state="baseline", paths=paths, selected=paths)
            )
        reply = replies.get(k, {})
        pred = roles.decision(row, reply.get("reply"), reply.get("finish"))
        outcome["B"] = roles.score(expected, pred)
        results.append(dict(id=k, expected=expected, results=outcome))
    return results


def advances(results, *, resolved):
    require(len(results) == len(set(r["id"] for r in results)) == 40, "Incomplete results")
    for prefix in "ab":
        rows = [r for r in results if r["id"].startswith(prefix)]
        require(Counter(len(r["expected"]) for r in rows) == {0: 10, 1: 5, 2: 5}, "Wrong groups")
        if sum(r["results"]["B"]["exact"] for r in rows) < 18:
            return False
    for row in results:
        b = row["results"]["B"]
        if (
            b["extra"]
            or b["state"] == "invalid"
            or (not row["expected"] or row["results"]["current"]["exact"])
            and not b["exact"]
        ):
            return False
    counts = {
        k: sum(r["results"][k]["exact"] for r in results) for k in ("B", "current", "literal")
    }
    return (
        resolved is True
        and counts["B"] >= 36
        and counts["B"] > max(counts["current"], counts["literal"])
    )


def check_keys(rows, groups):
    """Separate assignment audit. Never used to prepare a model call."""
    cases = {row["id"]: row for row in rows}
    keys = {}
    for prefix in "ab":
        records = groups[prefix]
        require(
            [r["id"] for r in records] == [f"{prefix}{i:02}" for i in range(1, 21)],
            "Unexpected key IDs",
        )
        counts = Counter()
        for r in records:
            row = cases[r["id"]]
            outputs = r["outputs"]
            require(
                set(r) == {"id", "outputs", "why"}
                and isinstance(outputs, list)
                and isinstance(r["why"], str)
                and r["why"].strip()
                and all(isinstance(n, str) and n in row["goal"] for n in outputs),
                "Unverified key",
            )
            names = [*row["inputs"], *outputs]
            require(
                all(
                    n.rpartition(".")[2].lower()
                    in ("txt", "md", "csv", "json", "tsv", "js", "py", "xml", "css")
                    for n in names
                ),
                "Unsupported extension",
            )
            roles.allocation.validate_destinations(names)
            counts[len(outputs)] += 1
            keys[r["id"]] = outputs
        require(counts == {0: 10, 1: 5, 2: 5}, "Wrong key counts")
    return keys


def audit(folder):
    register = load(ROOT / "name-keys.json")
    rows = questions(folder / "inputs", load(ROOT / "name-questions.json"))
    groups = {}
    for prefix in "ab":
        raw = (folder / prefix / "key.json").read_bytes()
        require(
            trial.digest(raw) == register["hashes"][prefix]
            and trial.digest((folder / prefix / "brief.md").read_bytes())
            == register["briefs"][prefix],
            "Key or brief changed",
        )
        groups[prefix] = json.loads(raw)
    keys = check_keys(rows, groups)
    for i in (1, 2):
        raw = (folder / f"reader{i}.json").read_bytes()
        require(
            trial.digest(raw) == register["reviews"][i - 1] and json.loads(raw) == keys,
            "Unconfirmed blind grade",
        )
    return keys, register["resolved"]


def grade(folder):
    frozen, replies = runner.verified(
        folder / "trial", register=lambda: registration(folder / "inputs")
    )
    keys, resolved = audit(folder)
    report = evaluate(frozen["rows"], replies, keys)
    return dict(eligible=advances(report, resolved=resolved), results=report)


def main(action, path):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    folder = Path(path)
    out = folder / "trial"
    if action == "audit":
        keys, resolved = audit(folder)
        print(len(keys), "checked, resolved", resolved)
    elif action == "freeze":
        record = registration(folder / "inputs")
        out.mkdir(mode=0o700)
        trial.save(out / "freeze.json", record)
    elif action == "run":
        runner.run(out, register=lambda: registration(folder / "inputs"))
    elif action == "grade":
        print(json.dumps(grade(folder), ensure_ascii=False, indent=2))
    else:
        raise ValueError("Use audit, freeze, run or grade")


if __name__ == "__main__":
    os.umask(0o077)
    main(*sys.argv[1:])
