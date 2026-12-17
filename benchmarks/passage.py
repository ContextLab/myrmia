"""Two text indexes, one cross-article search and one local HotpotQA answer."""

from benchmarks import study_gate
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import tempfile
import time

from myrmia import Client, OLLAMA, WorkerRequest, select_articles
from myrmia.workers import OpenAICompatWorker
from myrmia.workers.openai_compat import _get_json

from . import hotpot, scale

MODES = {
    "original": "passage.jsonl",
    "linked": "passage-linked.jsonl",
    "all": "passage-all.jsonl",
    "revision": "passage-revision.jsonl",
}
SAMPLE_SHA256 = "72c2e4b9b5e78747df2a235be7dc55d1c0ee89b6175ff653f07cb0d7870c5ce5"


def index(context, start, end):
    """Pass every original title and paragraph to the cross-reader search."""
    return {
        chr(65 + i): (context["title"][i], " ".join(context["sentences"][i]))
        for i in range(start, end)
    }


def choose(question, articles, *, limit=3):
    ordered = {key: articles[key] for key in sorted(articles)}
    selected = select_articles(question, dict(ordered.values()), limit=limit)
    return [key for key, (title, _) in ordered.items() if title in selected]


def evidence(context, selected):
    return {k: v for k, v in hotpot.passages(context).items() if k[0] in selected}


def prompt(question, lines):
    text = "\n".join(f"[{k}] {title}: {sentence}" for k, (title, _, sentence) in lines.items())
    return (
        "Answer using the articles below. Return only a short exact span from the text "
        "or yes or no, followed by | then the minimal set of supporting sentence IDs "
        "including all intermediate steps, separated by commas. Example: Paris | A0,D2. "
        f"No explanation.\nQuestion: {question}\n{text}\nQuestion: {question}"
    )


def linked_prompt(question, lines):
    articles = []
    previous = None
    for key, (title, _, sentence) in lines.items():
        if title != previous:
            articles.append("\n" + title)
            previous = title
        articles.append(f"[{key}] {sentence}")
    return (
        "Answer a question by connecting facts from two Wikipedia articles. "
        "Identify the subject, then follow the link to the other article. "
        "For comparisons, check both subjects. Use only the supplied evidence.\n"
        f"Question: {question}\n" + "\n".join(articles) + f"\n\nQuestion: {question}\n"
        "First write a brief chain of evidence in at most 40 words. Put each supporting "
        "sentence ID in square brackets next to the fact it supports. Cite only the essential facts. "
        "Then on a new line write Answer: followed by the shortest exact answer copied from "
        "the articles, or yes or no. No explanation or citations on the answer line."
    )


def revision_prompt(question, lines, draft):
    articles = "\n".join(
        f"[{key}] {title}: {sentence}" for key, (title, _, sentence) in lines.items()
    )
    return (
        "Check an answer to a two-article question. Treat the draft as fallible. "
        "Use the articles to verify every link and correct any mistakes.\n"
        f"Question: {question}\nArticles:\n{articles}\nDraft:\n{draft}\nQuestion: {question}\n"
        "What exactly is being asked? Check the requested entity, relation, direction and "
        "answer type. Verify comparisons using both values. If the draft is right keep it. "
        "If the question asks whether something is true, answer yes or no. Otherwise copy "
        "only the specific name, number or phrase from the text. Return two lines only.\n"
        "Sources: the minimal supporting sentence IDs in square brackets, including both steps.\n"
        "Answer: the final short answer without any citations or explanations."
    )


def respond(model, selected, body, start):
    study_gate.legacy_entry("passage.respond")
    reply = model.run(WorkerRequest(prompt=body, temperature=0, max_output_tokens=128))
    return dict(
        selected=selected,
        sha256=hashlib.sha256(body.encode()).hexdigest(),
        text=reply.content,
        error=reply.error,
        usage=reply.usage,
        seconds=round(time.monotonic() - start, 3),
    )


def request_text(question, context, selected, mode, draft=None):
    lines = evidence(context, selected)
    if mode == "revision":
        return revision_prompt(question, lines, "" if draft["error"] else draft["text"])
    return (prompt if mode == "original" else linked_prompt)(question, lines)


def predict(client, model, question, context, mode, draft=None):
    study_gate.legacy_entry("passage.predict")
    start = time.monotonic()
    if mode == "revision":
        selected = draft["selected"]
    elif mode == "all":
        selected = list("ABCDEFGHIJ")
    else:
        selected = retrieve(client, question, context, limit=4 if mode == "four" else 3)
    body = request_text(question, context, selected, mode, draft)
    return respond(model, selected, body, start)


