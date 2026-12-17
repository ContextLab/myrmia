"""Check the natural needles, score separation and offline lookup paths."""

import re
import tempfile
import unittest
from unittest.mock import patch

from benchmarks.needles import CASES, index, location, score, trial
from examples.books import novels
from myrmia import Client
from myrmia.documents import chapter_ranges
from myrmia.workers import OpenAICompatWorker
from tests.test_models import reply


class Needles(unittest.TestCase):
    def setUp(self):
        # Isolate this legacy unit test from the production study launcher.
        from tests.study_fixtures import archived_functions, NEEDLES

        archived_functions(self, NEEDLES)

    def test_questions_have_independent_evidence_in_the_archive(self):
        corpus = novels(True)
        self.assertEqual(len(corpus), 14)
        chapters = {
            f"{int(name[:2])}.{heading.split()[1]}": text
            for name, book in corpus.items()
            for heading, _, text in chapter_ranges(book)
        }
        self.assertEqual(len(chapters), 341)
        for case in CASES:
            terms = re.findall('"([^"]+)"', case.question)
            self.assertEqual(len(terms), len(case.answers))
            self.assertEqual(len(terms), len(case.citations))
            for term, answer, ref in zip(terms, case.answers, case.citations):
                with self.subTest(term=term):
                    hits = [key for key, text in chapters.items() if term.lower() in text.lower()]
                    self.assertEqual(hits, [ref])
                    self.assertIn(answer.lower(), chapters[ref].lower())

    def test_score_needs_answer_source_and_citation(self):
        case = CASES[-1]
        rows = [
            dict(file="02 book.txt", chapter="Chapter 14", text="silver"),
            dict(file="10 book.txt", chapter="Chapter 18", text="gold"),
        ]
        self.assertEqual(location(rows[0]), "2.14")
        answer = "Silver, gold | 2.14, 10.18"
        self.assertTrue(score(case, answer, rows)["grounded"])
        self.assertFalse(score(case, answer, rows[:1])["grounded"])
        self.assertFalse(score(case, answer, [rows[0], dict(rows[1], text="golden")])["retrieved"])
        self.assertFalse(score(case, answer.replace("10.18", "18.10"), rows)["grounded"])
        self.assertFalse(score(case, answer.replace("gold", "silver"), rows)["grounded"])

    def test_attachment_and_model_lookup_use_the_same_source(self):
        name, text = next(iter(novels().items()))
        text = text[text.index("Chapter 3\n") : text.index("Chapter 4\n")]
        with tempfile.TemporaryDirectory() as folder, Client(folder) as client:
            run = index(client, {name: text})
            digest = run.lookup(kind="summary", scope="collection")[0]["text"]
            self.assertNotIn("Boq", digest)
            model = OpenAICompatWorker("test", model="fixture")
            case = CASES[0]
            for mode, replies in [
                ("agent", ['LOOKUP {"query":"rich Munchkin himself"}', "Boq | 1.3"]),
                ("guided", ["Boq | 1.3"]),
                ("attached", ["Boq"]),
                ("digest", ["Boq | 1.3"]),
            ]:
                with patch(
                    "myrmia.workers.openai_compat._post_json",
                    side_effect=[reply(r) for r in replies],
                ) as post:
                    row, hits = trial(model, run, digest, case.question, mode)
                self.assertEqual(post.call_count, len(replies))
                self.assertEqual(score(case, row["response"], hits)["grounded"], mode != "digest")
                if hits:
                    self.assertLessEqual(len(hits[0]["text"].encode()), 864)
