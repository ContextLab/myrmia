"""Paired HotpotQA distractor evaluation. Run with python -m benchmarks.hotpot --help."""

from benchmarks import study_gate
import argparse
import hashlib
import json
import math
import re
import statistics
import string
import tempfile
import time
from collections import Counter
from pathlib import Path

from myrmia import Client, LM_STUDIO, OLLAMA, WorkerRequest
from myrmia.workers import OpenAICompatWorker
from myrmia.workers.openai_compat import local_chat_model


def sample(path, count):
    """Freeze the order using question IDs alone. No filtering for length or difficulty."""
    study_gate.legacy_entry("hotpot.sample")
    with path.open() as source:
        rows = sorted(
            map(json.loads, source),
            key=lambda r: hashlib.sha256(("myrmia-v1/" + r["id"]).encode()).digest(),
        )
    if not 1 <= count <= len(rows) or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Check sample size and unique IDs")
    return rows[:count]


def normalize(text):
    stripped = text.lower().translate(str.maketrans("", "", string.punctuation))
    return " ".join(re.sub(r"\b(a|an|the)\b", " ", stripped).split())


def overlap(predicted, gold):
    matches = sum((Counter(predicted) & Counter(gold)).values())
    return matches / max(len(predicted), 1), matches / max(len(gold), 1)


def f1(p, r):
    return 2 * p * r / (p + r) if p + r else 0.0


def score(row, answer, sources):
    """HotpotQA v1 answer, supporting fact and joint metrics. Score after inference."""
    pred, gold = normalize(answer), normalize(row["answer"])
    ap, ar = overlap(pred.split(), gold.split())
    if pred != gold and {pred, gold} & {"yes", "no", "noanswer"}:
        ap = ar = 0
    facts = row["supporting_facts"]
    expected = set(zip(facts["title"], facts["sent_id"]))
    actual = set(map(tuple, sources))
    sp, sr = overlap(actual, expected)
    return dict(
        em=int(pred == gold),
        f1=f1(ap, ar),
        sp_em=int(actual == expected),
        sp_f1=f1(sp, sr),
        joint_em=int(pred == gold and actual == expected),
        joint_f1=f1(ap * sp, ar * sr),
    )


def passages(context):
    return {
        f"{chr(65 + i)}{j}": (title, j, sentence.strip())
        for i, (title, sentences) in enumerate(zip(context["title"], context["sentences"]))
        for j, sentence in enumerate(sentences)
    }


def refs(text):
    return list(dict.fromkeys(re.findall(r"\b[A-Z]\d+\b", text.upper())))


def parse_answer(lines, response):
    raw, _, citations = response.partition("|")
    sources = [list(lines[k][:2]) if k in lines else [k, -1] for k in refs(citations)]
    return {"answer": raw.strip(), "sources": sources}


