"""Compare a local specialist to a larger server on the frozen fresh questions."""

from benchmarks import study_gate
import json
import time
from myrmia.workers.openai_compat import _post_json

from . import confirm, frontier

MODEL = "qwen4:35b-a3b-bf16"


def call(port, model, prompt, limit=1, context=32768):
    study_gate.legacy_entry("server.call")
    body = dict(
        model=model,
        messages=[dict(role="user", content=prompt)],
        stream=False,
        think=False,
        keep_alive="5m",
        options=dict(temperature=0, seed=42, num_ctx=context, num_predict=limit),
    )
    start = time.monotonic()
    result = _post_json(f"http://127.0.0.1:{port}/api/chat", body, timeout=300)
    if not result.get("done") or result["model"] != model or result["prompt_eval_count"] >= context:
        raise ValueError("Check model and context")
    return dict(
        model=model,
        text=result["message"]["content"],
        tokens_in=result["prompt_eval_count"],
        tokens_out=result["eval_count"],
        finish=result["done_reason"],
        seconds=round(time.monotonic() - start, 4),
        load=round(result["load_duration"] / 1e9, 4),
    )


def collect(port, folder, path):
    study_gate.legacy_entry("server.collect")
    with path.open("x") as out:
        for d, key, q, choices, _ in confirm.cases(folder):
            a = call(port, MODEL, frontier.prompt(q, choices, False)[0])
            print(json.dumps(dict(dataset=d, id=key, **a)), file=out, flush=True)
