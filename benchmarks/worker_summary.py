"""Recompute the public prompt comparison and separate model decisions from repairs."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from myrmia.task_graph import require
from .prompt_quality import cases
from .worker_scale import long_case


def report(folder):
    expected = {case: list(answer) for case, _, _, answer in (*cases(), long_case())}
    for study in ("direct", "workspace-first", "harness", "joins", "scale", "recursive"):
        path = folder / (study + ".jsonl")
        counts = {}
        seen = set()
        for row in map(json.loads, path.read_text().splitlines()):
            if "case" not in row:
                continue
            model, case = row["model"], row["case"]
            key = model, case, row.get("layout"), row.get("detailed")
            require(key not in seen, "Repeated condition")
            seen.add(key)
            if study == "joins":
                from .task_cases import dispatch_cases, dispatch_oracle

                truth = list(dispatch_oracle(next(dispatch_cases(case)))[0])
            else:
                truth = expected[case]
            require(truth == row["expected"] and row["correct"] == (truth == row["answer"]))
            c = counts.setdefault(model, Counter())
            c["cases"] += 1
            c["correct"] += int(row["correct"])
            c["seconds"] += row["seconds"]
            trace = row["trace"]
            require(len(trace) == len(row["prompts"]))
            for t, prompt in zip(trace, row["prompts"]):
                require(t["prompt"] == sha256(prompt.encode()).hexdigest())
                require(t["inputs"] + 48 <= 1024 and t["outputs"] <= 48)
                c["inputs"] += t["inputs"]
                c["outputs"] += t["outputs"]
                c["calls"] += 1
                c["truncated"] += int(t["finish"] == "length")
            if study == "direct":
                require(len(trace) == 1)
                style = row["layout"] + (" detailed" if row["detailed"] else " brief")
                c[style] += int(row["correct"])
            elif model != "exact":
                counts_row = row["counters"]
                require(counts_row["calls"] == len(trace))
                for k in (
                    "accepted",
                    "wrong",
                    "error",
                    "invalid",
                    "exact",
                    "requests",
                    "repeated",
                    "object_splits",
                    "replans",
                    "no_room",
                ):
                    c[k] += counts_row.get(k, 0)
                c["no_repairs"] += int(not counts_row.get("exact"))
                if row.get("events"):
                    c["whole"] += int(row["events"][0] == ["whole", "accepted"])
        totals = {"llama3b": 4, "openjev9b": 4, "qwen35b": 4}
        if study == "direct":
            totals = dict.fromkeys(totals, 16)
        if study == "joins":
            totals = {"llama3b": 2}
        if study in ("scale", "recursive"):
            totals = {"exact": 5, "llama3b": 1}
            if study == "scale":
                totals["qwen35b"] = 1
        require({m: c["cases"] for m, c in counts.items()} == totals, "Missing model conditions")
        for model, c in counts.items():
            c["seconds"] = round(c["seconds"], 3)
            print(study, model, dict(c))


if __name__ == "__main__":
    report(Path(__file__).resolve().parents[1] / "plans" / "small-worker")
