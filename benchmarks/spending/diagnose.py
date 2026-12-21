"""Offline classification of the isolated checker replies, without executing tools."""

from pathlib import Path
import json
from copy import deepcopy
from unittest.mock import patch
from myrmia.controller import Controller

from myrmia import DocumentOptions
from myrmia.prompt import PromptError
from tests.test_final_text_records import RecordedChecks
from tests.test_models import reply

from audit import read, digest


def classify(packet, result):
    if result.get("error"):
        return None, result["error"]
    if not result.get("identity"):
        return None, "unknown identity"
    if result["finish"] != "stop" or not result.get("reply"):
        return None, "incomplete"
    if result["reply"].strip().startswith("MYRMIA "):
        return None, "operation instead of verdict"
    settle = Controller._finish_check

    def no_repair(*args, **kw):
        return settle(*args, **dict(kw, repair=False))

    t = RecordedChecks()
    try:
        t.setUp()
        t.enterContext(patch.object(Controller, "_finish_check", no_repair))
        cases, worker, model = t.study(packet["study"])
        case = cases[packet["index"] - 1]
        answers = [c["reply"] for c in case["run"]["calls"][:2]]
        t.post.side_effect = [dict(reply(x), model=model) for x in answers + [result["reply"]]]
        try:
            t.client.ask(
                case["prompt"],
                files=case["files"] or None,
                worker=worker,
                sole_model=True,
                documents=DocumentOptions(context=32768),
                max_calls=16,
            )
        except (PromptError, ValueError):
            pass
        trace = t.client.trace(t.client.submissions()[0]["id"])
        turns = [e["data"] for e in trace["events"] if e["kind"] == "send"]
        assert len(turns) == 3 and turns[-1]["role"]["kind"] == "verify"
        assert turns[-1]["payload"]["messages"] == packet["payload"]["messages"]
        assert t.post.call_count == 3
        for e in trace["run_events"]:
            if e["type"] == "check":
                info = json.loads(e["detail"])
                return info["passed"], info["verdict"]
        return None, "no check"
    finally:
        t.doCleanups()


def rows(root):
    directory = root / "checker"
    spec = read(directory / "spec.json")
    assert digest(root / "checkers.py") == spec["source"]
    for name, i, variant in spec["order"]:
        size = "big" if name == read(root / "hardware.json")["big"]["name"] else "small"
        p = directory / f"{size}-{i}-{variant}"
        if not (p / "result.json").exists():
            raise ValueError(
                f"Missing frozen checker result for {p.name}. Cannot score the complete batch."
            )
        packet = spec["packets"][i]
        payload = deepcopy(packet["payload"])
        setup = read(p / "setup.json")
        payload["model"] = setup["models"][0]["id"]
        assert Path(payload["model"]).name == name
        if variant == "extra":
            m = payload["messages"][-1]
            m["content"] = spec["extra"] + "\n" + m["content"]
        assert payload == read(p / "payload.json")
        r = read(p / "result.json")
        verdict, reason = classify(packet, r)
        correct = i < 2
        label = (
            "unusable"
            if verdict is None
            else ("correct approval" if correct else "wrong approval")
            if verdict
            else ("false rejection" if correct else "rejection")
        )
        yield dict(
            arm=p.name,
            case=packet["study"] + "/" + str(packet["index"]),
            grade=label,
            verdict=reason,
            elapsed=r["elapsed"],
            load=setup["load"],
            usage=r.get("usage"),
            identity=r.get("identity"),
            finish=r.get("finish"),
            window=setup["models"][0]["meta"]["n_ctx"],
            input_hash=digest(p / "payload.json"),
            outcome_hash=digest(p / "result.json"),
        )


if __name__ == "__main__":
    print(json.dumps(list(rows(Path.cwd())), indent=2))
