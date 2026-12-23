"""Exercise Client.ask with the worker transport scripted. No live inference."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from benchmarks import queued_trial as trial
from benchmarks.field_return.report import rows
from benchmarks.long_papers import observe, study
from myrmia import Client, ask, document_format, documents, passage_links as links, project
from myrmia.workers import openai_compat as adapter
from tests.test_models import reply
from tests.test_tree_planning import DRAFT

BODY = (
    "[A17] "
    + "Introductory detail. " * 13
    + "Blue count 15 units.\n\n"
    + "Other material.\n" * 3100
)
GOAL = "What is the count for Blue?\n\n" + study.qasper.CONTRACT
ANSWER = '{"answer":"15","evidence":["A17"]}'
EXTRA = links.HEADER + "\npaper.txt:1 → [A17]"


def delivery(enabled, *, endpoint=trial.ENDPOINT, ollama=False):
    answers = iter(['MYRMIA {"read":0,"offset":0}', "bad", ANSWER, 'PASS "15" "A17"'])
    calls = []

    def post(url, payload, **kwargs):
        assert url == endpoint + "/chat/completions" and not kwargs.get("headers")
        calls.append(json.loads(json.dumps(payload)))
        prompt = payload["messages"][0]["content"]
        if "subtasks" in prompt:
            text = DRAFT
        elif "Summarize this passage" in prompt or "Merge ordered summaries" in prompt:
            text = "Blue 15 units."
        else:
            text = next(answers)
        return dict(
            reply(text),
            model=trial.MODEL,
            usage={"prompt_tokens": 120, "completion_tokens": 10, "total_tokens": 130},
        )

    ps = {"models": [{"name": trial.MODEL, "context_length": 262144, "digest": trial.DIGEST}]}

    def metadata(url, **kwargs):
        assert url == endpoint[:-3] + "/api/ps"
        return ps

    packet = study.qasper.Packet(GOAL, BODY, {}, set())
    with (
        TemporaryDirectory() as state,
        patch.dict(os.environ, HOME=state),
        patch("myrmia.documents._get_json", side_effect=metadata),
        patch.object(adapter, "_get_json", side_effect=metadata) as refresh,
        patch.object(adapter, "_post_json", side_effect=post),
    ):
        with Client(state) as client:
            worker = client.add_worker(trial.MODEL, endpoint=endpoint, ollama=ollama)
            answer = client.ask(
                GOAL,
                files={"paper.txt": BODY},
                sole_model=True,
                worker=worker,
                paragraph_labels=enabled,
            )
            saved = observe.read(client, packet)
        with Client(state) as client:
            assert saved == observe.read(client, packet)
            assert bool(client.workers()[0]["ollama"]) == ollama
        if ollama:
            assert refresh.call_count == len(calls)
    trace, usage, delivered, drafts = saved
    assert answer == ANSWER and delivered == [answer] and "bad" in drafts.values()
    assert trace["request"]["goal"] == GOAL
    assert usage["generated_tokens"] == 10 * len(calls)
    assert [s["payload"] for s in rows(trace["events"], "send")] == calls
    return trace


class Delivery(TestCase):
    def test_tree_read_repair_review(self):
        off = delivery(False)
        on = delivery(True)
        self.assertNotIn("paragraph_labels", off["request"]["options"])
        self.assertIs(on["request"]["options"]["paragraph_labels"], True)
        sends = rows(on["events"], "send")
        roles = []
        for s, control in zip(sends, rows(off["events"], "send"), strict=True):
            self.assertNotIn("paragraph_labels", control)
            raw = json.dumps(s["payload"]).replace(on["run_id"], off["run_id"])
            payload = json.loads(raw)
            if info := s.get("paragraph_labels"):
                self.assertEqual(s["role"]["task"], on["run"]["root_task_id"])
                roles.append(s["role"]["kind"])
                self.assertTrue(info["included"])
                self.assertEqual(info["bytes"], len(EXTRA.encode()))
                first = payload["messages"][0]
                a, b = info["span"]
                text = first["content"]
                self.assertEqual(text[a:b], EXTRA)
                self.assertEqual(text.count(EXTRA), 1)
                first["content"] = text[:a] + text[b:]
            self.assertEqual(payload, control["payload"])
        self.assertEqual(roles, ["integrate", "integrate", "repair", "verify"])
        self.assertEqual(len(sends), 11)
        self.assertEqual(
            [s["part"] for s in rows(on["events"], "format_context") if s["included"]],
            ["workspace result", "failed draft"],
        )
        self.assertIn("Local format feedback", sends[-2]["payload"]["messages"][0]["content"])

    def test_tight_continuation_preserves_read(self):
        evidence = "Some original evidence"
        prefix = "Preamble π " + evidence + "\nOther instructions"
        first = dict(messages=[dict(role="user", content=prefix)], max_tokens=512)
        mapped, info = links.fit(first, (evidence, EXTRA), 262144)
        end = "The retrieved text" + "\nUse the evidence to finish your assigned task."
        later = dict(first, messages=[dict(role="user", content=prefix + end)])
        limit = links._request_bytes(later["messages"], later) + 512 + 144
        # First fits with labels, the longer continuation fits exactly without them.
        limit = max(limit, links._request_bytes(mapped["messages"], mapped) + 512 + 144)
        self.assertEqual(links.fit(first, (evidence, EXTRA), limit), (mapped, info))
        plain, skip = links.fit(later, (evidence, EXTRA), limit)
        self.assertEqual(skip, dict(included=False, reason="reply reserve"))
        self.assertIs(plain, later)
        turns = [
            dict(payload=mapped, paragraph_labels=info, call="first"),
            dict(payload=plain, paragraph_labels=skip, call="second"),
        ]
        self.assertEqual(
            list(document_format._results(turns)),
            [("retrieved evidence", "second", "The retrieved text")],
        )

    def test_source_boundaries(self):
        with TemporaryDirectory() as folder:
            root = Path(folder) / "sources"
            entries = project.snapshot(
                root, [("paper.txt", BODY.encode()), ("other.md", b"[X9] More.")]
            )
            options = dict(paragraph_labels=True, sole_model=True, format="auto")
            session = SimpleNamespace(request={"options": options}, root=root, files=entries)
            worker = dict(
                kind="openai", endpoint=trial.ENDPOINT, model=trial.MODEL, est_cost_per_call=0
            )
            task = dict(
                goal=GOAL,
                reply_name="response.txt",
                context_window=262144,
                source_notes="paper.txt:1 Blue count 15 units.\nother.md:1 More.",
            )
            with patch.object(project, "read", wraps=project.read) as read:
                self.assertEqual(links.prepare(session, worker, task, {0})[1], EXTRA)
                read.assert_called_once_with(root, entries[0], limit=entries[0]["size"])
                read.reset_mock()
                self.assertFalse(links.prepare(session, worker, task, set())[1])
                for key in ("shared_pool", "allow_cloud", "has_project", "queue_only"):
                    with patch.dict(options, {key: True}):
                        self.assertIsNone(links.prepare(session, worker, task, None))
                for changes in (
                    {"reasoning": "medium"},
                    {"provider": "ssh"},
                    {"model": "different"},
                ):
                    self.assertIsNone(links.prepare(session, dict(worker, **changes), task, None))
                for key in ("parent_id", "paged", "document", "expected"):
                    self.assertIsNone(
                        links.prepare(session, worker, dict(task, **{key: True}), None)
                    )
                read.assert_not_called()
            (root / "0").write_bytes(BODY.replace("A17", "A18").encode())
            self.assertFalse(links.prepare(session, worker, task, {0})[1])

    def test_exact_locator_before_reading(self):
        with TemporaryDirectory() as folder:
            root = Path(folder) / "sources"
            entries = project.snapshot(
                root, [("x.md", b"z" * links.MAX_SOURCE), ("prefix.md", b"[Q24] Apples.")]
            )
            options = dict(paragraph_labels=True, sole_model=True, format="auto")
            session = SimpleNamespace(request={"options": options}, root=root, files=entries)
            worker = dict(
                kind="openai", endpoint=trial.ENDPOINT, model=trial.MODEL, est_cost_per_call=0
            )
            task = dict(
                goal=GOAL,
                reply_name="response.txt",
                context_window=262144,
                source_notes="prefix.md:1 Apples.",
            )
            with patch.object(project, "read", wraps=project.read) as read:
                for change in (
                    dict(goal="List exact commands."),
                    dict(source_notes="Requested record excerpts\nprefix.md:1 Apples."),
                ):
                    self.assertIsNone(links.prepare(session, worker, dict(task, **change), None))
                read.assert_not_called()
                self.assertEqual(
                    links.prepare(session, worker, task, None)[1],
                    links.HEADER + "\nprefix.md:1 → [Q24]",
                )
                read.assert_called_once_with(root, entries[1], limit=entries[1]["size"])
            (root / "1").write_bytes(b"[Q24] Apples. Extra")
            with self.assertRaisesRegex(ValueError, "exceeds the read limit"):
                project.read(root, entries[1], limit=entries[1]["size"])
            self.assertFalse(links.prepare(session, worker, task, None)[1])

    def test_ambiguous_neighbor(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "paper.txt"
            body = (
                "[A17] "
                + "Introductory detail. " * 9
                + "Blue count 15 units.\n[B19] Red count 13 units.\n"
            )
            path.write_text(body)
            notes = documents.excerpts([path], "Which Blue and Red count?", 3200)
            self.assertEqual(notes.count("paper.txt:1 "), 2)
            self.assertFalse(links.associations({path.name: body}, notes))

    def test_strict_option(self):
        with (
            TemporaryDirectory() as state,
            self.assertRaisesRegex(ValueError, "boolean paragraph_labels"),
        ):
            ask(GOAL, state_dir=state, paragraph_labels=1)
