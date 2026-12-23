"""Opt-in sizing for text exchanges on an explicitly selected local llama-server."""

from dataclasses import dataclass
import http.client
import re
import time

from . import admission

MARGIN = 256
FLOOR = 512


class MeterError(ValueError):
    """A project request or receipt cannot be measured reliably."""

    def __init__(self, reason, **details):
        super().__init__(reason)
        self.details = details


def require(condition, reason, **details):
    if not condition:
        raise MeterError(reason, **details)


def server(endpoint):
    match = re.fullmatch(r"http://127\.0\.0\.1:([0-9]{1,5})/v1/?", endpoint or "")
    require(
        match and 0 < int(match[1]) < 65536,
        "Use the local llama-server at http://127.0.0.1:PORT/v1",
    )
    return endpoint.rstrip("/")[:-3]


@dataclass(frozen=True)
class Size:
    window: int
    tokens: int
    margin: int = MARGIN
    bos: int = 1

    @property
    def room(self):
        return self.window - self.tokens - self.margin - self.bos

    def limit(self, requested):
        require(
            self.room >= min(FLOOR, requested),
            "Insufficient measured project context for a reply",
            project_size=vars(self),
            minimum_reply=min(FLOOR, requested),
        )
        return min(self.room, requested)


class Meter:
    def __init__(self, endpoint, model, window, deadline, *, remaining=None, stopped=lambda: False):
        self.server = server(endpoint)
        self.model = model
        self.window = window
        self.deadline = deadline
        self.remaining = remaining
        self.stopped = stopped

    def left(self):
        remaining = self.remaining() if self.remaining else None
        left = self.deadline - time.monotonic()
        if remaining is not None:
            left = min(left, remaining)
        require(left > 0 and not self.stopped(), "Project measurement expired or stopped")
        return left

    def rpc(self, path, body=None):
        from .workers.openai_compat import _get_json, _post_json

        try:
            args = (
                (_get_json, self.server + path)
                if body is None
                else (_post_json, self.server + path, body)
            )
            result = admission.metadata(*args, timeout=5, remaining=self.left, stopped=self.stopped)
            self.left()
        except MeterError:
            raise
        except (OSError, ValueError, http.client.HTTPException, TypeError, RecursionError) as exc:
            raise MeterError("Local project metadata unavailable") from exc
        require(isinstance(result, dict), "Invalid local project metadata")
        return result

    def active(self):
        props = self.rpc("/props")
        settings = props.get("default_generation_settings")
        size = settings.get("n_ctx") if isinstance(settings, dict) else None
        require(props.get("model_alias") == self.model, "Local project model changed")
        require(
            type(size) is int and size >= self.window, "Local project window smaller or unknown"
        )

        return size

    def measure(self, messages):
        require(
            messages
            and all(
                isinstance(m, dict)
                and set(m) == {"role", "content"}
                and m["role"] in ("system", "user", "assistant")
                and isinstance(m["content"], str)
                and m["content"].strip()
                for m in messages
            ),
            "Expected project text messages",
        )
        self.active()
        prompt = self.rpc("/apply-template", dict(messages=messages)).get("prompt")
        require(isinstance(prompt, str) and prompt.strip(), "Invalid project template")
        try:
            prompt.encode("utf-8")
        except UnicodeError as exc:
            raise MeterError("Invalid project template encoding") from exc
        offset = 0
        for m in messages:
            content = m["content"]
            start = prompt.find(content, offset)
            require(start >= offset, "Project template lost message content")
            offset = start + len(content)
        ids = self.rpc(
            "/tokenize", dict(content=prompt, add_special=False, parse_special=True)
        ).get("tokens")
        require(
            isinstance(ids, list) and ids and all(type(x) is int and x >= 0 for x in ids),
            "Invalid project token list",
        )
        return Size(self.window, len(ids))

    def fit(self, prefix, exchanges, requested):
        """Retain the longest suffix with an intact latest exchange and reply reserve."""
        while True:
            messages = prefix + [m for pair in exchanges for m in pair]
            size = self.measure(messages)
            if size.room >= min(FLOOR, requested) or len(exchanges) <= 1:
                return messages, size.limit(requested)
            exchanges.pop(0)


def check_worker(row):
    from .workers import worker_from_row
    from .workers.openai_compat import local_qwen_gguf, disable_reasoning

    require(
        row["kind"] == "openai"
        and not row.get("ollama")
        and not row.get("provider")
        and not row.get("est_cost_per_call"),
        "Use an unpriced local llama-server worker",
    )
    endpoint = row.get("endpoint")
    server(endpoint)
    model = row.get("model")
    require(
        model
        and not disable_reasoning(endpoint.rstrip("/"), model, None)
        and not local_qwen_gguf(endpoint, model, None)
        and not worker_from_row(row).api_key,
        "Use a local text worker without reasoning controls or credentials",
    )


def counts(usage):
    """Only retain numeric usage fields, even when the server sends extra data."""
    if not isinstance(usage, dict):
        return None
    fields = ("prompt_tokens", "completion_tokens", "total_tokens")
    clean = {k: usage[k] for k in fields if type(usage.get(k)) is int}
    for group, names in (
        ("prompt_tokens_details", ("cached_tokens", "cache_write_tokens")),
        ("completion_tokens_details", ("reasoning_tokens",)),
    ):
        details = usage.get(group)
        if isinstance(details, dict):
            clean[group] = {k: details[k] for k in names if type(details.get(k)) is int}
    return clean


def validate(reply, model, size, limit):
    """Validate before any evidence credit or release of future work."""
    from .workers.openai_compat import inline_thinking

    require(isinstance(reply, dict) and reply.get("model") == model, "Metered model mismatch")
    choices = reply.get("choices")
    require(
        isinstance(choices, list) and len(choices) == 1 and isinstance(choices[0], dict),
        "Invalid metered response",
    )
    choice = choices[0]
    msg = choice.get("message")
    require(
        isinstance(msg, dict)
        and choice.get("finish_reason") == "stop"
        and msg.get("role") == "assistant"
        and isinstance(msg.get("content"), str)
        and msg["content"].strip()
        and not inline_thinking(msg["content"])
        and not any(
            msg.get(k)
            for k in (
                "tool_calls",
                "function_call",
                "refusal",
                "reasoning_content",
                "reasoning",
                "thinking",
                "reasoning_details",
            )
        )
        and not any(v.get("truncated") for v in (reply, choice, msg)),
        "Incomplete metered response",
    )
    try:
        msg["content"].encode("utf-8")
    except UnicodeError as exc:
        raise MeterError("Invalid metered text encoding") from exc
    usage = reply.get("usage")
    require(isinstance(usage, dict), "Missing metered usage")
    i, o, total = (usage.get(k) for k in ("prompt_tokens", "completion_tokens", "total_tokens"))
    require(
        all(type(n) is int for n in (i, o, total))
        and size.tokens <= i <= size.tokens + 1
        and 0 < o <= limit
        and i + o == total,
        "Inconsistent metered usage",
    )
    details = usage.get("prompt_tokens_details", {})
    require(isinstance(details, dict), "Invalid metered cache details")
    cached = details.get("cached_tokens", 0)
    written = details.get("cache_write_tokens", 0)
    require(
        type(cached) is int
        and type(written) is int
        and cached >= 0
        and written >= 0
        and cached + written <= i,
        "Inconsistent metered cache",
    )
    completion = usage.get("completion_tokens_details", {})
    require(
        isinstance(completion, dict)
        and type(completion.get("reasoning_tokens", 0)) is int
        and completion.get("reasoning_tokens", 0) == 0,
        "Unexpected project reasoning usage",
    )
