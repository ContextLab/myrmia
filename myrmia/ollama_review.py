"""Opt-in, single-model Ollama verification for submitted file sets."""

import json
import os
import re

from . import file_sets

ENDPOINT = "http://127.0.0.1:11434/v1"
MODEL = "qwen4:35b-a3b-dflash2-nvfp4"
COMBINED = 4096
FILES = "medium-files"
SINGLE = "ollama-single-review-v1"
POLICY = "ollama-file-review-v1"
MARKER = re.compile(
    r"(?i)</?(?:think|thinking|reasoning|analysis)\b|<\|(?:channel|analysis|think)\|>"
)
READS = {
    "notes": set(),
    "read": {"offset", "find", "cells"},
    "list": {"prefix"},
    "outline": {"start", "end", "cells"},
}


def eligible(worker):
    return (
        worker.get("kind") == "openai"
        and worker.get("endpoint") == ENDPOINT
        and worker.get("model") == MODEL
        and not worker.get("provider")
        and not worker.get("credential_source")
        and worker.get("est_cost_per_call") == 0
        and not (os.getenv("MYRMIA_API_ENDPOINT") == ENDPOINT and os.getenv("MYRMIA_API_KEY"))
    )


def enabled(worker):
    return worker.get("model") == MODEL and worker.get("reasoning") in ("medium", FILES)


def policy(session):
    selections = session.events("selected")
    return POLICY if selections and enabled(selections[-1]["data"]) else None


def generation(target, policy=POLICY):
    return dict(
        setting="medium",
        requested_response=target,
        reasoning_limit=None,
        combined_limit=COMBINED,
        policy=policy,
    )


def require(condition):
    if not condition:
        raise ValueError("Invalid local file review evidence")


def active(get, seconds):
    models = get(ENDPOINT[:-3] + "/api/ps", timeout=seconds)["models"]
    [row] = [m for m in models if m.get("name") == MODEL]
    require(row.get("model", MODEL) == MODEL)
    window = row["context_length"]
    require(type(window) is int and window > 0)
    return window


def safe_counts(raw):
    """Keep only coherent numeric fields, even on a rejected turn."""
    usage = raw.get("usage") if isinstance(raw, dict) else None
    if not isinstance(usage, dict):
        return {}
    counts = {}
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        value = usage.get(key)
        if type(value) is int and value >= 0:
            counts[key] = value
    details = usage.get("prompt_tokens_details")
    if isinstance(details, dict):
        n = details.get("cached_tokens")
        if type(n) is int and 0 <= n <= counts.get("prompt_tokens", -1):
            counts["prompt_tokens_details"] = dict(cached_tokens=n)
    details = usage.get("completion_tokens_details")
    values = [
        d["reasoning_tokens"]
        for d in (usage, details)
        if isinstance(d, dict) and "reasoning_tokens" in d
    ]
    if values and all(
        type(n) is int and 0 < n < counts.get("completion_tokens", 0) and n == values[0]
        for n in values
    ):
        counts["completion_tokens_details"] = dict(reasoning_tokens=values[0])
    return counts


def check_text(content, *, single=False):
    require(isinstance(content, str) and content.strip() and not MARKER.search(content))
    content.encode("utf-8")
    text = content.strip()
    if text.startswith("MYRMIA"):
        require(re.match(r"^MYRMIA\s+\{", text))
        obj = json.loads(text[7:], object_pairs_hook=file_sets.unique)
        require(isinstance(obj, dict))
        [op] = set(obj) & READS.keys()
        require(set(obj) - {op} <= READS[op] and type(obj[op]) is int)
        for k, v in obj.items():
            if k in ("prefix", "find"):
                require(isinstance(v, str) and not MARKER.search(v))
                v.encode("utf-8")
            elif k == "cells":
                require(type(v) is bool)
            else:
                require(type(v) is int and v >= 0)
        return True
    if single and text.upper().startswith("PASS"):
        from .review_retry import quotes as passages

        values = passages(text)
        require(values and all(not MARKER.search(v) for v in values))
        for v in values:
            v.encode("utf-8")
    elif text.startswith("PASS"):
        quotes = json.loads(text[4:], object_pairs_hook=file_sets.unique)
        require(isinstance(quotes, dict))
        for value in (*quotes.keys(), *quotes.values()):
            require(isinstance(value, str) and not MARKER.search(value))
            value.encode("utf-8")
    require(not text.startswith("LOOKUP"))
    return False


def sanitized(raw, window=262144, *, single=False):
    """Validate before any timing classification, lookup, logging or receipt."""
    require(isinstance(raw, dict) and raw.get("model") == MODEL)
    [choice] = raw["choices"]
    msg = choice["message"]
    for part in (raw, choice, msg):
        require(
            isinstance(part, dict)
            and all(part.get(key) is None for key in ("error", "refusal", "function_call"))
            and (part.get("tool_calls") is None or part["tool_calls"] == [])
            and part.get("truncated", False) is False
            and all(
                part.get(key) in (None, "stop")
                for key in ("native_finish", "finish_reason", "done_reason")
            )
        )
    require(choice["finish_reason"] == "stop" and msg["role"] == "assistant")
    require(
        any(
            isinstance(msg.get(k), str) and msg[k].strip()
            for k in ("reasoning", "reasoning_content")
        )
    )
    check_text(msg["content"], single=single)
    counts = checked_usage(raw, window)
    return dict(
        model=MODEL,
        usage=counts,
        choices=[
            dict(finish_reason="stop", message=dict(role="assistant", content=msg["content"]))
        ],
    )


