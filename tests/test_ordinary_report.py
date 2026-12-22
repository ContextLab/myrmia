"""Public evidence checks with no archive, model, or network dependency."""

import json
import unittest

from benchmarks.ordinary_report import STUDY, OPERATORS, load
from myrmia.documents import quote_error


class OrdinaryReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = load(STUDY / "transcripts.json")["results"]
        cls.cases = load(STUDY / "cases.json")

    def test_public_scope(self):
        self.assertEqual(len(self.records), 6)
        for who in OPERATORS:
            for n, case in enumerate(self.cases, 1):
                obs = self.records[who + str(n)]
                self.assertEqual(obs["prompt"], case["prompt"])
                self.assertIsNone(obs["publication"])
                self.assertEqual(len(obs["calls"]), [2, 3, 0][n - 1])
                self.assertEqual(obs["ledger"]["dispatched"], len(obs["calls"]))
                self.assertEqual(obs["ledger"]["uncommitted"], [14, 13, None][n - 1])
                self.assertFalse(obs["ledger"]["discrepancies"])
                self.assertEqual(obs["commands"][-1]["exit"], [1, 0, 1][n - 1])
                for call in obs["calls"]:
                    self.assertEqual(call["identity"], "match")
                    self.assertEqual(call["request"]["model"], call["model"])
                    self.assertEqual(call["model"], "qwen4:35b-a3b-dflash2-nvfp4")
                    self.assertGreater(call["service_s"], 0)
                    user = "\n".join(
                        m["content"] for m in call["request"]["messages"] if m["role"] == "user"
                    )
                    self.assertIn(case["prompt"], user)
                    for raw in case["files"].values():
                        self.assertIn(json.dumps(raw), user)
                if n == 3:
                    self.assertIn("menu.txt", obs["stopped"])
                    self.assertIsNone(obs["ledger"]["ceiling"])
                    continue
                proposal = json.loads(obs["calls"][0]["response"])
                assignment = obs["assignment"][0]["fields"]
                self.assertEqual(assignment["title"], proposal["title"])
                self.assertTrue(proposal["instructions"])
                self.assertEqual(assignment["instructions"], "")
                self.assertEqual(assignment["check"], case["prompt"])
                if n == 1:
                    self.assertIn("Decision required", obs["stopped"])

    def test_reproduce_two_review_stops(self):
        for who in OPERATORS:
            result = self.records[who + "2"]
            _, write, check = result["calls"]
            body, verdict = write["response"], check["response"]
            self.assertIn("## shopping.txt\n" + body, check["request"]["messages"][0]["content"])
            self.assertEqual(quote_error(verdict, body, minimum=1), result["stopped"])
            if who == "maintainer":
                with self.assertRaises(json.JSONDecodeError):
                    json.loads(verdict[5:])
            else:
                self.assertEqual(json.loads(verdict[5:]), "## shopping.txt\n" + body)
                self.assertIn("excerpt", result["commands"][0]["scope"])

    def test_no_private_paths(self):
        text = (STUDY / "transcripts.json").read_text()
        for value in ("/private/", "/Users/", "/var/", "0x", 'environment\\"'):
            self.assertNotIn(value, text)
