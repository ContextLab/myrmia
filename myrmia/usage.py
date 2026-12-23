"""Post-run token and time accounting. Never authorizes a send or settles a reservation."""

from decimal import Decimal
import math

from .resources import DEFAULT_ENDPOINT
from .workers.openai_compat import _get_json, _post_json, local_qwen_gguf, inline_thinking


def _count(value):
    return value if type(value) is int and value >= 0 else None


def _fields(value):
    return value if isinstance(value, dict) else {}


def _tokens(provider, usage):
    usage = _fields(usage)
    if provider == "anthropic":
        fresh = _count(usage.get("input_tokens"))
        cached = _count(usage.get("cache_read_input_tokens", 0))
        written = _count(usage.get("cache_creation_input_tokens", 0))
        total = None if None in (fresh, cached, written) else fresh + cached + written
        generated = _count(usage.get("output_tokens"))
        reasoning = None
    else:
        total = _count(usage.get("prompt_tokens"))
        generated = _count(usage.get("completion_tokens"))
        details = _fields(usage.get("prompt_tokens_details"))
        cached = _count(details.get("cached_tokens"))
        written = _count(details.get("cache_write_tokens"))
        reasoning = _count(_fields(usage.get("completion_tokens_details")).get("reasoning_tokens"))
        if total is None or (cached or 0) + (written or 0) > total:
            cached = written = None
        if reasoning is not None and (generated is None or generated < reasoning):
            reasoning = None
    return dict(
        input_tokens=total,
        cached_input=cached,
        cache_write=written,
        generated_tokens=generated,
        reasoning_tokens=reasoning,
        other_generated_tokens=generated - reasoning if reasoning is not None else None,
    )


def _price(row, card):
    """Compute a token estimate from explicit rates. All generated tokens count once."""
    if row["provider"] == "local":
        return Decimal(0)
    if not card or row["identity"] != "match":
        return None
    total, generated = row["input_tokens"], row["generated_tokens"]
    if total is None or generated is None:
        return None

    def rate(k):
        value = card[k]
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError("Use non-negative finite USD rates per million tokens")
        return Decimal(str(value))

    try:
        cost = total * rate("input") + generated * rate("output")
        for count, key, base in [
            ("cached_input", "cached", "input"),
            ("cache_write", "cache_write", "input"),
            ("reasoning_tokens", "reasoning", "output"),
        ]:
            if key not in card:
                continue
            delta = rate(key) - rate(base)
            if delta and row[count] is None:
                return None
            cost += delta * (row[count] or 0)
        return cost / 1_000_000
    except KeyError:
        return None


def _estimate(choice, reply, row):
    """Count only the public text. Never reconstruct provider-private tokens."""
    endpoint = choice.get("endpoint") or DEFAULT_ENDPOINT
    if (
        choice.get("ollama")
        or row["provider"] != "local"
        or row["identity"] != "match"
        or not local_qwen_gguf(endpoint, row["model"], None)
        or reply.get("tools")
        or row["generated_tokens"] is None
    ):
        return
    text = reply.get("content")
    if not isinstance(text, str) or inline_thinking(text):
        return
    server = endpoint.rstrip("/")[:-3]
    try:
        if _get_json(server + "/props", timeout=3)["model_alias"] != row["model"]:
            return
        tokens = (
            _post_json(
                server + "/tokenize",
                dict(content=text, add_special=False, parse_special=False),
                timeout=5,
            )["tokens"]
            if text
            else []
        )
        if isinstance(tokens, list) and len(tokens) <= row["generated_tokens"]:
            row.update(
                visible_estimate=len(tokens),
                remainder_estimate=row["generated_tokens"] - len(tokens),
            )
    except (OSError, ValueError, KeyError, TypeError):
        pass


def summarize(events, *, rates=None, retokenize=False):
    """Join by send ID. Preserve missing observations, including a possible charge on timeout."""
    if type(retokenize) is not bool:
        raise TypeError("Use a boolean retokenize setting")

    def key(event):
        return event["submission"], event["data"].get("call")

    replies = {
        key(e): e["data"]
        for e in events
        if e["kind"] == "receive"
        or (
            e["kind"] == "malformed"
            and (e["data"].get("meter_error") or e["data"].get("review_error"))
        )
    }
    unsent = {key(e) for e in events if e["kind"] == "not_sent"}
    times = {key(e): e["data"]["elapsed_s"] for e in events if e["kind"] == "service"}
    selected = {}
    rows = []
    known = Decimal(0)
    service = []
    for e in events:
        data = e["data"]
        if e["kind"] == "selected":
            selected[e["submission"]] = data
        if e["kind"] == "service" and key(e) not in unsent:
            service.append(data["elapsed_s"])
        if e["kind"] != "send" or key(e) in unsent:
            continue
        reply = replies.get(key(e), {})
        role = data["role"]
        classifier = role["kind"] == "classifier"
        provider = data.get("provider", "local" if classifier else None)
        model = role.get("model") or data.get("payload", {}).get("model")
        if provider == "local" and not classifier:
            from .board import local_worker

            worker = selected.get(e["submission"], {})
            if not worker or not local_worker(
                dict(
                    worker,
                    kind=worker.get("adapter", "openai"),
                    endpoint=worker.get("endpoint") or DEFAULT_ENDPOINT,
                    est_cost_per_call=worker.get("est_cost_per_call"),
                )
            ):
                provider = "custom"
        usage = reply.get("usage")
        if classifier and not usage:
            usage = dict(completion_tokens=reply.get("tokens"))
        row = dict(
            call=data["call"],
            submission=e["submission"],
            role=role["kind"],
            model=model,
            provider=provider,
            identity=reply.get("identity"),
            finish=reply.get("finish"),
            queue_s=data.get("queue_s"),
            service_s=times.get(key(e)),
            generation=data.get("generation"),
            **_tokens(provider, usage),
        )
        if retokenize:
            _estimate(selected.get(e["submission"], {}), reply, row)
        cost = _price(row, (rates or {}).get((provider, model)))
        row["estimated_usd"] = None if cost is None else float(cost)
        if cost is not None:
            known += cost
        rows.append(row)
    missing = sum(r["estimated_usd"] is None for r in rows)

    def total(key):
        values = [r.get(key) for r in rows]
        return sum(values) if None not in values else None

    return dict(
        calls=rows,
        unpriced_calls=missing,
        priced_subtotal_usd=float(known),
        estimated_usd=None if missing else float(known),
        recorded_service_s=sum(service) if service else None,
        service_samples=len(service),
        **{
            key: total(key)
            for key in (
                "queue_s",
                "input_tokens",
                "generated_tokens",
                "reasoning_tokens",
                "other_generated_tokens",
                "visible_estimate",
                "remainder_estimate",
            )
        },
    )