def predict(client, model, question, context, mode):
    """Give workers only the question and source text. Gold never enters a task."""
    study_gate.legacy_entry("hotpot.predict")
    lines = passages(context)
    traces = []
    start = time.monotonic()

    def call(role, prompt):
        reply = model.run(WorkerRequest(prompt=prompt, temperature=0, max_output_tokens=128))
        traces.append(dict(role=role, text=reply.content, error=reply.error, usage=reply.usage))
        return reply.content if reply.ok else ""

    def text(keys):
        return "\n".join(f"[{k}] {lines[k][0]}: {lines[k][2]}" for k in keys)

    def reader(request):
        group = request.meta["task_id"].split(":")[-1]
        keys = [k for k in lines if (k[0] < "F") == (group == "first")]
        prompt = (
            "Select up to four sentence IDs that could help answer the question, "
            "including intermediate links to other articles. Use only these articles. "
            "Return IDs only, separated by commas, or NONE.\n"
            f"Question: {question}\n{text(keys)}\nQuestion: {question}"
        )
        ids = [k for k in refs(call(group, prompt)) if k in keys][:4]
        return ",".join(ids) or "NONE"

    def answer(evidence):
        prompt = (
            "Answer using the articles below. Return only a short exact span from the text "
            "or yes or no, followed by | then the minimal set of supporting sentence IDs "
            "including all intermediate steps, separated by commas. Example: Paris | A0,D2. "
            f"No explanation.\nQuestion: {question}\n{text(evidence)}\nQuestion: {question}"
        )
        return call("answer", prompt)

    def merge(request):
        selected = sorted(
            {
                k
                for p in Path(request.workspace).glob("child-*.txt")
                for k in refs(p.read_text())
                if k in lines
            }
        )
        return answer(selected)

    if mode == "direct":
        response = answer(lines)
    else:
        read = client.scripted("reader", reader)
        owner = client.scripted("owner", merge)
        tasks = [dict(id=key, goal=question, worker=read) for key in ("first", "second")]
        root = dict(id="resolve", goal=question, worker=owner, children=["first", "second"])
        run = client.submit_plan(question, dict(root=root, tasks=tasks), max_calls=3).wait(400)
        if run.status != "completed":
            raise RuntimeError(run.snapshot()["run"]["error"])
        response = run.artifacts()[0].read_text()
    return dict(
        **parse_answer(lines, response),
        calls=traces,
        seconds=round(time.monotonic() - start, 3),
    )


def audit(row, record):
    """Independently reconstruct what was visible to the final worker."""
    lines = passages(row["context"])
    selected = set()
    if record["mode"] == "direct":
        selected.update(lines)
    for call in record["calls"]:
        role = call["role"]
        if role not in ("first", "second") or call.get("error"):
            continue
        valid = [k for k in refs(call["text"]) if k in lines and (k[0] < "F") == (role == "first")]
        selected.update(valid[:4])
    shown = {lines[k][:2] for k in selected}
    facts = row["supporting_facts"]
    gold = set(zip(facts["title"], facts["sent_id"]))
    cited = set(map(tuple, record["sources"]))
    # Keep unsupported IDs as false positives, even on a lucky guess.
    strict = score(
        row, record["answer"], [key if key in shown else ("", i) for i, key in enumerate(cited)]
    )
    return dict(
        shown=len(shown),
        total=len(lines),
        expected=len(gold),
        retained=len(shown & gold),
        unseen=len(cited - shown),
        cited=len(cited),
        strict_joint_f1=strict["joint_f1"],
        strict_joint_em=strict["joint_em"],
    )


def summarize(records):
    for mode in ("direct", "readers"):
        group = [r for r in records if r["mode"] == mode]
        calls = [c for r in group for c in r["calls"]]
        audits = [r["audit"] for r in group]
        print(
            "All supporting facts available",
            sum(a["expected"] == a["retained"] for a in audits),
            "out of",
            len(group),
            "questions. Supporting facts retained",
            sum(a["retained"] for a in audits),
            "out of",
            sum(a["expected"] for a in audits),
            "no sentences available",
            sum(a["shown"] == 0 for a in audits),
            "answers with unseen citations",
            sum(a["unseen"] > 0 for a in audits),
            "visible-only joint F1",
            round(100 * statistics.mean(a["strict_joint_f1"] for a in audits), 2),
        )
        print(
            mode,
            len(group),
            "questions,",
            len(calls),
            "calls,",
            sum(bool(c["error"]) for c in calls),
            "errors affecting",
            sum(any(c["error"] for c in r["calls"]) for r in group),
            "questions,",
            round(sum(r["seconds"] for r in group), 1),
            "s,",
            sum(c["usage"].get("total_tokens", 0) for c in calls),
            "reported tokens from",
            sum("total_tokens" in c["usage"] for c in calls),
            "calls",
        )
        print(
            "Exact counts",
            {k: sum(r["scores"][k] for r in group) for k in ("em", "sp_em", "joint_em")},
        )
        print(
            "Exact answers missing at least one labeled supporting fact",
            sum(
                r["scores"]["em"] and r["audit"]["retained"] < r["audit"]["expected"] for r in group
            ),
        )
        print(
            {
                k: round(statistics.mean(r["scores"][k] for r in group) * 100, 2)
                for k in group[0]["scores"]
            }
        )
    failed = {r["id"] for r in records if any(c["error"] for c in r["calls"])}
    print("Sensitivity check excluding both sides of pairs with failed calls")
    for mode in ("direct", "readers"):
        clean = [r for r in records if r["mode"] == mode and r["id"] not in failed]
        print(
            mode,
            len(clean),
            "questions",
            {k: sum(r["scores"][k] for r in clean) for k in ("em", "joint_em")},
        )
    for metric in ["em", "joint_em"]:
        paired = {(r["id"], r["mode"]): r["scores"][metric] for r in records}
        changes = Counter(
            paired[i, "readers"] - paired[i, "direct"] for i, m in paired if m == "direct"
        )
        n = changes[1] + changes[-1]
        p = min(1, 2 * sum(math.comb(n, k) for k in range(min(changes[1], changes[-1]) + 1)) / 2**n)
        print(metric, "gains", changes[1], "losses", changes[-1], "paired exact p", round(p, 4))


