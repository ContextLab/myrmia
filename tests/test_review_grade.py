from unittest import TestCase

from benchmarks.long_papers.review_grade import evaluate, expected


def vote(decision, *, fix=False, proof=False, wrong=False):
    return {
        "decision": decision,
        "fix": fix,
        "proof": proof,
        "unsupported": ["false"] if wrong else [],
        "reason": "observation",
        "criticisms": ["incorrect number"] if fix else [],
        "quotes": ["exact"] if proof else [],
    }


class Grade(TestCase):
    def test_intersection(self):
        correct = vote("reject", fix=True)
        approval = vote("approve", proof=True)
        wrong = vote("reject", fix=True, wrong=True)
        self.assertTrue(evaluate("FAIL", "FAIL", [correct] * 3)["justified"])
        for verdict in ("NO VERDICT", "flagged", "PASS"):
            self.assertFalse(evaluate(verdict, "FAIL", [correct] * 3)["justified"])
        self.assertFalse(evaluate("FAIL", "FAIL", [wrong] * 3)["justified"])
        self.assertFalse(evaluate("FAIL", "FAIL", [correct, approval, wrong])["justified"])
        self.assertTrue(evaluate("FAIL", "FAIL", [correct, approval, wrong])["approval_concern"])
        self.assertTrue(evaluate("PASS", "PASS", [approval] * 3)["justified"])
        self.assertFalse(evaluate("PASS", "PASS", [vote("approve")] * 3)["justified"])
        self.assertTrue(evaluate("PASS", "uncertain", [approval] * 3)["approval_concern"])

    def test_visibility(self):
        good = {"format": True, "supported": True, "visible": "pass"}
        self.assertEqual(expected([good, good]), "PASS")
        for k, v in (("supported", False), ("visible", "uncertain")):
            self.assertEqual(expected([good, good, {**good, k: v}]), "uncertain")
        self.assertEqual(expected([{**good, "format": False, "visible": "uncertain"}]), "FAIL")
        self.assertEqual(expected("bad"), "FAIL")

    def test_tool_and_incomplete_approval(self):
        from benchmarks.long_papers.review_grade import grade_reply

        item = {"labels": "good", "task": {}, "body": "a b", "command": True, "optional": 2}
        reply = {"record": {"content": 'PASS "a" "b"'}}
        for tool, verdict in [(False, "flagged"), (True, "PASS")]:
            graded = grade_reply(
                item, reply, {"verdict": verdict, "tool": tool}, [vote("approve", proof=True)] * 3
            )
            self.assertTrue(graded["approval_concern"])
            self.assertFalse(graded["justified"])
            self.assertFalse(graded["parsed"])

    def test_unclosed(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from benchmarks.long_papers.review_grade import stopped_usage

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "first"
            path.mkdir()
            stop = {"case": "first", "captures": {}}
            self.assertEqual(stopped_usage(root, stop)["dispatch"], "unclaimed")
            (path / "claim.json").touch()
            self.assertEqual(stopped_usage(root, stop)["dispatch"], "unknown")
            self.assertIsNone(stopped_usage(root, stop)["usd"])
            (path / "capture.json").write_text(
                '{"record":{"usage":{"prompt_tokens":60,"completion_tokens":10,"reasoning_tokens":1,"prompt_tokens_details":{"cached_tokens":5}}},"seconds":5}'
            )
            self.assertEqual(stopped_usage(root, stop)["generated"], 10)
            self.assertEqual(stopped_usage(root, stop)["cached"], 5)
            self.assertEqual(stopped_usage(root, stop)["reasoning"], 1)
            self.assertEqual(stopped_usage(root, stop)["usd"], 0)