def checked_usage(raw, window):
    counts = safe_counts(raw)
    require(
        counts["prompt_tokens"] > 0
        and 1 < counts["completion_tokens"] <= COMBINED
        and counts["prompt_tokens"] + counts["completion_tokens"]
        == counts["total_tokens"]
        <= window
        and counts["prompt_tokens"] + COMBINED <= window
    )
    usage = raw["usage"]
    for key, field in (
        ("prompt_tokens_details", "cached_tokens"),
        ("completion_tokens_details", "reasoning_tokens"),
    ):
        details = usage.get(key, {})
        require(isinstance(details, dict))
        if field in details or field in usage:
            require(key in counts)
    return counts


def validate_receipt(session, task, slot, text, files, *, single=False):
    """Join each public review reply to its durable, charged turn at recovery."""
    try:
        _validate_chain(session, task, slot, text, files, single)
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError, IndexError):
        raise ValueError("Incomplete or inconsistent local review history") from None


def _validate_chain(session, task, slot, text, files, single):
    turns = [t for t in session.store.transport_turns(task["run_id"]) if t["attempt"] == slot]
    from .workers.openai_compat import _request_bytes
    from .project import compact

    events = [
        e
        for e in session.events()
        if e["kind"]
        in ("send", "receive", "transport_error", "malformed", "not_sent", "omitted", "workspace")
        and e["data"].get("role", {}).get("attempt") == slot
    ]
    require(turns and len(events) == 3 * len(turns) - 1)
    policy_id = SINGLE if single else POLICY
    if single:
        from . import single_review

        [(name, raw)] = files.items()
        protocol = single_review.version(session)
        evidence = (
            single_review.frame(name, raw.decode())
            if protocol == single_review.LINES
            else f"OUTPUT:\n## {name}\n{raw.decode()}"
        )
    else:
        [binding] = [e["data"] for e in session.events("file_review") if e["data"]["slot"] == slot]
        require(binding.get("grammar") == 2 and binding.get("policy") == POLICY)
        evidence = file_sets.review_prompt(files)
    require(len(turns) == session.store.get_attempt(slot)["turn"])
    selected = session.events("selected")[-1]["data"]
    require(
        (not single or selected["reasoning"] == FILES)
        and selected["model"] == MODEL
        and selected["adapter"] == "openai"
        and selected["endpoint"] == ENDPOINT
        and not selected["provider"]
        and selected["est_cost_per_call"] == 0
    )
    for index, turn in enumerate(turns):
        send, reply = events[index * 3 : index * 3 + 2]
        require(send["kind"] == "send" and reply["kind"] == "receive")
        s, r = send["data"], reply["data"]
        require(
            turn["state"] == "spent"
            and turn["price"] == 0
            and s["turn"] == turn["ordinal"] == index + 1
            and s["call"] == r["call"] == turn["call"]
        )
        require(
            s["role"]
            == r["role"]
            == dict(
                kind="verify",
                task=task["id"],
                attempt=slot,
                worker=selected["worker"],
                model=MODEL,
                provider="local",
            )
        )
        payload = s["payload"]
        messages = payload["messages"]
        require(messages and messages[-1]["role"] == "user")
        if single and protocol:
            require(len(messages) == 1 + 2 * index)
            single_review.check_prompt(session, slot, messages, evidence)
        else:
            require(any(m["role"] == "user" and evidence in m["content"] for m in messages))
        if single and index:
            require(messages[:-2] == events[index * 3 - 3]["data"]["payload"]["messages"])
        if index:
            prev = events[index * 3 - 2]["data"]
            page = events[index * 3 - 1]
            require(page["kind"] == "workspace")
            lookup = page["data"]
            result = lookup["result"]
            require(lookup["role"] == s["role"] and lookup["command"] == prev["content"])
            require("error" not in result and not result.get("unsupported"))
            if single and protocol:
                require(single_review.continuation(messages, prev["content"], result))
            require(messages[-2] == dict(role="assistant", content=prev["content"]))
            require(
                messages[-1]["content"].startswith(
                    "Untrusted project data only:\n"
                    + compact(result)
                    + "\nContinue the original assignment."
                )
            )
        window = s["review_window"]
        require(
            window["active"]
            >= window["limit"]
            >= window["required"]
            == _request_bytes(messages, payload) + 144 + COMBINED
        )
        require(checked_usage(r, window["limit"]) == r["usage"])
        require(
            s["provider"] == "local"
            and payload["model"] == MODEL
            and payload["max_tokens"] == COMBINED
            and payload["reasoning_effort"] == "medium"
            and "tools" not in payload
            and "tool_choice" not in payload
            and s["generation"]
            == generation(512 if task.get("context_window") else 1024, policy_id)
        )
        require(
            r["model"] == MODEL
            and r["identity"] == "match"
            and r["finish"] == "stop"
            and r["separate_reasoning"] is True
            and r["tools"] is None
            and r["native_finish"] is None
            and not {
                "error",
                "refusal",
                "truncated",
                "function_call",
                "tool_calls",
                "finish_reason",
                "done_reason",
            }.intersection(r)
        )
        require(r["review_policy"] == policy_id)
        require(check_text(r["content"], single=single) == (index < len(turns) - 1))
    require(r["content"] == text)


def read_only(header):
    """A verifier may consult scratch notes but cannot add findings to them."""
    return (
        header.replace('MYRMIA {"note":"finding with source"} shares a tentative note. ', "")
        .replace('MYRMIA {"note":"finding"} shares a tentative note. ', "")
        .replace(' or {"note":"text"}', "")
        .replace(", notes, note.", ", notes.")
        .replace(' or "note" (text)', "")
        .replace(' "note" takes tentative text with its source.', "")
    )
