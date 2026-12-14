"""Offline tests for the article search, evidence audit and paired replay."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from benchmarks import hotpot, passage
from myrmia import Client, WorkerResult, select_articles

ASSETS = Path(__file__).resolve().parents[1] / "docs/assets"


def example():
    titles = ["Pebble", "Rain", "Frost", "Wind", "Juniper", "Fog", "Ridge", "Bird", "Port", "Lake"]
    sentences = [[f"About {title}."] for title in titles]
    sentences[4] = ["Juniper was written by Rowan.", "Rowan was born in Port."]
    sentences[8] = ["Port is on the coast.", "It is in Westland."]
    return dict(
        id="example",
        question="In which country was the author of Juniper born?",
        context=dict(title=titles, sentences=sentences),
        answer="Westland",
        supporting_facts=dict(title=["Juniper", "Juniper", "Port"], sent_id=[0, 1, 1]),
    )


class Passage(unittest.TestCase):
    def test_public_article_selection(self):
        articles = {
            "Lakes": "The park has several lakes.",
            "Juniper": "Rowan wrote Juniper.",
            "Rowan (author)": "Rowan was born in Port.",
            "Weather": "The sky is clear.",
        }
        question = "Where was the author of Juniper born?"
        self.assertEqual(
            select_articles(question, articles, limit=2), ["Juniper", "Rowan (author)"]
        )
        self.assertEqual(select_articles(question, articles, limit=1), ["Juniper"])
        self.assertEqual(select_articles(question, articles, limit=10), list(articles))
        self.assertEqual(select_articles(question, {}), [])
        for limit in (True, 0, 2.5):
            with self.assertRaises(ValueError):
                select_articles(question, articles, limit=limit)
        for malformed in ({"": "text"}, {"title": []}, ["titles"]):
            with self.assertRaises(ValueError):
                select_articles(question, malformed)

    def test_index_preserves_cross_partition_links_and_source_order(self):
        row = example()
        docs = passage.index(row["context"], 0, 10)
        selected = passage.choose(row["question"], docs)
        self.assertEqual(len(selected), 3)
        self.assertTrue({"E", "I"}.issubset(selected))
        self.assertEqual(
            passage.choose(row["question"], dict(reversed(list(docs.items())))), selected
        )
        with tempfile.TemporaryDirectory() as state, Client(state) as client:
            self.assertEqual(passage.retrieve(client, row["question"], row["context"]), selected)
        visible = passage.evidence(row["context"], selected)
        self.assertEqual(visible["I1"], ("Port", 1, "It is in Westland."))

    def test_exact_original_prompt_and_matched_control(self):
        row = example()
        model = Mock()
        model.run.return_value = WorkerResult(ok=True, content="missing")
        hotpot.predict(None, model, row["question"], row["context"], "direct")
        all_lines = hotpot.passages(row["context"])
        self.assertEqual(
            model.run.call_args.args[0].prompt, passage.prompt(row["question"], all_lines)
        )
        passage.predict(None, model, row["question"], row["context"], "all")
        self.assertEqual(
            model.run.call_args.args[0].prompt, passage.linked_prompt(row["question"], all_lines)
        )

    def test_offline_rescore_cannot_reward_unseen_ids(self):
        row = example()
        model = Mock()
        model.run.return_value = WorkerResult(
            ok=True,
            content="Evidence [Z1,E0].\nAnswer: Westland",
            usage={"total_tokens": 30, "prompt_tokens": 21, "completion_tokens": 9},
        )
        with tempfile.TemporaryDirectory() as state, Client(state) as client:
            record = passage.predict(client, model, row["question"], row["context"], "linked")
        record.update(
            id=row["id"],
            model=passage.scale.SMALL,
            digest=passage.scale.WEIGHTS[passage.scale.SMALL],
        )
        hidden = next(k for k in "ABCDEFGHIJ" if k not in record["selected"])
        row["supporting_facts"] = dict(
            title=[row["context"]["title"][ord(hidden) - 65]], sent_id=[0]
        )
        record["text"] = f"Evidence [{hidden}0].\nAnswer: Westland"
        result = passage.score(row, record, "linked")
        self.assertEqual(result["scores"]["joint_em"], 1)
        self.assertEqual(result["audit"]["strict_joint_em"], 0)
        self.assertEqual(result["audit"]["unseen"], 1)
        for changes in (
            dict(digest="wrong"),
            dict(selected=["B"]),
            dict(sha256="bad"),
            dict(seconds=-1),
            dict(usage=dict(record["usage"], total_tokens=1)),
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                passage.score(row, dict(record, **changes), "linked")
        failed = dict(record, error="length", usage={})
        self.assertEqual(passage.score(row, failed, "linked")["scores"]["em"], 0)
        retry = dict(
            record,
            sha256=passage.hashlib.sha256(
                passage.revision_prompt(
                    row["question"], passage.evidence(row["context"], record["selected"]), ""
                ).encode()
            ).hexdigest(),
        )
        result = passage.score(row, retry, "revision", failed)
        self.assertEqual(result["calls"], [failed, retry])
        self.assertEqual(result["seconds"], record["seconds"] * 2)
        with self.assertRaises(ValueError):
            passage.score(row, retry, "revision", record)

    def test_grouped_sources_and_ambiguous_answers(self):
        lines = hotpot.passages(example()["context"])
        self.assertEqual(
            passage.parse(lines, "Evidence [E0, E1] [I1].\nAnswer: Westland", "linked"),
            {"answer": "Westland", "sources": [["Juniper", 0], ["Juniper", 1], ["Port", 1]]},
        )
        for response in ["unknown", "Answer: Westland\nAnswer: unknown"]:
            self.assertEqual(passage.parse(lines, response, "linked")["answer"], "")

    def test_published_rows_pair_with_every_direct_answer(self):
        def read(name):
            return list(map(json.loads, (ASSETS / name).read_text().splitlines()))

        baseline = read("hotpot-llama3.jsonl")
        ids = [r["id"] for r in baseline if r["mode"] == "direct"]
        self.assertEqual(len(set(ids)), 64)
        for mode, filename in passage.MODES.items():
            records = read(filename)
            self.assertEqual([r["id"] for r in records], ids)
            for r in records:
                self.assertEqual(len(set(r["selected"])), 10 if mode == "all" else 3)
                self.assertEqual(r["digest"], passage.scale.WEIGHTS[passage.scale.SMALL])
                self.assertEqual(len(r["sha256"]), 64)
