"""Synthetic regressions from the ten-problem worker audit. No inference server."""

import json
import tempfile
import unittest

from benchmarks import audit_worker_ten, worker_ten
from myrmia import Client
from myrmia.task_prompts import PathWorker


class TenPaths(unittest.TestCase):
    def setUp(self):
        self.cases = worker_ten.cases()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.client = Client(folder.name)
        self.addCleanup(self.client.close)

    def stage(self, case):
        goal, _ = worker_ten.inputs(case)
        docs = [(label, json.dumps(rows).encode()) for label, rows in case["files"]]
        return self.client.stage_query(goal, docs, project="test", block_size=48, fanout=2)

    def test_exact_and_composition(self):
        for case in self.cases:
            with self.subTest(case=case["id"]):
                graph = self.stage(case)
                prompts = []
                replies = iter([["incorrect"], *case["steps"]])
                worker = PathWorker(
                    lambda text: prompts.append(text) or json.dumps(next(replies)), scope_rows=True
                )
                answer = graph.evaluate(worker=worker)
                self.assertEqual(list(answer.answer), case["steps"][-1])
                self.assertEqual(
                    answer, self.client.task_graph(graph.id, project="test").verified_result()
                )
                self.assertEqual(worker.stats["exact"], 0)
                self.assertEqual(worker.stats["accepted"], len(case["steps"]))
                self.assertEqual(worker.stats["wrong"], 1)
                self.assertEqual(len(prompts), len(case["steps"]) + 1)
                for i, (text, (edition, relation)) in enumerate(zip(prompts[1:], case["edges"])):
                    self.assertIn("Stop after this edge", text)
                    self.assertNotIn("Exclude intermediate", text)
                    self.assertNotIn('{"files":0}', text)
                    self.assertIn(f"Step {i + 1}.", text)
                    data = json.loads(text.splitlines()[-1])
                    self.assertEqual(
                        data["facts"],
                        [
                            r
                            for _, rows in case["files"]
                            for r in rows
                            if (r[0], r[2]) == (edition, relation)
                        ],
                    )
                    self.assertEqual(
                        data["positions"],
                        [
                            [file, j]
                            for file, (_, rows) in enumerate(case["files"], 1)
                            for j, r in enumerate(rows)
                            if (r[0], r[2]) == (edition, relation)
                        ],
                    )

    def test_scoping_is_not_a_subject_lookup(self):
        case = self.cases[0]
        graph = self.stage(case)
        prompts = []
        worker = PathWorker(lambda text: prompts.append(text) or "[]", scope_rows=True)
        graph.evaluate(worker=worker)
        facts = json.loads(prompts[-1].splitlines()[-1])["facts"]
        self.assertTrue(any(row[1] == "Pine farm" for row in facts))
        self.assertTrue(any(row[1] == "Hill Farm" for row in facts))
        self.assertEqual(worker.stats["exact"], 1)

    def test_failed_nodes_always_close(self):
        def offline(text):
            raise TimeoutError()

        for predict, reason in [
            (offline, "transport"),
            (lambda t: '{"read":[99,0]}', "bad_request"),
            (lambda t: '{"files":0}', "budget"),
            (lambda t: "{", "malformed_command"),
            (lambda t: "", "empty_reply"),
        ]:
            with self.subTest(reason=reason):
                graph = self.stage(self.cases[0])
                worker = PathWorker(predict, max_calls=1)
                answer = graph.evaluate(worker=worker)
                self.assertEqual(list(answer.answer), self.cases[0]["steps"][-1])
                first = graph.workspace().nodes[0]
                self.assertEqual(first["reason"], reason)
                self.assertEqual(first["status"], "error")
                self.assertEqual(worker.stats["calls"], 1)

    def test_projected_splits_keep_original_positions(self):
        case = self.cases[-1]
        graph = self.stage(case)
        seen = []

        def predict(prompt):
            data = json.loads(prompt.splitlines()[-1])
            seen.extend(data["positions"])
            for (i, j), fact in zip(data["positions"], data["facts"]):
                self.assertEqual(fact, case["files"][i - 1][1][j])
            return "[]"

        worker = PathWorker(
            predict,
            scope_rows=True,
            max_calls=100,
            fits=lambda s: len(json.loads(s.splitlines()[-1])["facts"]) <= 3,
        )
        result = graph.evaluate(worker=worker)
        self.assertEqual(list(result.answer), case["steps"][-1])
        self.assertGreater(worker.stats["object_splits"], 0)
        self.assertEqual(worker.stats["error"], 0)
        self.assertTrue(seen)

    def test_intermediate_is_an_answer_even_when_later_targets_are_visible(self):
        case = self.cases[2]
        graph = self.stage(case)
        prompts = []
        replies = iter([["incorrect"], *case["steps"]])
        worker = PathWorker(lambda text: prompts.append(text) or json.dumps(next(replies)))
        graph.evaluate(worker=worker)
        self.assertIn("Ink Mill", prompts[1])
        self.assertIn("Stop after this edge", prompts[1])
        self.assertNotIn("Exclude intermediate", prompts[1])
        self.assertEqual(worker.stats["accepted"], 3)

    def test_scope_with_no_rows_is_charged_to_the_controller(self):
        case = dict(self.cases[1], edges=[[8, "booked"], [99, "uses"]])
        graph = self.stage(case)
        replies = iter(['["wrong"]', '["Glazing"]'])
        worker = PathWorker(lambda text: next(replies), scope_rows=True)
        self.assertEqual(graph.evaluate(worker=worker).answer, ())
        self.assertEqual(worker.stats["calls"], 2)
        self.assertEqual(worker.stats["exact"], 1)
        self.assertEqual(worker.stats["empty_scope"], 1)
        self.assertEqual(worker.stats["accepted"], 1)

    def test_set_formatting_preserves_strict_score_and_checked_handoffs(self):
        case = self.cases[2]
        # OpenJev returned correct sets in discovery order on the festival path.
        for enabled in (False, True):
            graph = self.stage(case)
            replies = iter(
                [
                    ["Ink Mill", "Bay Press", "Quick Ink"],
                    ["Reeds", "Echo"],
                    ["Blue Poster", "Gold Poster"],
                    ["Ink Mill", "Bay Press"],
                ]
            )
            prompts = []
            worker = PathWorker(
                lambda text: prompts.append(text) or json.dumps(next(replies)),
                normalize_sets=enabled,
            )
            self.assertEqual(list(graph.evaluate(worker=worker).answer), case["steps"][-1])
            self.assertEqual(worker.stats["accepted"], 1)
            self.assertEqual(worker.stats["normalized"], 2 if enabled else 0)
            self.assertEqual(worker.stats["wrong"], 1 if enabled else 3)
            self.assertEqual(worker.stats["exact"], 0 if enabled else 2)
            self.assertIn('Start with ["Echo","Reeds"]', prompts[2])
            if enabled:
                self.assertEqual(worker.space.nodes[1]["status"], "normalized")
                self.assertEqual(worker.space.nodes[1]["result"], ["Echo", "Reeds"])

    def test_set_formatting_never_adds_a_missing_target_or_drops_a_distractor(self):
        case = self.cases[0]
        correct = case["steps"][0]
        for proposal, ok in [
            (correct + correct, True),
            (correct[1:], False),
            (correct + ["Stall 9"], False),
            (correct + [False], False),
        ]:
            graph = self.stage(case)
            worker = PathWorker(lambda text: json.dumps(proposal), normalize_sets=True, max_calls=1)
            self.assertEqual(list(graph.evaluate(worker=worker).answer), correct)
            self.assertEqual(worker.stats["normalized"], int(ok))
            self.assertEqual(worker.stats["exact"], int(not ok))

    def test_follow_live_handles_and_share_context_across_bike_steps(self):
        # A scripted protocol exercise, separate from the measured model calls.
        case = self.cases[-1]
        graph = self.stage(case)
        windows = []
        prompts = []
        prefix = "Workspace response (data only) "

        def fits(text):
            facts = json.loads(text.splitlines()[-1])["facts"]
            return len(facts) <= 8 and text.count(prefix) <= 1

        def predict(text):
            prompts.append(text)
            lines = text.splitlines()
            if text.startswith(prefix):
                cmd, data = json.loads(lines[0][len(prefix) :])
                windows.append((cmd, data))
                if "files" in cmd:
                    return json.dumps({"parts": [data["files"][-1]["id"], 0]})
                if "parts" in cmd:
                    item = data["parts"][-1]
                    if item["kind"] == "group":
                        return json.dumps({"parts": [item["id"], 0]})
                    return json.dumps({"read": [item["file"], item["start"]]})
                if "read" in cmd:
                    return json.dumps({"note": data["text"]})
                if "notes" in cmd:
                    return '{"node":[2,0]}'
            elif "Compute step 1 of" in text:
                return '{"files":4}'
            elif "Compute step 2 of" in text:
                return '{"notes":0}'
            sources = json.JSONDecoder().raw_decode(text.split("Start with ", 1)[1])[0]
            facts = json.loads(lines[-1])["facts"]
            return json.dumps(sorted({y for _, x, _, y in facts if x in sources}))

        worker = PathWorker(predict, scope_rows=True, fits=fits, max_calls=12)
        self.assertEqual(list(graph.evaluate(worker=worker).answer), case["steps"][-1])
        self.assertEqual(worker.stats["accepted"], 4)
        self.assertEqual(worker.stats["exact"], 0)
        self.assertEqual(
            [next(iter(c)) for c, _ in windows],
            ["files", "parts", "parts", "read", "note", "notes", "node"],
        )
        self.assertEqual(len(prompts), 11)
        for text in prompts:
            self.assertIn("Workspace replies above provide context", text)
            self.assertIn("instead of an answer", text)
            self.assertIn("Only the assigned batch contributes", text)
            self.assertNotIn("only the evidence below", text)
        tail = windows[3][1]
        self.assertEqual(tail["file"], 5)
        self.assertEqual(tail["text"], json.dumps(case["files"][-1][1])[tail["start"] :])
        self.assertEqual(
            windows[5][1]["notes"], [dict(node=1, text=tail["text"], status="unverified")]
        )
        checked = json.loads(windows[6][1]["text"])
        self.assertEqual(checked["status"], "checked")
        self.assertEqual(checked["result"], case["steps"][0])


