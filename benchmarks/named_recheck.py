"""Conditional named-file review diagnostic. Never publishes or modifies a submission."""

from collections import Counter
import json
import os
from pathlib import Path
import random
import re
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from myrmia import Client, answer_checks, documents, project, review_retry, shared_pool
from myrmia.controller import Controller
from . import name_trial as runner
from .name_trial import intent, require, service, trial
from .paired_recovery import rows
from .verifier_trial import PLAN

ROOT = Path(__file__).resolve().parents[1] / "plans/allocation/named-recheck"
INSTRUCTION = """

Perform a fresh text check from the original request and supplied evidence. The line
starting ## before the submitted file is a display label. Check every requirement
and exception, recompute quantities with units, and look for omissions, contradictions
and unsupported additions. The file must stand on its own. Do not use tools.
Return exactly one line. If anything is wrong, write FAIL and the specific fix.
If testing is necessary but unavailable, write NEEDS_TEST.
Only if fully correct write PASS followed by one JSON string containing an exact
substantive excerpt from a single body line. Use at least 3 whole words, 2 distinct
words and 12 non-space characters, at most 120 characters in total. Do not
quote the display label or a heading. No other text."""


def forms(name, body):
    shown = f"## {name}\n{body}"
    return ["PASS " + json.dumps(shown, ensure_ascii=False), 'PASS "' + shown + '"']


def eligible(name, body, reply):
    """Eligibility never turns an earlier reply into an approval."""
    return (
        bool(re.fullmatch(r"[a-z]+\.(txt|md)", name))
        and name != "response.txt"
        and len(body.splitlines()) > 1
        and body == body.strip()
        and "\r" not in body
        and not any(x in body for x in ('"', "\\"))
        and reply in forms(name, body)
        and bool(documents.quote_error(reply, body, minimum=1))
    )


def verdict(body, text, finish):
    """Return the decision or a refusal reason. A proposed fix still needs two votes."""
    if finish != "stop":
        return "length"
    if not text.strip():
        return "empty"
    if len(text.splitlines()) != 1 or text != text.strip():
        return "format"
    if text == "NEEDS_TEST":
        return "needs test"
    if re.match(r"^(MYRMIA|LOOKUP)\b", text):
        return "tool request"
    if text.startswith("FAIL "):
        fix = text[5:]
        if (
            fix != fix.strip()
            or len(re.findall(r"\w+", fix)) < 3
            or re.search(r"(?i)\b(PASS|FAIL|NEEDS_TEST|MYRMIA|LOOKUP)\b", fix)
        ):
            return "ambiguous"
        return "pending"
    quotes = review_retry.quotes(text)
    if len(quotes) != 1 or not text.startswith('PASS "'):
        return "format"
    if Controller._rubric_verdict({}, body, text)[0] is not True:
        return "invalid quote"
    q = quotes[0]
    words = re.findall(r"\w+", q.casefold())
    if (
        len(q) > 120
        or q != q.strip()
        or len(q.splitlines()) != 1
        or len(words) < 3
        or len(set(words)) < 2
        or len("".join(q.split())) < 12
    ):
        return "weak quote"
    for line in body.splitlines()[1:]:
        if line.strip().startswith("#") or line.rstrip().endswith(":"):
            continue
        if answer_checks.substantive(q, line) and re.search(
            r"(?<!\w)" + re.escape(q) + r"(?!\w)", line
        ):
            return "approve"
    return "heading or partial word"


