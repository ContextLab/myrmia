"""Offline controls for reader allowances and document sizes. No model or grading."""

from dataclasses import replace
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from myrmia import Client, DocumentOptions, PromptError, balances, diagnostics

from . import isolated_trial as smoke, study
from .isolated_service import require
from .isolated_trial import observe, report, trial

PUBLIC = study.ROOT / "plans/allocation/reader-capacity"
ENDPOINT = "http://127.0.0.1:21434/v1"
MODEL = trial.MODEL
PS = {"models": [dict(name=MODEL, digest=trial.DIGEST, context_length=262144)]}
LARGE = 96000
PLACEHOLDER = "End of simulated history."


def target():
    # Positions 1–30 were assigned to earlier long-paper series, even if interrupted.
    item, packet = study.tasks(replace(study.PASSAGE_TRIAL, offset=30))[0]
    require(item["paper"] == "1806.11322" and item["bytes"] == 79164, "Assignment changed")
    return item, packet


def rows(trace, kind):
    return report.rows(trace["events"], kind)


def simulate(
    source,
    answers,
    pooled,
    *,
    size=None,
    limit=16,
    wrong_model=None,
    labels=True,
    expected_return=None,
):
    sent = []

    def post(url, payload, **kw):
        require(url == ENDPOINT + "/chat/completions", "Unexpected destination")
        sent.append(json.loads(json.dumps(payload)))
        i = len(sent)
        text = answers[i - 1] if i <= len(answers) else PLACEHOLDER
        return dict(
            model="other" if i == wrong_model else MODEL,
            choices=[dict(message=dict(content=text, tool_calls=None), finish_reason="stop")],
            usage=dict(prompt_tokens=20, completion_tokens=5, total_tokens=25),
        )

    fault = None
    with (
        TemporaryDirectory() as tmp,
        patch.dict(os.environ, {"HOME": tmp, "MYRMIA_OPENJEV": "off"}, clear=True),
        patch.object(smoke.documents, "_get_json", return_value=PS),
        patch.object(smoke.adapter, "_get_json", return_value=PS),
        patch.object(smoke.adapter, "_post_json", side_effect=post),
    ):
        state = Path(tmp) / "state"
        with Client(state) as client:
            worker = client.add_worker(MODEL, endpoint=ENDPOINT, ollama=True)
            try:
                returned = client.ask(
                    source.prompt,
                    files={"paper.txt": source.text},
                    worker=worker,
                    sole_model=True,
                    paragraph_labels=labels,
                    shared_pool=pooled,
                    documents=DocumentOptions(section_bytes=size) if size else None,
                    max_calls=limit,
                )
            except PromptError as error:
                fault = error
            history = observe.read(client, source)
            if expected_return is not None:
                require(fault is None and returned == expected_return, "Unexpected caller reply")
            if fault is None:
                require(history[2] == [returned], "Caller output changed")
        with Client(state) as reopened:
            require(history == observe.read(reopened, source), "Restart changed result")
    trace = history[0]
    ledger = trace["balance"]
    tx = rows(trace, "send")
    rx = rows(trace, "receive")
    require(
        ledger == balances.reconcile(trace)
        and ledger["ceiling"] == limit
        and ledger["uncommitted"] == limit - len(sent)
        and ledger["dispatched"] == len(sent)
        and not any(ledger[k] for k in ("held", "discrepancies", "without_reply", "cancelled"))
        and sent == [s["payload"] for s in tx]
        and [s["call"] for s in tx] == [r["call"] for r in rx]
        and not rows(trace, "response"),
        "Simulation did not reconcile",
    )
    return trace, fault


def original():
    ref = PUBLIC.parent / "isolated-worker/smoke-results.json"
    proof = json.loads(ref.read_bytes())["sha256"]
    for name, expected in proof.items():
        require(trial.digest((smoke.ATTEMPT / name).read_bytes()) == expected, "Changed receipt")
    data = smoke.load("capture")
    result = smoke.audit(data, smoke.load("wire"), smoke.load("cold")["endpoint"], smoke.packet())
    require(smoke.load("summary") == result and result["calls"] == 5, "Unexpected baseline")
    return data["trace"]


def normalized(trace):
    return [
        json.dumps(s["payload"], sort_keys=True).replace(trace["run_id"], "RUN")
        for s in rows(trace, "send")
    ]


