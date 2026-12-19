"""Observational local prompt and generation estimates. Never sets a deadline."""

import hashlib
import json
import math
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


def forecast(samples, size, limit):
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
    high = size * max(costs) + min(limit, max(counts)) / min(speeds) + max(extra)
    return dict(
        prompt_s=prompt,
        generated_tokens=tokens,
        generation_s=generation,
        overhead_s=overhead,
        total_s=prompt + generation + overhead,
        conservative_s=high * resources.SERVICE_MARGIN,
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
        )
        if estimate := forecast(samples, self.size, self.limit):
            info.update(estimate)
            room = send["timeout_s"] - estimate["prompt_s"] - estimate["overhead_s"]
            info.update(
                generation_room_s=max(0.0, room),
                shortfall_s=max(0.0, estimate["generation_s"] - room),
            )
        send["phase_forecast"] = info

    def save(self, sample=None, *, timeout=None):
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
        with store.atomic():
            store._conn.execute(
                "INSERT INTO phase_samples(profile,bytes,prompt,tokens,generation,overhead,timeout) VALUES(?,?,?,?,?,?,?)",
                (self.key, self.size, *values, timeout),
            )
            store._conn.execute(
                "DELETE FROM phase_samples WHERE profile=? AND id <= (SELECT id FROM phase_samples WHERE profile=? ORDER BY id DESC LIMIT 1 OFFSET 96)",
                (self.key, self.key),
            )

    def finish(self, data, elapsed, turn):
        if not self.key or data.get("model") != self.worker["model"]:
            return {}
        sample = measure(data, elapsed)
        if not sample or sample["generated_tokens"] > self.limit:
            return {}
        eligible = (
            turn == "answer"
            and self.operation not in ("tool", "write", "ack")
            and not sample["cached_tokens"]
            and self.request.meta.get("current_inputs", lambda: True)()
        )
        if eligible:
            self.save(sample)
        return dict(phases=dict(sample, eligible=eligible))


def local(session, worker, request):
    if (
        worker["kind"] == "openai"
        and not worker["provider"]
        and urlsplit(resources.endpoint(worker)).hostname in ("localhost", "127.0.0.1", "::1")
    ):
        return Observer(session, worker, request)
