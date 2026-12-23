"""Unrelated transport doubles through ordinary submission and independent recovery."""

from unittest import TestCase
from unittest.mock import patch

from benchmarks import reopened_trial as study
from tests import test_route_trial as route
from tests.test_models import reply
from tests.test_ollama_review import response, PRIVATE


class Trial(TestCase):
    def setUp(self):
        self.session = route.Offline()
        self.addCleanup(self.session.doCleanups)
        self.session.setUp()

    def observe(self, arm, seq, files=None):
        case = dict(
            id="r1",
            prompt="Write hours.txt with the flower stall hours from 10 to noon.",
            expected=["hours.txt"],
            checks=["Hidden key"],
            files=files or {},
        )
        calls = [self.session.draft("hours.txt"), *seq]
        for item in calls:
            item["choices"][0]["message"]["role"] = "assistant"
            item["model"] = study.trial.MODEL
            item.setdefault("usage", dict(prompt_tokens=20, completion_tokens=10, total_tokens=30))
        self.session.post.side_effect = calls
        data = study.observe(self.session.root, case, "r1" + arm)
        self.assertNotIn(PRIVATE, str(data))
        self.assertNotIn("Hidden key", str(data))
        self.assertEqual(self.session.post.call_count, len(calls))
        self.assertEqual(study.verify_case(case, data, arm), len(calls))
        return case, data

    def test_medium_repair(self):
        c, d = self.observe(
            "B",
            [
                reply("Closed."),
                response("FAIL Give opening hours."),
                reply("Open ten to noon."),
                response('PASS "Open ten to noon."'),
            ],
            {"a.txt": "Opens at ten.", "b.txt": "Closes noon."},
        )
        self.assertEqual(len(study.medium(d)), 2)
        self.assertEqual(d["files"], {"hours.txt": "Open ten to noon."})
        self.assertEqual(len(d["drafts"]), 2)
        self.assertEqual(len(study.draft_items([c], {"r1A": d, "r1B": d})), 2)
        with patch.dict(d["drafts"], {next(iter(d["drafts"])): "Closed"}):
            with self.assertRaises(AssertionError):
                study.verify_case(c, d, "B")
        with patch.dict(study.rows(d["trace"], "receive")[-1], separate_reasoning=False):
            with self.assertRaises(AssertionError):
                study.verify_case(c, d, "B")
        s = study.rows(d["trace"], "single_dispatch")[0]
        with patch.dict(s, digest="changed"):
            with self.assertRaises(AssertionError):
                study.verify_case(c, d, "B")
        for f in ("reopened-trace.json", "process-trace.json"):
            path = self.session.root / f
            raw = path.read_bytes()
            path.write_text("{}")
            with self.assertRaises(AssertionError):
                study.check_recovery(self.session.root)
            path.write_bytes(raw)
        next((self.session.root / "initial").rglob("hours.txt")).unlink()
        with self.assertRaises(AssertionError):
            study.check_recovery(self.session.root)

    def test_ordinary(self):
        c, d = self.observe("A", [reply("Open ten to noon."), reply("PASS")])
        self.assertEqual(study.medium(d), [])
        message = study.rows(d["trace"], "send")[-1]["payload"]["messages"][0]
        with patch.dict(
            message, content=message["content"].replace("Open ten to noon.", "Closed.")
        ):
            with self.assertRaises(AssertionError):
                study.verify_case(c, d, "A")
        self.assertEqual(d["files"], {"hours.txt": "Open ten to noon."})
        with self.assertRaises(ValueError):
            study.verify_case(c, d, "B")

    def test_precedence(self):
        fake = [dict(id=f"r{i}") for i in study.ORDER]
        first = list(study.schedule(fake))[::2]
        for group in (range(1, 7), range(7, 13), range(1, 13, 2), range(2, 13, 2)):
            self.assertEqual(sum(f"r{i}A" in first for i in group), 3)

    def test_rejected_medium(self):
        _, d = self.observe("B", [reply("Open ten to noon."), response("PASS")])
        self.assertFalse(d["files"])
        self.assertEqual(len(study.medium(d)), 1)
        self.assertEqual(len(study.rows(d["trace"], "malformed")), 1)
        c = dict(prompt="Write hours.", expected=["hours.txt"], id="r1", checks=["Hours"])
        self.assertNotIn("medium", str(study.packet(c, d, "blind")))

    def test_comparison(self):
        cases = [dict(id=f"r{i}", expected=["hours.txt"]) for i in range(1, 13)]
        scores = {
            k: dict(
                passed=False,
                medium=[],
                initial=["hours.txt"],
                published=False,
                unexpected={},
                rejected=[],
            )
            for k in study.schedule(cases)
        }
        for key in ("r1B", "r7B"):
            scores[key].update(passed=True, published=True, medium=["call"])
        self.assertTrue(study.compare(cases, scores)["promising"])
        with self.assertRaises(AssertionError):
            partial = [cases[0], cases[6]]
            study.compare(partial, {k: scores[k] for k in study.schedule(partial)})
        for key, change in [
            ("r1B", dict(medium=[])),
            ("r4B", dict(published=True)),
            ("r3A", dict(passed=True)),
            ("r9B", dict(unexpected={"written": ["wrong.txt"]})),
        ]:
            with patch.dict(scores[key], change):
                self.assertFalse(study.compare(cases, scores)["promising"])
        for key in ("r1A", "r7A"):
            scores[key]["initial"] = []
        self.assertFalse(study.compare(cases, scores)["promising"])

    def test_read_before_verdict(self):
        _, d = self.observe(
            "B",
            [
                reply("Open ten to noon."),
                response('MYRMIA {"read":0,"offset":0}'),
                response('PASS "Open ten to noon."'),
            ],
            {"a.txt": "Open ten", "b.txt": "Close noon"},
        )
        self.assertEqual(len(study.medium(d)), 2)
        self.assertEqual(len(study.rows(d["trace"], "single_review")), 1)
        self.assertEqual(d["files"], {"hours.txt": "Open ten to noon."})