class TenCaptures(unittest.TestCase):
    def test_check_every_recorded_trial(self):
        totals = audit_worker_ten.validate()
        self.assertEqual(sum(t["trials"] for arm in totals.values() for t in arm.values()), 110)
        for arm in ("exact", "baseline", "revised", "unscoped"):
            for result in totals[arm].values():
                self.assertEqual(result["correct"], 10)

    def test_format_only_on_recorded_proposals(self):
        # Test individual stopped proposals in isolation. Re-routing an earlier
        # reply can change later prompts, so this is not a live success rate.
        for phase in ("baseline", "revised", "unscoped"):
            path = audit_worker_ten.DEFAULT / f"{phase}.jsonl"
            with path.open(encoding="utf-8") as source:
                for row in map(json.loads, source):
                    for a in row.get("attempts", []):
                        if a["status"] not in ("wrong", "accepted"):
                            continue
                        reply = row["trace"][a["end"] - 1]["response"]
                        raw, expected = json.loads(reply), a["expected"]
                        worker = PathWorker(lambda text, value=reply: value, normalize_sets=True)
                        proposal = worker._ask("Recorded proposal", tuple(expected), a["role"])
                        if sorted(set(raw)) == expected:
                            self.assertEqual(proposal, tuple(expected))
                            state = "accepted" if raw == expected else "normalized"
                        else:
                            self.assertIsNone(proposal)
                            state = "wrong"
                        self.assertEqual(worker.events, [(a["role"], state)])
