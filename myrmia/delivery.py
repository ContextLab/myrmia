"""Strict local llama.cpp delivery. No proxy, redirects, chat rewriting or prompt caching."""

import hashlib
import http.client
import json
from urllib.parse import urlsplit


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


class Llama:
    """Trust a dedicated local llama-server with the Llama 3 instruction vocabulary.

    Send explicit token IDs. Round-trip all user-controlled text without special
    tokens and require the engine's prompt echo and fresh prefill counters.
    """

    template = "llama3-instruct-v1"
    before = "<|begin_of_text|><|start_header_id|>user<|end_header_id|>\n\n"
    after = "<|eot_id|><|start_header_id|>assistant<|end_header_id|>\n\n"

    def __init__(self, cfg):
        self.cfg = cfg
        self.port = urlsplit(cfg["endpoint"]).port
        self.check()
        self.prefix = self.encode(self.before, True)
        self.suffix = self.encode(self.after, True)
        if self.prefix != [128000, 128006, 882, 128007, 271] or self.suffix != [
            128009,
            128006,
            78191,
            128007,
            271,
        ]:
            raise ValueError("Requires a Llama 3 instruction tokenizer")

    def permit(self):
        """Overridden by the coordinator when a run is attached."""

    def call(self, route, **params):
        if params:
            self.permit()
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=600)
        try:
            conn.request(
                "POST" if params else "GET",
                "/" + route,
                canonical(params) if params else None,
                {"Content-Type": "application/json"},
            )
            response = conn.getresponse()
            if response.status != 200:
                raise ValueError(f"Local llama-server {route} failed ({response.status})")
            data = response.read(32 * 1024**2)
            if response.read(1):
                raise ValueError("Oversized llama-server response")
            return json.loads(data)
        finally:
            conn.close()

    def check(self):
        info = self.call("props")
        if (
            info.get("model_alias") != self.cfg["model"]
            or info["default_generation_settings"]["n_ctx"] < self.cfg["context"]
            or info["total_slots"] < self.cfg["slots"]
        ):
            raise ValueError("Check local llama-server model alias, context per slot and slots")
        identity = digest(
            canonical(
                [
                    info.get(k)
                    for k in (
                        "model_alias",
                        "model_path",
                        "build_info",
                        "chat_template",
                        "model_ftype",
                    )
                ]
            )
        )
        if self.cfg.setdefault("identity", identity) != identity:
            raise ValueError("Loaded model or server changed. Start a new reading.")

    def encode(self, text, special=False):
        ids = self.call("tokenize", content=text, add_special=False, parse_special=special)[
            "tokens"
        ]
        if not special and any(type(i) is not int or not 0 <= i < 128000 for i in ids):
            raise ValueError("Unexpected control token in ordinary text")
        return ids

    def count(self, text):
        return len(self.encode(text))

    def prepare(self, prompt, limit):
        ids = self.encode(prompt)
        if self.call("detokenize", tokens=ids)["content"] != prompt:
            raise ValueError("Tokenization changed the prompt")
        sequence = self.prefix + ids + self.suffix
        if len(sequence) + limit + 8 > self.cfg["context"]:
            raise ValueError(
                "Full request exceeds the active slot. Replan with a smaller fraction."
            )
        return dict(
            prompt=sequence,
            n_predict=limit,
            cache_prompt=False,
            temperature=0,
            return_tokens=True,
            stream=False,
        )

    def infer(self, prompt, request):
        result = self.call("completion", **request)
        n = len(request["prompt"])
        if (
            result.get("model") != self.cfg["model"]
            or result.get("prompt") != self.before + prompt + self.after
            or result.get("truncated") is not False
            or result.get("stop") is not True
            or result.get("tokens_evaluated") != n
            or result["timings"].get("cache_n") != 0
            or result["timings"].get("prompt_n") != n
            or result.get("stop_type") not in ("eos", "word")
            or not 0 < result["tokens_predicted"] <= request["n_predict"]
        ):
            raise ValueError("Incomplete generation or unverified prompt delivery")
        self.check()
        return result["content"], dict(
            template=self.template,
            model=self.cfg["model"],
            backend=self.cfg["identity"],
            prompt=digest(prompt.encode()),
            request=digest(canonical(request)),
            echo=digest(result["prompt"].encode()),
            prefill=n,
            generated=result["tokens_predicted"],
        )