def compare(trace):
    source = smoke.packet()
    answers = [r["content"] for r in rows(trace, "receive")]
    fixed, error = simulate(source, answers, False)
    pool, tail = simulate(source, answers, True)
    require(error and diagnostics.READER_SPENT in str(error), "Expected reader stop")
    require(normalized(trace) == normalized(fixed), "Default requests changed")
    require(not rows(fixed, "note"), "Unexpected note")
    for t in (fixed, pool):
        require([r["content"] for r in rows(t, "receive")[:5]] == answers, "Reply changed")
        for ref, send in zip(rows(trace, "send"), rows(t, "send")[:5], strict=True):
            role = send["role"]
            require(
                role["kind"] == ref["role"]["kind"]
                and role.get("task", "").replace(t["run_id"], "RUN")
                == ref["role"].get("task", "").replace(trace["run_id"], "RUN"),
                "Assignment changed",
            )
        [first, *_] = rows(t, "workspace")
        require(first["command"] == answers[3] and first["result"].get("error"), "Mixed command")
    tx = rows(pool, "send")
    first, second, third = tx[3:6]
    [pending] = rows(pool, "workspace")[1:]
    [note] = rows(pool, "note")
    proposed = [p for p in rows(pool, "pool") if p["decision"] == "proposed"]
    [published] = [p for p in rows(pool, "pool") if p["decision"] == "note published"]
    [receipt] = [
        e for e in pool["events"] if e["kind"] == "receive" and e["data"]["call"] == third["call"]
    ]
    [event] = [e for e in pool["events"] if e["kind"] == "note"]
    require(
        first["role"] == second["role"] == third["role"] == note["author"]
        and [p["previous_call"] for p in proposed]
        == [second["pool_parent"], third["pool_parent"]]
        == [first["call"], second["call"]]
        and pending["command"] == answers[4]
        and pending["result"] == dict(pending=True)
        and note["note"] == json.loads(answers[4].removeprefix("MYRMIA "))["note"]
        and published["call"] == third["call"]
        and receipt["id"] < event["id"]
        and receipt["data"]["identity"] == "match"
        and tail
        and tail.category == "verification",
        "Invalid continuation",
    )
    return dict(
        recorded_replies=len(answers),
        fixed_remaining=fixed["balance"]["uncommitted"],
        shared_prompts_changed=[
            i
            for i, (a, b) in enumerate(zip(normalized(trace), normalized(pool)[:5], strict=True), 1)
            if a != b
        ],
        shared_optional_before=[p["optional"] for p in proposed],
        shared_optional_after=published["optional"],
        shared_remaining=pool["balance"]["uncommitted"],
        shared_simulated_tail=len(tx) - len(answers),
        shared_tail_stop=tail.category,
    )


def sizing(source, draft, size, pooled):
    filler = '{"answer":"Simulation only","evidence":[]}'
    answers = [draft] + [filler.replace("only", f"only {i:02}") for i in range(15)]
    t, _ = simulate(source, answers, pooled, size=size)
    docs = {task["id"]: json.loads(task["document"]) for task in t["tasks"] if task["document"]}
    sections = merges = 0
    spans = []
    raw = source.text.encode()
    root = []
    handoff = candidate = None
    for send, receipt in zip(rows(t, "send"), rows(t, "receive"), strict=True):
        role = send["role"]
        doc = docs.get(role.get("task"))
        prompt = send["payload"]["messages"][0]["content"]
        require(not send["payload"].get("tools"), "Unexpected native tools")
        if role["kind"] != "draft":
            require(source.prompt in prompt, "Missing request")
        if doc and "collection" in doc["scopes"]:
            handoff = receipt["content"]
        if doc and not doc["level"]:
            sections += 1
            i, j = doc["start"], doc["end"]
            passage = raw[i:j]
            require(
                trial.digest(passage) == doc["sha256"] and passage.decode() in prompt,
                "Source missing",
            )
            spans.append((i, j))
        elif doc:
            merges += 1
        elif role["kind"] != "draft":
            require(handoff and handoff in prompt, "Missing final reader summary")
            require(
                "MYRMIA" in prompt and ("LOOKUP" in prompt) == (role["kind"] == "integrate"),
                "Changed text tool instructions",
            )
            if role["kind"] == "verify":
                require(candidate and "ANSWER:\n" + candidate in prompt, "Wrong draft")
            else:
                candidate = receipt["content"]
            root.append(role["kind"])
    end = 0
    for start, stop in sorted(spans):
        require(start <= end and stop > start, "Gap in coverage")
        end = max(end, stop)
    require(end == len(raw) and root == ["integrate", "verify"], "Incomplete route")
    return dict(
        bytes=len(raw),
        section_bytes=size,
        shared_pool=pooled,
        sections=sections,
        merges=merges,
        root=root,
        calls=t["balance"]["dispatched"],
        uncommitted=t["balance"]["uncommitted"],
    )


def run():
    trace = original()
    _, paper = target()
    # Use a neutral, fixed plan for both sizing inputs. No live answer is replayed here.
    draft = json.dumps(
        dict(
            title="Read the supplied document",
            instructions="Use paper.txt to answer the user.",
            check="Follow the requested output format.",
            subtasks=[],
        )
    )
    return dict(
        simulated=True,
        continuations=compare(trace),
        sizing=[
            sizing(source, draft, size, pooled)
            for source in (smoke.packet(), paper)
            for size in (12000, LARGE)
            for pooled in (False, True)
        ],
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    print(json.dumps(run(), indent=2))
