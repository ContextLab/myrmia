"""Observational local prompt and generation estimates. Never sets a deadline."""

import hashlib
import json
import math
from bisect import bisect_right
from statistics import median
from urllib.parse import urlsplit

from . import allocation, resources


def measure(data, elapsed):
    """Validate the local server's fresh-input and generated token clocks."""
    try:
        timing, usage = data["timings"], data["usage"]
        cached = usage["prompt_tokens_details"]["cached_tokens"]
        total, generated = usage["prompt_tokens"], usage["completion_tokens"]
        fresh, predicted = timing["prompt_n"], timing["predicted_n"]
        if not all(
            type(n) is int and 0 <= n < 2**31 for n in (total, cached, generated, fresh, predicted)
        ):
            return None
        for source, field, expected in (
            (timing, "cache_n", cached),
            (usage, "total_tokens", total + generated),
        ):
            if field in source and (type(source[field]) is not int or source[field] != expected):
                return None
        if not fresh or not generated or fresh + cached != total or predicted != generated:
            return None
        values = timing["prompt_ms"], timing["predicted_ms"]
        if not all(type(n) in (float, int) and math.isfinite(n) and n >= 0.001 for n in values):
            return None
        prompt, output = (n / 1000 for n in values)
        residual = elapsed - prompt - output
        if residual < -0.001:
            return None
    except (KeyError, TypeError, OverflowError):
        return None
    return dict(
        prompt_s=prompt,
        generation_s=output,
        prompt_tokens=fresh,
        generated_tokens=generated,
        cached_tokens=cached,
        overhead_s=max(0.0, residual),
    )


def _length_scenarios(counts, limit, allowance, slow):
    """Invert the same service curve used for warnings, including at equality."""
    # Binary search avoids rounding a whole token down at an exact cutoff.
    fit = max(0, bisect_right(range(limit + 1), allowance, key=slow) - 1)
    cap = slow(limit)
    result = dict(
        base_exceeds=slow(0) > allowance,
        fit_tokens=fit,
        past_over=sum(n > fit for n in counts),
        cap_s=cap,
        cap_exceeds=cap > allowance,
    )
    if len(counts) >= 4:
        # With only four through eight observations this is still the maximum.
        rank = math.ceil(0.8 * (len(counts) + 1))
        tokens = min(limit, sorted(counts)[rank - 1])
        tail = slow(tokens)
        result.update(tail_tokens=tokens, tail_s=tail, tail_exceeds=tail > allowance)
    return result


def forecast(samples, size, limit, allowance):
    """Point estimate and a slow scenario from earlier comparable, uncached answers."""
    if len(samples) < 3:
        return None
    costs = [p / b for b, p, _, _, _ in samples]
    speeds = [n / g for _, _, n, g, _ in samples]
    counts = [n for _, _, n, _, _ in samples]
    extra = [t for *_, t in samples]
    prompt = size * median(costs)
    tokens = min(limit, median(counts))
    generation = tokens / median(speeds)
    overhead = median(extra)
    high_prompt, low_speed, high_extra = size * max(costs), min(speeds), max(extra)

    def slow(n):
        return (high_prompt + n / low_speed + high_extra) * resources.SERVICE_MARGIN

    return dict(
        prompt_s=prompt,
        generated_tokens=tokens,
        generation_s=generation,
        overhead_s=overhead,
        total_s=prompt + generation + overhead,
        conservative_s=slow(min(limit, max(counts))),
        length=_length_scenarios(counts, limit, allowance, slow),
        ranges={
            name: [min(seq), max(seq)]
            for name, seq in (
                ("bytes", [s[0] for s in samples]),
                ("seconds_per_byte", costs),
                ("tokens_per_second", speeds),
                ("generated_tokens", counts),
                ("overhead_s", extra),
            )
        },
    )


def input_forecast(samples, size, allowance, first):
    """Break-even input rate and a prompt-only scenario, even for truncated text."""
    result = dict(
        first_send=first,
        count=len(samples),
        minimum_bytes_per_s=size / allowance if allowance > 0 else None,
        supported=len(samples) >= 3,
    )
    if result["supported"]:
        rates = [prompt / n for n, prompt in samples]
        sizes = [n for n, _ in samples]
        slow = size * max(rates) * resources.SERVICE_MARGIN
        result.update(
            median_s=size * median(rates),
            slow_s=slow,
            slow_exceeds=slow > allowance,
            bytes_range=[min(sizes), max(sizes)],
            seconds_per_byte_range=[min(rates), max(rates)],
        )
    return result


def _input_turn(data, turn):
    """Accept measured text input even when generation stopped at its cap."""
    from .workers.openai_compat import inline_thinking

    choice = data["choices"][0]
    message = choice["message"]
    content = message.get("content")
    if message.get("role", "assistant") != "assistant" or any(
        message.get(key) is not None and not isinstance(message[key], str)
        for key in ("reasoning_content", "reasoning")
    ):
        return False
    if message.get("tool_calls") or message.get("function_call"):
        return False
    if content is not None and not isinstance(content, str):
        return False
    text = (content or "").strip()
    if inline_thinking(text):
        return False
    if turn == "answer":
        # The adapter already distinguishes valid prefixed drafts from commands.
        return bool(text) and choice.get("finish_reason") == "stop"
    if text and text.split(maxsplit=1)[0] in ("MYRMIA", "LOOKUP"):
        return False
    reasoning = message.get("reasoning_content") or message.get("reasoning")
    return (
        turn == "incomplete"
        and choice.get("finish_reason") == "length"
        and bool(text or (isinstance(reasoning, str) and reasoning.strip()))
    )