def rescore(cases, records):
    """Rebuild answer and visibility from call traces, ignoring saved scores."""
    expected = Counter((i, mode) for i in cases for mode in ("direct", "readers"))
    if (
        Counter((r["id"], r["mode"]) for r in records) != expected
        or len({r["model"] for r in records}) != 1
    ):
        raise ValueError("Expected one complete pair per question from a single model")
    for record in records:
        row = cases[record["id"]]
        calls = record["calls"]
        roles = ["answer"] if record["mode"] == "direct" else ["answer", "first", "second"]
        if sorted(c["role"] for c in calls) != roles or calls[-1]["role"] != "answer":
            raise ValueError("Incorrect call roles or missing final answer")
        response = "" if calls[-1]["error"] else calls[-1]["text"]
        parsed = parse_answer(passages(row["context"]), response)
        if any(k in record and record[k] != v for k, v in parsed.items()):
            raise ValueError("Saved predictions disagree with model responses")
        record.update(parsed)
        record["scores"] = score(row, record["answer"], record["sources"])
        record["audit"] = audit(row, record)
    return records


def replay(dataset, saved, count):
    study_gate.legacy_entry("hotpot.replay")
    cases = {r["id"]: r for r in sample(dataset, count)}
    records = list(map(json.loads, saved.read_text().splitlines()))
    return rescore(cases, records)


def main():
    study_gate.legacy_entry("hotpot.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "dataset", type=Path, help="Distractor validation JSONL, Hugging Face schema"
    )
    parser.add_argument("--count", type=int, default=64)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--rescore", type=Path, help="Check a saved run offline")
    target.add_argument("--ollama")
    target.add_argument("--lm-studio")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.rescore:
        records = replay(args.dataset, args.rescore, args.count)
        summarize(records)
        return
    if not args.output:
        parser.error("Provide a fresh --output path")
    model = args.ollama or args.lm_studio
    if not local_chat_model(model):
        parser.error("Use a locally served chat model")
    worker = OpenAICompatWorker("local", model=model, endpoint=OLLAMA if args.ollama else LM_STUDIO)
    cases = sample(args.dataset, args.count)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    records = []
    with (
        args.output.open("x") as output,
        tempfile.TemporaryDirectory() as tmp,
        Client(tmp) as client,
    ):
        for n, row in enumerate(cases):
            for mode in ("direct", "readers") if n % 2 == 0 else ("readers", "direct"):
                result = predict(client, worker, row["question"], row["context"], mode)
                grades = score(row, result["answer"], result["sources"])
                record = dict(
                    id=row["id"], model=model, mode=mode, type=row["type"], scores=grades, **result
                )
                record["audit"] = audit(row, record)
                records.append(record)
                print(json.dumps(record, ensure_ascii=False), file=output, flush=True)
            print(n + 1, "/", len(cases), flush=True)
    summarize(records)


if __name__ == "__main__":
    main()
