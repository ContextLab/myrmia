"""Read-only accounting for the interrupted measurement. Never resume or score it."""

import json

from benchmarks import name_trial
from myrmia.workers.openai_compat import marked_text

from .run import BASE, OUT, initial, manifest, read, service, trial

HEAD = "907a910765cbe4fa0842d1dea7fa3871ed1d8201"
INVENTORY = "d6c8cc4eb8175684966b558fe7a0b3b16a67dee575004aa1b6d135f3bc99efb2"
LAST = "16A"
PREFIX = 31


def receipt(raw, body, final):
    """Retain only verified public text. Reject any mismatch in the observed stop."""
    response = json.loads(raw)
    [choice] = response["choices"]
    msg = choice["message"]
    assert msg["role"] == "assistant" and response["model"] == trial.MODEL
    assert choice["finish_reason"] == "stop"
    assert set(msg) == {"role", "content"}
    counts = response["usage"]
    assert set(counts) <= {
        "prompt_tokens",
        "completion_tokens",
        "total_tokens",
        "prompt_tokens_details",
    }
    assert all(
        type(counts[k]) is int and counts[k] > 0
        for k in ("prompt_tokens", "completion_tokens", "total_tokens")
    )
    assert counts["prompt_tokens"] <= 262144 - 1800 and counts["completion_tokens"] <= 1800
    assert counts["total_tokens"] == counts["prompt_tokens"] + counts["completion_tokens"]
    detail = counts.get("prompt_tokens_details", {})
    assert set(detail) <= {"cached_tokens"}
    cache = detail.get("cached_tokens", 0)
    assert type(cache) is int and 0 <= cache <= counts["prompt_tokens"]
    service.check_signal(service.reasoning_summary(response), "none")
    if final:
        assert msg["content"].strip() and "</think>" in msg["content"]
        assert counts["prompt_tokens"] == 201 and counts["completion_tokens"] == 805
        assert not any(
            obj.get(k) for obj in (response, choice, msg) for k in ("error", "truncated", "refusal")
        )
        try:
            name_trial.check(raw, body, verifier=True)
        except AssertionError as error:
            link = error.__traceback__
            while link.tb_next:
                link = link.tb_next
            assert link.tb_frame.f_code is service.public_result.__code__
        else:
            raise ValueError("Expected marker rejection")
        return {
            "model": trial.MODEL,
            "finish": "stop",
            "usage": counts,
            "withheld": "inline marker",
        }
    result = name_trial.check(raw, body, verifier=True)
    assert not marked_text(result["reply"])
    return result


def verify_inventory(folder, freeze, stop):
    """Check private provenance before any response is eligible for display."""
    assert freeze["head"] == HEAD
    assert freeze == manifest({k: freeze[k] for k in ("head", "python")})
    before = freeze["order"][:PREFIX]
    assert freeze["order"][PREFIX] == LAST and len(freeze["order"]) == 52
    assert stop == {
        "finished": before,
        "stage": LAST,
        "error": "AssertionError",
        "elapsed": 183.11810875000083,
    }
    expected = {
        "attempt",
        "before.json",
        "freeze.json",
        "load-request.json",
        "load.json",
        "preload-resources.json",
        "ready.json",
        "stop.json",
    }
    for name in [*before, LAST]:
        expected.update(
            name + s
            for s in (
                ".request",
                ".raw",
                "-duration.json",
                "-intent.json",
                "-resources.json",
                "-status.json",
            )
        )
        if name != LAST:
            expected.update((name + ".json", name + "-reading.json"))
    observed = folder.parent / "observed-files.json"
    assert trial.digest(observed.read_bytes()) == INVENTORY
    hashes = read(observed)
    assert set(hashes) == expected and trial.files(folder) == hashes


def audit(folder=OUT):
    if not __debug__:
        raise RuntimeError("Assertions required")
    freeze = read(folder / "freeze.json")
    stop = read(folder / "stop.json")
    verify_inventory(folder, freeze, stop)
    assert read(folder.parent / "lock.json") == {k: freeze[k] for k in ("head", "python")}
    before = read(folder / "before.json")
    assert (
        name_trial.idle(before)
        and before["version"]["version"] == "0.40.25"
        and before["installed"]["digest"] == trial.DIGEST
    )
    assert read(folder / "load-request.json") == {"model": trial.MODEL, "stream": False}
    name_trial.validate_load(read(folder / "load.json"))
    initial.gate.validate(read(folder / "preload-resources.json"), before=True)
    name_trial.validate_service(read(folder / "ready.json"))
    replies = {}
    for name in [*stop["finished"], LAST]:
        body = freeze["calls"][name]
        initial.gate.validate(read(folder / (name + "-resources.json")), before=True)
        intent = read(folder / (name + "-intent.json"))
        name_trial.validate_service(intent["service"])
        assert intent["remaining"] == 300
        assert read(folder / (name + "-status.json")) == {"status": 200}
        elapsed = read(folder / (name + "-duration.json"))["elapsed"]
        assert 0 < elapsed <= 300
        wire = (folder / (name + ".request")).read_bytes()
        assert wire == service.encoded(body) and trial.digest(wire) == freeze["wire"][name]
        raw = (folder / (name + ".raw")).read_bytes()
        observation = receipt(raw, body, name == LAST)
        reading = None
        if name != LAST:
            original = read(folder / (name + ".json"))
            name_trial.validate_service(original["service"])
            assert original["response"] == trial.digest(raw) and original[
                "request"
            ] == trial.digest(wire)
            assert observation.items() <= original.items() and original["elapsed"] == elapsed
            reading = read(folder / (name + "-reading.json"))["elapsed"]
            assert elapsed <= reading <= 600
        replies[name] = dict(observation, elapsed=elapsed, reading=reading)
    assert sum(r["reading"] or r["elapsed"] for r in replies.values()) <= stop["elapsed"]
    return {"freeze": freeze, "replies": replies, "stop": stop, "preload": True}


if __name__ == "__main__":
    trial.save(BASE / "interrupted.json", audit())
