"""Diagnostic copies only. Render current checker input using stored upstream replies."""

import copy
import random
import time

from machines import ROOT, BIG, SMALL, dump, digest, rpc, service

CASES = [("whole-new", 1), ("reliability-new", 1), ("reliability-new", 3), ("whole-new", 3)]
EXTRA = (
    "Before deciding, check each requested result, restriction and exception separately "
    "against the supplied evidence. Keep these checks internal. Return only the required "
    "verdict and supporting lines."
)


def render():
    from tests.test_final_text_records import RecordedChecks

    packets = []
    for study, index in CASES:
        replay = RecordedChecks()
        try:
            replay.setUp()
            rows, worker, model = replay.study(study)
            case = rows[index - 1]
            turns = replay.replay(case, None, worker, model)
            current = turns[2]["payload"]
            assert turns[2]["role"]["kind"] == "verify"
            assert case["run"]["calls"][1]["reply"].strip() in current["messages"][-1]["content"]
            packets.append(dict(study=study, index=index, payload=current))
        finally:
            replay.doCleanups()
    return packets


def run():
    directory = ROOT / "checker"
    directory.mkdir()
    packets = render()
    rng = random.Random(771223)
    order = []
    for model in [SMALL, BIG]:
        variants = [("current", "extra"), ("extra", "current")] * 2
        rng.shuffle(variants)
        for i, pair in enumerate(variants):
            for variant in pair:
                order.append((model.name, i, variant))
    dump(
        directory / "spec.json",
        dict(packets=packets, order=order, extra=EXTRA, source=digest(__file__)),
    )
    for name, i, variant in order:
        model = BIG if name == BIG.name else SMALL
        p = directory / f"{'big' if model == BIG else 'small'}-{i}-{variant}"
        p.mkdir()
        payload = copy.deepcopy(packets[i]["payload"])
        payload["model"] = str(model)
        if variant == "extra":
            payload["messages"][-1]["content"] = EXTRA + "\n" + payload["messages"][-1]["content"]
        dump(p / "payload.json", payload)
        try:
            with service(p, model):
                start = time.monotonic()
                try:
                    response = rpc("/v1/chat/completions", payload, 120)
                    msg = response["choices"][0]["message"]
                    result = dict(
                        model=response.get("model"),
                        identity=response.get("model") == name
                        or response.get("model") == str(model),
                        usage=response.get("usage"),
                        finish=response["choices"][0].get("finish_reason"),
                        reply=msg.get("content"),
                    )
                except (ValueError, OSError, RuntimeError) as exc:
                    result = dict(error=type(exc).__name__, detail=str(exc))
                result["elapsed"] = time.monotonic() - start
                dump(p / "result.json", result)
        except (OSError, ValueError, RuntimeError) as exc:
            dump(p / "blocked.json", dict(error=str(exc)))
            raise
        print(p.name, result.get("finish", result.get("error")), result["elapsed"], flush=True)


if __name__ == "__main__":
    run()