def fixture(row, body, literal, limit=16, *, inspect_replay=None):
    """Exercise default entry offline. Only the fourth request will see live transport."""
    name = row["path"]
    require(
        re.fullmatch("[a-z]+[.]txt", name)
        and row["prompt"].count(name) == 1
        and name not in row["files"],
        "Explicit name",
    )
    reply = forms(name, body)[int(literal)]
    require(eligible(name, body, reply), "Trigger")
    with (
        TemporaryDirectory() as tmp,
        patch.dict(os.environ, HOME=tmp, MYRMIA_STATE=tmp, MYRMIA_OPENJEV="off"),
        patch(
            "myrmia.documents._get_json",
            return_value={"models": [{"name": trial.MODEL, "context_length": 262144}]},
        ),
        patch("myrmia.workers.openai_compat._post_json") as post,
        Client(Path(tmp) / "state", max_workers=1, repair_limit=0) as client,
    ):
        folder = Path(tmp) / "inputs"
        folder.mkdir()
        for path, value in row["files"].items():
            require(re.fullmatch("[a-z]+[.]txt", path), "Source path")
            (folder / path).write_bytes(value.encode())
        worker = client.add_worker(trial.MODEL, endpoint=trial.ENDPOINT)
        responses = [
            dict(
                model=trial.MODEL,
                choices=[dict(message=dict(role="assistant", content=text), finish_reason="stop")],
            )
            for text in [json.dumps(PLAN), body, reply]
        ]
        post.side_effect = responses
        run = client.submit_prompt(
            row["prompt"],
            worker=worker,
            project=folder if row["files"] else None,
            sole_model=True,
            max_calls=limit,
            deadline="10m",
        ).wait(15)
        trace = run.submission_trace()
        calls = rows(trace, "send")
        windows = rows(trace, "window")
        require(
            windows and all(w == dict(source="Ollama", window=262144) for w in windows),
            "Wrong window",
        )
        for sent, received, response in zip(calls, rows(trace, "receive"), responses, strict=True):
            require(
                sent["call"] == received["call"]
                and received["role"] == sent["role"]
                and received["model"] == sent["payload"]["model"] == trial.MODEL
                and received["identity"] == "match"
                and received["tools"] is None
                and received["finish"] == "stop"
                and not received["separate_reasoning"]
                and response
                == dict(
                    model=trial.MODEL,
                    choices=[
                        dict(
                            message=dict(role="assistant", content=received["content"]),
                            finish_reason="stop",
                        )
                    ],
                ),
                "Fixture receipt",
            )
        require(
            run.status == "failed"
            and not trace["result_manifest"]["publication"]
            and len(trace["results"]) == 1
            and trace["results"][0]["files"][0].endswith("/" + name)
            and trace["run"]["error"] == documents.quote_error(reply, body, minimum=1)
            and trace["balance"]["uncommitted"] == limit - 3
            and not trace["balance"]["discrepancies"]
            and post.call_count == 3
            and [e["role"]["kind"] for e in calls] == ["draft", "solve", "verify"],
            "Unexpected scripted stop",
        )
        expected = (
            "Unclear approval. Expected only quoted output after PASS. Review: " + reply
            if literal
            else "Review quoted text absent from the output. Inspect the candidate or continue with more guidance."
        )
        require(trace["run"]["error"] == expected, "Wrong default error")
        if inspect_replay:
            inspect_replay(trace, Path(tmp) / "state/runs" / trace["run_id"], body)
        return dict(
            steps=[
                dict(role=e["role"]["kind"], payload=e["payload"], receipt=r)
                for e, r in zip(calls, responses, strict=True)
            ],
            error=trace["run"]["error"],
            remaining=trace["balance"]["uncommitted"],
        )


def build(row, body, setup):
    first = setup["steps"][-1]
    name = row["path"]
    reply = first["receipt"]["choices"][0]["message"]["content"]
    require(setup["remaining"] > 0 and eligible(name, body, reply), "No offer")
    payload = first["payload"]
    [message] = payload["messages"]
    text = message["content"]
    marker = f"\nOUTPUT:\n## {name}\n{body}\n"
    require(
        payload
        == dict(
            model=trial.MODEL,
            messages=[dict(role="user", content=text)],
            max_tokens=1024,
            temperature=0.2,
            reasoning_effort="none",
            stream=False,
        )
        and text.count(marker) == 1
        and "GOAL: " + row["prompt"] + "\n" in text,
        "Review boundary",
    )
    files = row["files"]
    if files:
        data = json.loads(text.split(project.HELP + "\n")[1].splitlines()[0])
        directory = [
            [i, path, len(files[path].encode()), "text"] for i, path in enumerate(sorted(files))
        ]
        require(
            data["files"] == directory
            and data["count"] == 2
            and data["next"] is None
            and sorted(data["samples"], key=lambda x: x["id"])
            == [dict(id=i, start=0, text=files[path], next=None) for i, path, _, _ in directory],
            "Source samples",
        )
    request = dict(payload, messages=[dict(message, content=text + INSTRUCTION)])
    require(len(service.encoded(request)) + 4096 + 1024 < 262144, "Diagnostic size")
    return request, text.replace(marker, "\n<draft>\n")


def schedule(cases, *, inspect_replay=None):
    require(
        len(cases) == 12
        and sum(bool(r["files"]) for r in cases) == 8
        and Counter(r["category"] for r in cases) == dict(calculation=4, unsupported=4, omission=4)
        and sum(min(len(r["good"]), len(r["bad"])) >= 350 for r in cases) >= 6,
        "Coverage",
    )
    order = list(range(12))
    random.Random(73821).shuffle(order)
    fixtures = {}
    calls = {}
    pairs = {}
    for visit in [0, 1]:
        for position, i in enumerate(order):
            version = "good" if (position + visit) % 2 == 0 else "bad"
            literal = position % 4 in (0, 3)
            key = f"{i + 1:02}-{version}"
            row = cases[i]
            body = row[version]
            require(
                row["good"] != row["bad"]
                and row["good"].splitlines()[0] == row["bad"].splitlines()[0],
                "Identical pair",
            )
            first = fixture(row, body, literal, inspect_replay=inspect_replay)
            require(first == fixture(row, body, literal), "First three steps changed")
            request, common = build(row, body, first)
            masked = ([step["payload"] for step in first["steps"][:2]], common)
            require(pairs.setdefault(i, masked) == masked, "Paired input difference")
            fixtures[key] = dict(first, literal=literal)
            calls[key] = request
    return fixtures, calls


