"""Compare actual planner messages and protected balances with scripted replies."""

from contextlib import nullcontext
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from benchmarks.long_papers.festival import assignment
from myrmia import Client, planning, project
from myrmia.workers.openai_compat import _request_bytes
from tests import test_tree_planning as tree
from tests.test_models import reply


def inventory(messages):
    return json.loads(
        next(x for x in messages[1]["content"].splitlines() if x.startswith('{"count":'))
    )


class Drafts(TestCase):
    def test_last_funded_draft(self):
        packet = assignment()[1]
        for pooled in (False, True):
            for ceiling, protected, calls in ((16, False, 11), (16, True, 9), (30, False, 16)):
                with self.subTest(pool=pooled, ceiling=ceiling, protection=protected):
                    goal = "Which entries changed?" if protected else packet.prompt
                    answers = [
                        'MYRMIA {"read":0,"offset":%d}' % (i * 1024) for i in range(calls - 1)
                    ]
                    answers += [tree.DRAFT] + ["Blue 15"] * 4 + ['PASS "Blue" "15"']
                    trace = tree.TreePlanning().submit(
                        answers,
                        n=ceiling,
                        enabled=protected,
                        shared_pool=pooled,
                        execute=True,
                        goal=goal,
                        files={"paper.txt": packet.text},
                    )
                    self.assertEqual(trace["balance"]["planning"], calls)
                    self.assertEqual(trace["balance"]["uncommitted"], ceiling - calls - 5)
                    self.assertEqual(len(tree.rows(trace, "workspace")), calls - 1)
                    self.assertEqual(len(tree.rows(trace, "assignment")), 1)
                    sends = tree.rows(trace, "send")
                    for i, send in enumerate(sends[:calls]):
                        payload = send["payload"]
                        msgs = payload["messages"]
                        self.assertIn(goal, msgs[1]["content"])
                        self.assertEqual(
                            inventory(msgs)["samples"],
                            [dict(id=0, start=0, text=packet.text, next=None)],
                        )
                        self.assertEqual(planning.TREE_PLAN in msgs[0]["content"], i < calls - 1)
                        self.assertEqual(planning.FINAL_PLAN in msgs[0]["content"], i == calls - 1)
                        self.assertLess(
                            _request_bytes(msgs, payload) + payload["max_tokens"] + 144, 262144
                        )
                        if i:
                            page = json.loads(msgs[-1]["content"].splitlines()[1])
                            self.assertEqual(
                                page["text"].encode(),
                                packet.text.encode()[page["start"] : page["next"]],
                            )
                    self.assertIn("Finish now", msgs[-1]["content"])
                    self.assertNotIn(
                        planning.TREE_PLAN, sends[calls]["payload"]["messages"][0]["content"]
                    )

    def test_complete_uneven_files_and_notes(self):
        files = {
            "long.txt": ("line 🍀\n" * 1700) + planning.TREE_PLAN,
            "short.txt": planning.FINAL_PLAN,
        }
        trace = tree.TreePlanning().submit([tree.NOTE, tree.DRAFT], files=files, n=28)
        first, last = [s["payload"]["messages"] for s in tree.rows(trace, "send")]
        info = inventory(first)
        self.assertEqual(info["count"], 2)
        self.assertIsNone(info["next"])
        for row, sample in zip(info["files"], info["samples"], strict=True):
            self.assertEqual(sample, dict(id=row[0], start=0, text=files[row[1]], next=None))
        self.assertEqual(len(info["samples"]), 2)
        self.assertEqual(inventory(last), info)
        self.assertEqual(len(tree.rows(trace, "note")), 1)
        self.assertIn(planning.TREE_PLAN, last[0]["content"])

    def test_recheck_before_continuation(self):
        packet = assignment()[1]
        with TemporaryDirectory() as d, Client(d) as client:
            worker = client.add_worker("mock", endpoint="http://127.0.0.1:18999/v1")

            def metadata(*args, **kwargs):
                size = 8192 if post.call_count else 262144
                return dict(model_alias="mock", default_generation_settings=dict(n_ctx=size))

            with (
                patch.object(client._store, "transport_slot", return_value=nullcontext()),
                patch("myrmia.documents._get_json", side_effect=metadata),
                patch(
                    "myrmia.workers.openai_compat._post_json",
                    return_value=dict(reply(tree.NOTE), model="mock"),
                ) as post,
                self.assertRaisesRegex(ValueError, "Active context shrank before dispatch"),
            ):
                client.submit_prompt(
                    packet.prompt,
                    worker=worker,
                    files={"paper.txt": packet.text},
                    sole_model=True,
                    max_calls=16,
                )
            self.assertEqual(post.call_count, 1)


