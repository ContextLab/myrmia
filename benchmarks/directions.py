"""Compare two archived readers on the same requests. No generation or grading model."""

from collections import Counter
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
import time

from . import intent, queued_trial as trial


BASE = "e5b2a029fb26732ff99101c0f0445b76ec68490d"
FROZEN = "c0233677f59a431d801d4db0038dcf03b9bc7b99fa8641e93b9c921467734cf9"
FRESH = "d89f43bb4f238d90f1fc29d50b96b3ed2dc6a36fed745ae31c63837096bc6940"
PLAN = Path("plans/allocation/named-directions.md")
READER = """
import json,sys,time
from pathlib import Path
root=Path.cwd().resolve()
sys.path.insert(0,str(root))
from benchmarks import intent
from myrmia import allocation
for module in (intent, allocation):
    if not Path(module.__file__).resolve().is_relative_to(root):
        raise ValueError("Archive import failed")
answers=[]
for goal, inputs in json.load(sys.stdin):
    start=time.perf_counter_ns()
    found=intent.current(goal,inputs)
    answers.append([found,time.perf_counter_ns()-start])
json.dump(answers,sys.stdout)
"""


def archived(head, rows):
    source = subprocess.check_output(["git", "archive", head])
    with TemporaryDirectory() as folder:
        with tarfile.open(fileobj=io.BytesIO(source)) as archive:
            archive.extractall(folder, filter="data")
        wire = json.dumps([(r["goal"], r["inputs"]) for r in rows])
        return json.loads(
            subprocess.check_output(
                [sys.executable, "-I", "-B", "-c", READER], cwd=folder, input=wire, text=True
            )
        )


def summarize(rows, baseline, proposed):
    decisions = []
    for row, (old, t1), (new, t2) in zip(rows, baseline, proposed, strict=True):
        gold = row["outputs"]
        decisions.append(
            dict(
                expected=gold,
                current=old,
                candidate=new,
                scores=dict(current=intent.score(old, gold), candidate=intent.score(new, gold)),
                lost=sorted(set(old).intersection(gold) - set(new)),
                lost_match=old == gold and new != gold,
                extras=sorted(set(new) - set(gold)),
                added_wrong=sorted(set(new) - set(gold) - set(old)),
                missing=sorted(set(gold) - set(new)),
                nanoseconds=dict(current=t1, candidate=t2),
            )
        )
    methods = {}
    for key in ("current", "candidate"):
        counts = Counter(r["scores"][key] for r in decisions)
        methods[key] = dict(
            exact=counts["exact"],
            outcomes=dict(counts),
            missing=sum(len(set(r["expected"]) - set(r[key])) for r in decisions),
            extras=sum(len(set(r[key]) - set(r["expected"])) for r in decisions),
            nanoseconds=sum(r["nanoseconds"][key] for r in decisions),
        )
    return dict(
        rows=decisions,
        methods=methods,
        preserved=all(not (r["lost"] or r["lost_match"] or r["added_wrong"]) for r in decisions),
        empty_ok=all(not r["candidate"] for r in decisions if not r["expected"]),
        paired=intent.comparison(decisions, "candidate"),
    )


def passed(groups):
    for name, group in groups.items():
        if not group["preserved"] or not group["empty_ok"]:
            return False
        methods = group["methods"]
        exact = methods["candidate"]["exact"]
        if name == "fresh":
            if exact <= methods["current"]["exact"] and exact != 24:
                return False
        elif (
            methods["candidate"]["extras"]
            or exact < dict(development=26, replays=2, controls=10)[name]
        ):
            return False
    return set(groups) == {"development", "replays", "controls", "fresh"}


def compare(folder, fresh=None):
    if not __debug__:
        raise ValueError("Checks must be enabled")
    head = trial.command("git", "rev-parse", "HEAD")
    intent.clean(head)
    folder.mkdir(mode=0o700)
    trial.save(
        folder / "freeze.json",
        dict(
            candidate=head,
            original=BASE,
            script=trial.digest(Path(__file__).read_bytes()),
            plan=trial.digest(PLAN.read_bytes()),
            fixtures={k: intent.HASH[k] for k in ("development", "controls")},
            fresh=FRESH if fresh else None,
            baseline=FROZEN,
            utc=time.time(),
            python=sys.version,
        ),
    )
    rows = intent.development()
    cuts = {"development": (0, 36), "replays": (36, 38), "controls": (38, 48)}
    if fresh:
        raw = fresh.read_bytes()
        if trial.digest(raw) != FRESH:
            raise ValueError("Wrong independent cases")
        cases = json.loads(raw)
        if Counter(len(r["outputs"]) for r in cases) != {0: 8, 1: 8, 2: 8}:
            raise ValueError("Wrong group sizes")
        rows.extend(cases)
        cuts["fresh"] = (48, 72)
    old = archived(BASE, rows)
    frozen = (json.dumps([p for p, t in old[:48]], ensure_ascii=False, indent=2) + "\n").encode()
    if trial.digest(frozen) != FROZEN:
        raise ValueError("Earlier predictions changed")
    new = archived(head, rows)
    intent.clean(head)
    groups = {key: summarize(rows[a:b], old[a:b], new[a:b]) for key, (a, b) in cuts.items()}
    trial.save(
        folder / "results.json",
        dict(
            freeze=trial.digest((folder / "freeze.json").read_bytes()),
            groups=groups,
            passed=passed(groups),
        ),
    )
    print({k: [m["exact"] for m in group["methods"].values()] for k, group in groups.items()})
    if fresh:
        print("All gates passed", passed(groups))


if __name__ == "__main__":
    compare(*map(Path, sys.argv[1:]))
