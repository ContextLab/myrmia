"""The published benchmark pilot can be exercised without any model or dataset."""

import json
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from benchmarks import complete_hotpot as run
from benchmarks import hotpot_report
from benchmarks import score_complete_hotpot as replay
from myrmia import Client
from myrmia.delivery import canonical, digest, Llama


class Fake:
    before, after, template = Llama.before, Llama.after, Llama.template

    def __init__(self, cfg):
        self.cfg = cfg
        cfg["identity"] = "fixture"
        self.calls = []

    def count(self, text):
        return (len(text.encode()) + 2) // 3

    def check(self):
        pass

    def prepare(self, prompt, limit):
        n = self.count(prompt) + 10
        if n + limit + 8 > self.cfg["context"]:
            raise ValueError("overflow")
        return dict(prompt=[0] * n, limit=limit)

    def infer(self, prompt, req):
        self.calls.append(prompt)
        return "harbor | A0,J0", dict(
            model=run.MODEL,
            backend="fixture",
            template=self.template,
            request=digest(canonical(req)),
            prompt=digest(prompt.encode()),
            echo=digest((self.before + prompt + self.after).encode()),
            prefill=len(req["prompt"]),
            generated=6,
        )


class PairedPilot(unittest.TestCase):
    def setUp(self):
        # Isolate this legacy unit test from the production study launcher.
        from tests.study_fixtures import archived_functions, COMPLETE_HOTPOT

        archived_functions(self, COMPLETE_HOTPOT)

    def test_three_arms_replay_without_gold_or_excerpt_leakage(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            dataset = folder / "sample.jsonl"
            context = dict(
                title=[f"Title {i}" for i in range(10)],
                sentences=[[f"  First {i} – Ω.\r\n", " More information." * 12] for i in range(10)],
            )
            row = dict(
                id="q",
                type="bridge",
                question="Where was the artist?",
                context=context,
                answer="SECRET_KEY",
                supporting_facts=dict(title=["Title 0", "Title 9"], sent_id=[0, 0]),
            )
            dataset.write_text(json.dumps(row) + "\n")
            docs = list(run.documents(context))
            self.assertEqual(docs[0][1][1], "[A0]   First 0 – Ω.\r\n\n")
            body = "".join(line for _, lines in docs for line in lines).encode()
            records = []
            models = []
            with Client(folder / "state", max_workers=1) as c, redirect_stdout(StringIO()):
                worker = c.add_worker(run.MODEL, endpoint="http://localhost:18555/v1")

                def factory(cfg):
                    m = Fake(cfg)
                    models.append(m)
                    return m

                c.complete_reader.engine = factory
                for mode in run.MODES:
                    if mode == "reader":
                        result = run.hierarchy(c.complete_reader, worker, row["question"], docs)
                    else:
                        m = factory(dict(context=run.WINDOW if mode == "prefix" else run.LARGE))
                        result = run.direct(m, row["question"], docs, mode)
                    records.append(
                        dict(
                            qid="q",
                            mode=mode,
                            seconds=1,
                            documents=10,
                            total_bytes=len(body),
                            input_sha256=digest(body),
                            **result,
                        )
                    )
            self.assertTrue(all("SECRET_KEY" not in prompt for m in models for prompt in m.calls))
            self.assertLess(records[1]["bytes"], len(body))
            self.assertEqual(records[2]["bytes"], len(body))
            self.assertEqual(records[0]["bytes"], len(body))
            self.assertEqual(records[0]["levels"], [1, 2, 3])
            with patch.object(run, "SKIP", 0):
                manifest = dict(run.metadata(dataset, [row]), backend="fixture")
                (folder / "manifest.json").write_text(json.dumps(manifest))

                def evaluate():
                    (folder / "predictions.jsonl").write_text(
                        "".join(json.dumps(r) + "\n" for r in records)
                    )
                    return replay.report(dataset, folder)

                results = evaluate()
                self.assertEqual(results["totals"]["reader"]["sp_f1"], 1)
                self.assertEqual(results["totals"]["reader"]["joint_f1"], 0)
                self.assertEqual(results["totals"]["reader"]["calls"], 21)
                output = folder / "pilot.html"
                hotpot_report.render(dataset, [folder], output)
                payload = output.read_text().split("const data=", 1)[1].split(";\nconst byId", 1)[0]
                first = json.loads(payload)["panels"][0]["items"][0]
                self.assertTrue(first["cross_root"])
                self.assertEqual(first["nodes"][-1]["role"], "write")
                self.assertEqual(len(first["nodes"]), 21)
                (folder / "usage.json").write_text("[]")
                with self.assertRaisesRegex(ValueError, "Incomplete server log"):
                    hotpot_report.render(dataset, [folder], output)
                records[2]["proof"]["echo"] = "wrong"
                with self.assertRaisesRegex(ValueError, "receipt mismatch"):
                    evaluate()
                records.pop()
                with self.assertRaisesRegex(ValueError, "per question"):
                    evaluate()

    def test_failures_are_kept_and_receive_zero(self):
        context = dict(title=["A"], sentences=[["fact"]])
        row = dict(
            context=context,
            answer="the",
            question="Q",
            supporting_facts=dict(title=["A"], sent_id=[0]),
        )
        raw = "".join(next(run.documents(context))[1]).encode()
        result = replay.evaluate(
            row,
            dict(
                mode="full",
                status="failed",
                response="",
                documents=1,
                total_bytes=len(raw),
                input_sha256=digest(raw),
            ),
            None,
            None,
        )
        self.assertEqual(sum(result["scores"].values()), 0)

    def test_pairing_and_uncertainty(self):
        self.assertEqual(replay.pairs([0] * 4, samples=200)["paired_p"], 1)
        out = replay.pairs([1] * 5 + [0], samples=200)
        self.assertEqual(out["paired_p"], 2 / 32)
        self.assertEqual((out["wins"], out["ties"], out["losses"]), (5, 1, 0))
        rows = [dict(id="q")]
        panel = [dict(qid="q", mode=m) for m in run.MODES]
        with self.assertRaises(ValueError):
            replay.panel(rows, panel + [panel[0]])
        with self.assertRaises(ValueError):
            replay.panel(rows, panel[:-1])