def retrieve(client, question, context, *, limit=3):
    study_gate.legacy_entry("passage.retrieve")
    def reader(request):
        first = request.meta["task_id"].endswith(":first")
        return json.dumps(index(context, 0, 5) if first else index(context, 5, 10))

    def merge(request):
        parts = {}
        for path in sorted(Path(request.workspace).glob("child-*.txt")):
            parts.update(json.loads(path.read_text()))
        if set(parts) != set("ABCDEFGHIJ"):
            raise ValueError("Incomplete reader index")
        return json.dumps(choose(question, parts, limit=limit))

    reader_id = client.scripted("index", reader)
    owner = client.scripted("join", merge)
    tasks = [dict(id=key, goal=question, worker=reader_id) for key in ("first", "second")]
    root = dict(id="resolve", goal=question, worker=owner, children=["first", "second"])
    run = client.submit_plan(question, dict(root=root, tasks=tasks), max_calls=3).wait(120)
    if run.status != "completed":
        raise RuntimeError(run.snapshot()["run"]["error"])
    return json.loads(run.artifacts()[0].read_text())


def collect(dataset, output, mode, assets):
    study_gate.legacy_entry("passage.collect")
    models = _get_json(scale.API + "tags")["models"]
    digest = next((m["digest"] for m in models if m["name"] == scale.SMALL), None)
    if digest != scale.WEIGHTS[scale.SMALL]:
        raise ValueError("Expected the original local llama3.2:3b weights")
    model = OpenAICompatWorker("local", model=scale.SMALL, endpoint=OLLAMA)
    cases = hotpot.sample(dataset, 64)
    drafts = [None] * len(cases)
    if mode == "revision":
        drafts = list(map(json.loads, (assets / MODES["linked"]).read_text().splitlines()))
        for case, draft in zip(cases, drafts, strict=True):
            check_prompt(case, draft, "linked")
    with output.open("x") as file, tempfile.TemporaryDirectory() as tmp, Client(tmp) as client:
        for i, case in enumerate(cases):
            row = predict(client, model, case["question"], case["context"], mode, drafts[i])
            print(
                json.dumps(dict(id=case["id"], model=scale.SMALL, digest=digest, **row)),
                file=file,
                flush=True,
            )
            print(i + 1, row["selected"], row["seconds"], row["error"], flush=True)


def parse(lines, response, mode):
    if mode == "original":
        return hotpot.parse_answer(lines, response)
    # Accept grouped citations, but never turn prose without an answer line into a guess.
    answers = re.findall(r"(?im)^[ \t]*\**answer\s*:\**[ \t]*(.+)$", response)
    answer = answers[0].strip() if len(answers) == 1 else ""
    cites = ",".join(re.findall(r"\[([^\[\]\n]+)\]", response))
    return dict(answer=answer, sources=hotpot.parse_answer(lines, "|" + cites)["sources"])


def check_prompt(case, record, mode, draft=None):
    """Rebuild the prompt without consulting the answer key or support labels."""
    question, context = case["question"], case["context"]
    selected = (
        list("ABCDEFGHIJ")
        if mode == "all"
        else choose(question, index(context, 0, 10), limit=4 if mode == "four" else 3)
    )
    body = request_text(question, context, selected, mode, draft)
    digest = hashlib.sha256(body.encode()).hexdigest()
    if (
        record["id"] != case["id"]
        or record["model"] != scale.SMALL
        or record["digest"] != scale.WEIGHTS[scale.SMALL]
        or record["selected"] != selected
        or record["sha256"] != digest
        or not isinstance(record["error"], str)
        or not isinstance(record["text"], str)
        or not isinstance(record["usage"], dict)
        or type(record["seconds"]) not in (float, int)
        or not math.isfinite(record["seconds"])
        or record["seconds"] <= 0
    ):
        raise ValueError("Mismatched question, weights, article selection, prompt or response")
    usage = record["usage"]
    if usage or not record["error"]:
        if (
            any(
                type(usage.get(k)) is not int or usage[k] <= 0
                for k in ("total_tokens", "prompt_tokens", "completion_tokens")
            )
            or usage["total_tokens"] != usage["prompt_tokens"] + usage["completion_tokens"]
            or usage["completion_tokens"] > 128
        ):
            raise ValueError("Invalid usage counters")
    return evidence(context, selected)


