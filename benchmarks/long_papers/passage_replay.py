"""Run Client.ask offline with recorded replies and compare the actual outgoing packets."""

import json
import os
from collections import Counter
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks import queued_trial as trial
from benchmarks.field_return import report
from myrmia import Client, PromptError, passage_links
from myrmia.workers import openai_compat as adapter

from . import format_reader, observe, study

PAGE = study.ROOT / ".benchmarks/paragraph-runtime/walkthrough.html"


def replay(case, enabled):
    source = case["source"]
    original = case["data"]
    old = original["trace"]
    replies = report.rows(old["events"], "receive")
    wire = []

    def post(url, payload, **kwargs):
        assert url == trial.ENDPOINT + "/chat/completions"
        r = replies[len(wire)]
        assert not r["tools"] and r["model"] == trial.MODEL
        wire.append(json.loads(json.dumps(payload)))
        message = dict(role="assistant", content=r["content"])
        return dict(
            model=r["model"],
            usage=r["usage"],
            choices=[dict(message=message, finish_reason=r["finish"])],
        )

    packet = study.qasper.Packet(source["prompt"], source["inputs"]["paper.txt"], {}, set())
    ps = {
        "models": [{"name": trial.MODEL, "context_length": case["context"], "digest": trial.DIGEST}]
    }
    with (
        TemporaryDirectory() as state,
        patch.dict(os.environ, HOME=state),
        patch("myrmia.documents._get_json", return_value=ps),
        patch.object(adapter, "_get_json", return_value=ps),
        patch.object(adapter, "_post_json", side_effect=post),
        Client(state) as client,
    ):
        worker = client.add_worker(trial.MODEL, endpoint=trial.ENDPOINT)
        try:
            client.ask(
                source["prompt"],
                files=source["inputs"],
                sole_model=True,
                worker=worker,
                paragraph_labels=enabled,
                protect_tree_recheck=case["arm"] == "P",
            )
        except PromptError:
            assert original["error"] == "PromptError"
        else:
            raise AssertionError("Unexpected publication")
        trace, _, delivered, drafts = observe.read(client, packet)
        root = client._store.get_task(trace["run"]["root_task_id"])

    assert delivered == original["delivered"] == []
    assert Counter(drafts.values()) == Counter(original["drafts"].values())
    assert trace["request"]["options"].get("paragraph_labels", False) is enabled
    assert trace["run"]["status"] == old["run"]["status"]
    assert len(wire) == len(replies) == original["calls"]
    records = report.rows(trace["events"], "send")
    previous = report.rows(old["events"], "send")
    changes = {}
    for j, (current, prior, payload) in enumerate(zip(records, previous, wire, strict=True), 1):
        assert payload == current["payload"]
        assert current["role"]["kind"] == prior["role"]["kind"]
        assert current["role"].get("task", "").replace(trace["run_id"], old["run_id"]) == prior[
            "role"
        ].get("task", "")
        info = current.get("paragraph_labels")
        # All historical root sends in this cohort have eligible notes with spare room.
        assert bool(info) == (enabled and current["role"].get("task") == root["id"])
        if info:
            assert enabled and current["role"]["task"] == root["id"]
            assert info["included"]
            a, b = info["span"]
            first = payload["messages"][0]
            assert first["role"] == "user"
            extra = first["content"][a:b]
            assert len(extra.encode()) == info["bytes"] <= 512
            assert first["content"][:a].endswith(root["source_notes"])
            assert extra.startswith(passage_links.HEADER)
            entries = extra.removeprefix(passage_links.HEADER).strip().splitlines()
            prior_texts = [m["content"] for m in prior["payload"]["messages"]]
            assert all(passage_links.HEADER not in text for text in prior_texts)
            visible = linked = 0
            for line in entries:
                loc, tag = line.split(" → ")
                visible += any(tag in text for text in prior_texts)
                name, number = loc.split(":")
                raw = source["inputs"][name].splitlines()[int(number) - 1]
                parts = [
                    s[len(loc) + 1 :]
                    for s in root["source_notes"].splitlines()
                    if s.startswith(loc + " ")
                ]
                assert raw.startswith(tag + " ") and parts and all(s in raw for s in parts)
                assert any(tag not in s for s in parts)
                linked += any(tag in s for s in parts)
            changes[j] = dict(
                role=current["role"]["kind"],
                bytes=info["bytes"],
                entries=len(entries),
                tag_already_visible=visible,
                already_linked=linked,
                text=extra,
                request=payload,
            )
            clean = dict(first, content=first["content"][:a] + first["content"][b:])
            payload = dict(payload, messages=[clean, *payload["messages"][1:]])
        assert (
            json.loads(json.dumps(payload).replace(trace["run_id"], old["run_id"]))
            == prior["payload"]
        )
    return changes


def compare(records):
    result = {}
    panels = {}
    for key, case in records.items():
        if case["arm"] == "D":
            continue
        assert not replay(case, False)
        changes = replay(case, True)
        panels[key] = changes
        result[key] = dict(
            capture=case["score"]["digest"],
            calls=case["data"]["calls"],
            changed={
                i: {
                    k: r[k]
                    for k in ("role", "bytes", "entries", "tag_already_visible", "already_linked")
                }
                for i, r in changes.items()
            },
        )
    return result, panels


def render(records, panels):
    """Preserve the original reader and its live prompts. Separate the offline comparison."""
    page = format_reader.render(records)
    head, sep, tail = page.rpartition('  window.addEventListener("hashchange", presentStep);')
    assert sep
    data = json.dumps(panels, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    script = """
  function compareReplay() {
    const [key, step] = panel.dataset.position.split("/");
    const record = comparisons[key]?.[step];
    if (!record || location.hash.split("/").length > 2) return;
    const section = box(panel, "Separate offline test · paragraph labels", "intro replay");
    add(section, "p", "The original request did not include this list. The simulated service returned the saved reply.");
    add(section, "p", record.tag_already_visible + " of " + record.entries +
      " bracketed IDs already appeared in the original messages. The excerpts already paired " +
      record.already_linked + " with the same line number.");
    const view = details(section, "Inspect the additional " + record.bytes + " bytes");
    literal(view, record.text, "prompt added-labels");
    raw(view, "Full request to the simulated service", record.request);
  }
  window.addEventListener("hashchange", compareReplay);
  compareReplay();
"""
    return head + sep + "\n  const comparisons = " + data + ";\n" + script + tail


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    os.umask(0o077)
    records = format_reader.records()
    results, panels = compare(records)
    html = render(records, panels)
    assert report.record(html) == records
    PAGE.parent.mkdir(exist_ok=True)
    PAGE.write_text(html)
    print(json.dumps(results, indent=2, sort_keys=True))