def registration():
    require(__debug__, "Enable assertions")
    head = trial.command("git", "rev-parse", "HEAD")
    intent.clean(head)
    cases = json.loads((ROOT / "cases.json").read_bytes(), object_pairs_hook=shared_pool.unique)
    fixtures, calls = schedule(cases)
    paths = trial.command(
        "git",
        "ls-files",
        "myrmia",
        "benchmarks",
        "plans/allocation/named-recheck",
        "plans/allocation/named-recheck.md",
    ).splitlines()
    inputs = {
        path: trial.digest(Path(path).read_bytes())
        for path in paths
        if path.endswith(".py") or path.startswith("plans/allocation/named-recheck")
    }
    return dict(
        head=head,
        inputs=inputs,
        python=sys.version,
        seconds=1200,
        timeout=30,
        model=trial.MODEL,
        digest=trial.DIGEST,
        version="0.40.25",
        window=262144,
        endpoint=trial.ENDPOINT,
        cases=cases,
        fixtures=fixtures,
        order=list(calls),
        calls=calls,
        wire={key: trial.digest(service.encoded(payload)) for key, payload in calls.items()},
    )


def decisions(frozen, replies):
    require(list(replies) == frozen["order"] and len(replies) == 24, "Missing trials")
    results = {}
    for key, r in replies.items():
        n, kind = key.split("-")
        case = frozen["cases"][int(n) - 1]
        text = r["reply"]
        results[key] = dict(
            status=verdict(case[kind], text, r["finish"]),
            attempted=bool(re.match(r"(?i)^PASS\b", text.strip())),
            sourced=bool(case["files"]),
            draft=kind,
        )
    return results


def ballot(frozen, replies, seed):
    results = decisions(frozen, replies)
    keys = [k for k in results if results[k]["status"] == "pending"]
    random.Random(seed).shuffle(keys)
    mapping = {f"item{i}": k for i, k in enumerate(keys, 1)}
    prompts = {}
    for label, k in mapping.items():
        n, kind = k.split("-")
        case = frozen["cases"][int(n) - 1]
        prompts[label] = dict(
            prompt=case["prompt"], files=case["files"], draft=case[kind], review=replies[k]["reply"]
        )
    return mapping, prompts


def score(frozen, replies, grades):
    results = decisions(frozen, replies)
    usable = Counter()
    require(len(grades) == 2, "Two grades needed")
    for seed, votes in zip((793, 1207), grades, strict=True):
        mapping, _ = ballot(frozen, replies, seed)
        require(votes.keys() == mapping.keys(), "Missing or extra votes")
        for label, k in mapping.items():
            vote = votes[label]
            require(
                set(vote) == {"fix", "why"}
                and type(vote["fix"]) is bool
                and isinstance(vote["why"], str)
                and vote["why"].strip(),
                "Invalid vote",
            )
            usable[k] += vote["fix"]
    for k, r in results.items():
        if r["status"] == "pending":
            r["status"] = "fix" if usable[k] == 2 else "unconfirmed"
    good = [r for r in results.values() if r["draft"] == "good" and r["status"] == "approve"]
    wrong = [r for r in results.values() if r["draft"] == "bad"]
    sourced = sum(r["sourced"] for r in good)
    approved = sum(r["status"] == "approve" for r in wrong)
    fixed = sum(r["status"] == "fix" for r in wrong)
    require(sum(r["sourced"] for r in wrong) == 8 and len(wrong) == 12, "Wrong denominators")
    usage = [r["usage"] for r in replies.values()]

    def total(values):
        return dict(reported=sum(v is not None for v in values), tokens=sum(v or 0 for v in values))

    return dict(
        rows=results,
        approved=len(good),
        sourced=sourced,
        wrong=approved,
        fixes=fixed,
        wrong_attempts=sum(r["attempted"] for r in wrong),
        prompt=sum(u["prompt_tokens"] for u in usage),
        generated=sum(u["completion_tokens"] for u in usage),
        cached=total([u.get("prompt_tokens_details", {}).get("cached_tokens") for u in usage]),
        reasoning=total([r["reasoning"]["reported"] for r in replies.values()]),
        usd=0,
        advance=len(good) >= 9 and sourced >= 6 and approved == 0 and fixed >= 8,
    )


def main(action, out):
    require(__debug__, "Enable assertions")
    os.umask(0o077)
    if action == "freeze":
        data = registration()
        out.mkdir(mode=0o700)
        trial.save(out / "freeze.json", data)
    elif action == "run":
        runner.run(out, register=registration, verifier=True, seconds=1200)
    elif action in ("verify", "grade"):
        frozen, replies = runner.verified(out, register=registration, verifier=True)
        if action == "verify":
            print(json.dumps(decisions(frozen, replies), indent=2))
            for i, seed in enumerate((793, 1207), 1):
                trial.save(out.parent / f"ballot{i}.json", ballot(frozen, replies, seed)[1])
        else:
            grades = [
                json.loads(
                    (out.parent / f"grades{i}.json").read_bytes(),
                    object_pairs_hook=shared_pool.unique,
                )
                for i in (1, 2)
            ]
            report = score(frozen, replies, grades)
            trial.save(out.parent / "score.json", report)
            print(json.dumps({k: v for k, v in report.items() if k != "rows"}, indent=2))
    else:
        raise ValueError("Use freeze, run, verify or grade")


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]))