class Observer:
    """Per request. Each continuation takes a fresh snapshot before its send."""

    def __init__(self, session, worker, request):
        self.session = session
        self.worker = worker
        self.request = request
        self.key = None

    def start(self, send):
        from .workers.openai_compat import _request_bytes

        self.key = None
        payload = send["payload"]
        if "messages" not in payload:
            return
        self.size = _request_bytes(payload["messages"], payload)
        self.limit = payload["max_tokens"]
        store = self.session.store
        generation = send.get("generation", {})
        self.operation = self.request.meta.get(
            "booked_service", self.request.meta["submission_role"]
        )
        identity = [
            1,
            allocation.identity(self.worker, store.service_slots, self.session),
            self.worker["id"],
            self.request.meta.get("project_window"),
            self.operation,
            self.request.meta["submission_role"],
            self.size.bit_length(),
            self.limit,
            generation.get("response_target"),
            generation.get("reasoning_limit"),
        ]
        self.key = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
        with store._lock:
            # Serialized by admission, before this send is inserted. First
            # in this submission does not imply a freshly loaded server.
            first = (
                store._conn.execute(
                    "SELECT 1 FROM submission_events WHERE submission=? AND kind='send' LIMIT 1",
                    (self.session.id,),
                ).fetchone()
                is None
            )
            self.input_key = f"input-v1:{int(first)}:{self.key}"
            inputs = store._conn.execute(
                "SELECT bytes,prompt FROM phase_samples WHERE profile=? ORDER BY id DESC LIMIT 96",
                (self.input_key,),
            ).fetchall()
            rows = store._conn.execute(
                "SELECT bytes,prompt,tokens,generation,overhead,timeout FROM phase_samples WHERE profile=? ORDER BY id DESC LIMIT 96",
                (self.key,),
            ).fetchall()
        samples = [tuple(row)[:5] for row in rows if row[5] is None]
        bounds = [row[5] for row in rows if row[5] is not None]
        info = dict(
            profile=self.key,
            service_class=self.operation,
            input_bytes=self.size,
            combined_limit=self.limit,
            count=len(samples),
            timeout_count=len(bounds),
            timeout_lower_s=max(bounds, default=None),
            basis="uncached local answers",
            enforced=False,
            input_processing=input_forecast(inputs, self.size, send["timeout_s"], first),
        )
        if estimate := forecast(samples, self.size, self.limit, send["timeout_s"]):
            info.update(estimate)
            room = send["timeout_s"] - estimate["prompt_s"] - estimate["overhead_s"]
            info.update(
                generation_room_s=max(0.0, room),
                shortfall_s=max(0.0, estimate["generation_s"] - room),
            )
        send["phase_forecast"] = info

    def save(self, sample=None, *, timeout=None, input_only=False):
        if not self.key:
            return
        store = self.session.store
        values = (
            (
                sample["prompt_s"],
                sample["generated_tokens"],
                sample["generation_s"],
                sample["overhead_s"],
            )
            if sample
            else (None,) * 4
        )
        key = self.input_key if input_only else self.key
        if input_only:
            values = (sample["prompt_s"], None, None, None)
        with store.atomic():
            store._conn.execute(
                "INSERT INTO phase_samples(profile,bytes,prompt,tokens,generation,overhead,timeout) VALUES(?,?,?,?,?,?,?)",
                (key, self.size, *values, timeout),
            )
            store._conn.execute(
                "DELETE FROM phase_samples WHERE profile=? AND id <= (SELECT id FROM phase_samples WHERE profile=? ORDER BY id DESC LIMIT 1 OFFSET 96)",
                (key, key),
            )

    def finish(self, data, elapsed, turn):
        if not self.key or data.get("model") != self.worker["model"]:
            return {}
        sample = measure(data, elapsed)
        if not sample or sample["generated_tokens"] > self.limit:
            return {}
        current = (
            self.operation not in ("tool", "write", "ack")
            and not sample["cached_tokens"]
            and self.request.meta.get("current_inputs", lambda: True)()
        )
        eligible = current and turn == "answer"
        input_eligible = current and _input_turn(data, turn)
        if eligible or input_eligible:
            with self.session.store.atomic():
                if eligible:
                    self.save(sample)
                if input_eligible:
                    self.save(sample, input_only=True)
        return dict(phases=dict(sample, eligible=eligible, input_eligible=input_eligible))


def local(session, worker, request):
    if (
        worker["kind"] == "openai"
        and not worker["provider"]
        and urlsplit(resources.endpoint(worker)).hostname in ("localhost", "127.0.0.1", "::1")
    ):
        return Observer(session, worker, request)