def score(case, record, mode, draft=None):
    lines = check_prompt(case, record, mode, draft)
    context = case["context"]
    parsed = parse(hotpot.passages(context), "" if record["error"] else record["text"], mode)
    shown = {line[:2] for line in lines.values()}
    expected = set(
        zip(case["supporting_facts"]["title"], case["supporting_facts"]["sent_id"], strict=True)
    )
    cited = set(map(tuple, parsed["sources"]))
    # Keep unseen references as false positives, even when the ID was a lucky guess.
    visible = hotpot.score(
        case, parsed["answer"], [ref if ref in shown else ("", i) for i, ref in enumerate(cited)]
    )
    return dict(
        id=case["id"],
        mode=mode,
        scores=hotpot.score(case, **parsed),
        audit=dict(
            shown=len(shown),
            retained=len(expected & shown),
            expected=len(expected),
            unseen=len(cited - shown),
            strict_joint_f1=visible["joint_f1"],
            strict_joint_em=visible["joint_em"],
        ),
        calls=[draft, record] if draft else [record],
        seconds=record["seconds"] + (draft["seconds"] if draft else 0),
    )


def compare(group, baseline):
    """Paired changes against the specified comparison on identical questions."""
    reference = {r["id"]: r["scores"]["em"] for r in baseline}
    changes = Counter(r["scores"]["em"] - reference[r["id"]] for r in group)
    a, b = changes[1], changes[-1]
    p = min(1, 2 * sum(math.comb(a + b, k) for k in range(min(a, b) + 1)) / 2 ** (a + b))
    return dict(gained=a, lost=b, p=round(p, 4))


def totals(group):
    calls = [c for r in group for c in r["calls"]]
    audits = [r["audit"] for r in group]
    return dict(
        exact={key: sum(r["scores"][key] for r in group) for key in ("em", "sp_em", "joint_em")},
        f1={
            key: round(100 * sum(r["scores"][key] for r in group) / len(group), 2)
            for key in ("f1", "sp_f1", "joint_f1")
        },
        visible_joint_f1=round(100 * sum(a["strict_joint_f1"] for a in audits) / len(group), 2),
        visible_joint_em=sum(a["strict_joint_em"] for a in audits),
        shown=sum(a["shown"] for a in audits),
        kept=sum(a["retained"] for a in audits),
        complete=sum(a["retained"] == a["expected"] for a in audits),
        unseen=sum(a["unseen"] > 0 for a in audits),
        calls=len(calls),
        failures=sum(bool(c["error"]) for c in calls),
        tokens=sum(c["usage"].get("total_tokens", 0) for c in calls),
        usage_count=sum(bool(c["usage"]) for c in calls),
        seconds=round(sum(r["seconds"] for r in group), 2),
    )


def replay(dataset, assets):
    study_gate.legacy_entry("passage.replay")
    cases = hotpot.sample(dataset, 64)
    # Check the original inputs and labels here, separately from inference.
    canonical = json.dumps(cases, sort_keys=True, separators=(",", ":")).encode()
    if hashlib.sha256(canonical).hexdigest() != SAMPLE_SHA256:
        raise ValueError("Expected the original 64 HotpotQA distractor questions")

    def read(filename):
        return list(map(json.loads, (assets / filename).read_text().splitlines()))

    baseline = hotpot.rescore({r["id"]: r for r in cases}, read("hotpot-llama3.jsonl"))
    if any(r["model"] != scale.SMALL for r in baseline):
        raise ValueError("Incorrect baseline")
    groups = {mode: [r for r in baseline if r["mode"] == mode] for mode in ("direct", "readers")}
    for mode, filename in MODES.items():
        # Revision reuses and pays for the same first call as the linked condition.
        drafts = read(MODES["linked"]) if mode == "revision" else [None] * len(cases)
        groups[mode] = [
            score(q, r, mode, draft)
            for q, r, draft in zip(cases, read(filename), drafts, strict=True)
        ]
    for mode, group in groups.items():
        print(mode, totals(group))
        if mode != "direct":
            print("vs original direct", compare(group, groups["direct"]))
    print("linked vs all", compare(groups["linked"], groups["all"]))
    print("revision vs linked", compare(groups["revision"], groups["linked"]))
    return groups


if __name__ == "__main__":
    study_gate.legacy_entry("passage.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--assets", type=Path, default=Path("docs/assets"))
    parser.add_argument("--collect", choices=MODES)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.collect:
        if not args.output:
            parser.error("Choose a fresh --output file")
        collect(args.dataset, args.output, args.collect, args.assets)
    elif args.output:
        parser.error("Select --collect to run inference")
    else:
        replay(args.dataset, args.assets)
