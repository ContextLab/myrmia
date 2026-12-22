"""A conservative generation boundary for local QASPER development controls."""

import re
import time

WINDOW = 4096
OUTPUT = 512
MARGIN = 128


def require(ok, message):
    if not ok:
        raise ValueError(message)


def usage(response, model, count):
    require(response.get("model") == model, "Model changed")
    [choice] = response["choices"]
    message = choice["message"]
    require(
        choice["finish_reason"] == "stop"
        and message["role"] == "assistant"
        and isinstance(message["content"], str)
        and message["content"].strip()
        and not any(message.get(k) for k in ("tool_calls", "refusal", "function_call"))
        and not any(x.get("truncated") for x in (response, choice, message)),
        "Incomplete assistant response",
    )
    u = response["usage"]
    prompt, generated, total = u["prompt_tokens"], u["completion_tokens"], u["total_tokens"]
    require(all(type(n) is int and n > 0 for n in (prompt, generated, total)), "Invalid usage")
    require(prompt in (count, count + 1), "Template mismatch")
    require(generated <= OUTPUT and prompt + generated == total, "Usage mismatch")
    details = u.get("prompt_tokens_details", {})
    require(isinstance(details, dict), "Bad cache details")
    if "cached_tokens" in details:
        cached = details["cached_tokens"]
        require(type(cached) is int and 0 <= cached <= prompt, "Cache mismatch")
    return prompt, generated


class Guard:
    """A serial, single-use budget. Record the wire request before dispatch."""

    def __init__(self, model, deadline, record, *, calls=2):
        require(type(calls) is int and 1 <= calls <= 16, "Invalid call limit")
        self.model = model
        self.deadline = deadline
        self.record = record
        self.calls = calls
        self.remaining = WINDOW * calls
        self.admitted = set()
        self.receipts = []
        self.stopped = False

    def send(self, key, original, rpc):
        require(not self.stopped, "Transport stopped")
        self.stopped = True
        require(len(self.admitted) < self.calls and key not in self.admitted, "Invalid admission")
        require(time.monotonic() < self.deadline, "Expired")
        wire = dict(original)
        require(
            set(wire) == {"model", "messages", "max_tokens", "temperature", "stream"}
            and wire["model"] == self.model
            and wire["stream"] is False
            and isinstance(wire["messages"], list)
            and wire["messages"]
            and all(
                isinstance(m, dict)
                and set(m) == {"role", "content"}
                and m["role"] in ("system", "user", "assistant")
                and isinstance(m["content"], str)
                and m["content"].strip()
                for m in wire["messages"]
            )
            and type(wire["max_tokens"]) is int
            and wire["max_tokens"] >= OUTPUT
            and type(wire["temperature"]) in (float, int)
            and wire["temperature"] in (0, 0.2),
            "Unsupported request",
        )
        wire.update(max_tokens=OUTPUT, temperature=0)
        props = rpc("/props")
        require(
            props["model_alias"] == self.model
            and props["default_generation_settings"]["n_ctx"] == WINDOW
            and type(props["default_generation_settings"]["n_ctx"]) is int
            and type(props["total_slots"]) is int
            and props["total_slots"] == 1,
            "Unexpected service",
        )
        rendered = rpc("/apply-template", dict(messages=wire["messages"]))["prompt"]
        require(isinstance(rendered, str) and rendered.strip(), "Missing prompt")
        tokens = rpc("/tokenize", dict(content=rendered, add_special=False, parse_special=True))[
            "tokens"
        ]
        require(
            isinstance(tokens, list) and tokens and all(type(t) is int and t >= 0 for t in tokens),
            "Bad tokens",
        )
        count = len(tokens)
        reserved = count + 1 + OUTPUT + MARGIN
        require(reserved <= min(self.remaining, WINDOW), "Insufficient context or budget")
        self.remaining -= reserved
        self.admitted.add(key)
        self.record(
            key,
            "request",
            dict(original=original, wire=wire, rendered=rendered, tokens=tokens, reserved=reserved),
        )
        require(time.monotonic() < self.deadline, "Expired before send")
        response = rpc("/v1/chat/completions", wire)
        self.record(key, "response", response)
        receipt = usage(response, self.model, count)
        require(time.monotonic() < self.deadline, "Expired during send")
        self.receipts.append(receipt)
        self.stopped = False
        return response


def reconcile(log, receipts):
    """Use inference tasks and timing records, not the final slot position."""
    rows = re.findall(r"slot\s+(\w+): id\s+\d+ \| task (\d+) \| (.*)", log)
    starts = [task for name, task, _ in rows if name.startswith("launch_slot")]
    ends = [(task, msg) for name, task, msg in rows if name == "release"]
    require(len(starts) == len(set(starts)) == len(receipts), "Unmatched model dispatch")
    require(starts == [task for task, _ in ends], "Unmatched release")
    for (task, msg), (prompt, generated) in zip(ends, receipts):
        require(re.search(r"truncated = 0\b", msg), "Unverified truncation")
        timings = [
            (m[1].strip(), int(m[2]))
            for name, slot_task, line in rows
            if slot_task == task
            and name.startswith("print_timing")
            and (m := re.search(r"^\s*((?:prompt )?eval time)\s*=.*?/\s*(\d+) tokens?", line))
        ]
        require(
            timings == [("prompt eval time", prompt), ("eval time", generated)],
            "Server count mismatch",
        )