class Inventory(TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder = Path(d.name)
        self.options = dict(plan=True, format="auto")
        self.worker = dict(kind="openai", endpoint="http://localhost:18999/v1", est_cost_per_call=0)
        self.measure = dict(source="llama.cpp /props", window=262144)
        self.preview = dict(estimate=dict(sections=2))
        self.session = SimpleNamespace(
            request=dict(origin="ask", options=self.options),
            events=lambda name: [
                dict(data={"preview": self.preview, "window": self.measure}[name])
            ],
        )
        self.put("a" * 16530)

    def put(self, text):
        self.session.root = self.folder / str(len(list(self.folder.iterdir())))
        self.session.files = project.snapshot(self.session.root, [("input.txt", text.encode())])

    def result(self, room=159168, selected=None):
        return project.planner_inventory(self.session, self.worker, room, selected)

    def test_scope(self):
        self.assertIsNotNone(self.result())
        self.assertIsNone(self.result(159167))
        self.assertIsNone(self.result(selected={0}))
        for target, changes in [
            (
                self.worker,
                [
                    dict(kind="cli"),
                    dict(est_cost_per_call=0.1),
                    dict(provider="ssh"),
                    dict(endpoint="https://example.org/v1"),
                    dict(credential_source="env"),
                ],
            ),
            (
                self.options,
                [
                    dict(has_project=True),
                    dict(format="page"),
                    dict(plan=False),
                    dict(accounting="tokens"),
                    dict(shared_pool=True, communication_version="old"),
                ],
            ),
            (
                self.measure,
                [dict(source="LM Studio fallback"), dict(source="fallback"), dict(window=8192)],
            ),
            (self.preview["estimate"], [dict(sections=0)]),
            (self.session.files[0], [dict(text=False), dict(derived=True)]),
            (self.session.request, [dict(origin="submit")]),
        ]:
            for change in changes:
                with self.subTest(change=change), patch.dict(target, change):
                    self.assertIsNone(self.result())
        with patch.dict(
            os.environ, MYRMIA_API_KEY="mock", MYRMIA_API_ENDPOINT=self.worker["endpoint"]
        ):
            self.assertIsNone(self.result())
        (self.session.root / "0").write_text("changed")
        with self.assertRaisesRegex(ValueError, "archived input has changed"):
            self.result()

    def test_boundary_and_escaping(self):
        limit = 16530 + 24000 - len(self.result().encode())
        self.put("a" * limit)
        self.assertEqual(len(self.result().encode()), 24000)
        self.assertIsNone(json.loads(self.result())["samples"][0]["next"])
        self.put("a" * (limit + 1))
        self.assertEqual(
            self.result(), project.overview(self.session.root, self.session.files, 3500)
        )
        raw = 'a"🍀\n' * 3200
        self.put(raw)
        old = project.overview(self.session.root, self.session.files, 3500)
        self.assertEqual(json.loads(old)["samples"], [])
        self.assertLessEqual(len(self.result().encode()), 3500)
        (sample,) = json.loads(self.result())["samples"]
        self.assertGreater(sample["next"], 0)
        self.assertEqual(sample["text"].encode(), raw.encode()[: sample["next"]])
