"""Cross-check the frozen trial without model weights, optional packages or network."""

from collections import Counter
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from benchmarks import complete_hotpot as pilot, hotpot, hotpot_v2 as trial
from benchmarks import hotpot_v2_scoring as scoring, hotpot_v2_audit as audit
from benchmarks.hotpot_v2_runner import execute, initialize, connect, verify_prediction
from myrmia import Client, ledger
from myrmia.delivery import canonical, digest


def question():
    return dict(
        id="q",
        question="Where was she born?",
        answer="Helsinki",
        context=dict(
            title=["Míra", "Marta"],
            sentences=[
                [" The owner was Ada. ", "She was not born in Helsinki.", " An unrelated fact."],
                ["She was born in Helsinki."],
            ],
        ),
        supporting_facts=dict(title=["Míra"], sent_id=[1]),
    )


def result(mode, mapping, status="complete", answer="Helsinki", spans=None):
    return dict(
        mode=mode,
        status=status,
        ends=[a["size"] for a in mapping],
        retrieval={},
        response=answer,
        spans=spans or [],
        calls=1,
        probes=0,
        unknown_usage=0,
        input_tokens=10,
        output_tokens=1,
        seconds=1,
        usd=0,
        scratchpad=0,
        served_requests=0,
        shared_requests=0,
        inquiries=0,
        peak_rss_bytes=9,
    )


class Scoring(unittest.TestCase):
    def setUp(self):
        self.row = question()
        self.mapping = scoring.sidecar(self.row["context"])
        self.ends = [m["size"] for m in self.mapping]
        self.ids = scoring.lookup(self.mapping)

    def test_paused_delivery_is_not_a_prefix(self):
        last = self.ids["A2"]
        begin = last["start"]
        finish = self.mapping[0]["size"]
        item = result("reader", self.mapping, status="paused")
        item.update(
            ends=[finish - begin, 0],
            ranges=[[[begin, finish]], []],
            retrieval={"read": ["A2", "A0"]},
        )
        row = dict(self.row, supporting_facts=dict(title=["Míra"], sent_id=[2]))
        checked = scoring.evaluate(row, item, self.mapping)
        self.assertEqual(checked["delivery_recall"], 1)
        self.assertEqual(checked["retrieval_recall"]["read"], 1)
        self.assertEqual(checked["scores"]["joint_f1"], 0)
        self.assertEqual(scoring.evaluate(self.row, item, self.mapping)["delivery_recall"], 0)
        item["ends"][0] -= 1
        with self.assertRaisesRegex(ValueError, "Unaccounted read interval"):
            scoring.evaluate(row, item, self.mapping)

    def test_pilot_eight_and_unseen_guess(self):
        row = dict(
            id="5ae1408a55429901ffe4ae2a",
            answer="no",
            context=dict(
                title=[
                    "Holland-class submarine",
                    "Holland's Magazine",
                    "Moondance (magazine)",
                    "Begin (video game)",
                ],
                sentences=[["submarine"], ["first"], ["second"], ["a", "b", "unrelated"]],
            ),
            supporting_facts=dict(
                title=["Holland's Magazine", "Moondance (magazine)"], sent_id=[0, 0]
            ),
        )
        mapping = scoring.sidecar(row["context"])
        item = result("reader", mapping, answer="No | A0,D2")
        r = scoring.evaluate(row, item, mapping)
        self.assertEqual((r["scores"]["em"], r["scores"]["joint_f1"]), (1, 0))
        item.update(mode="prefix", response="No | B0,C0", ends=[mapping[0]["size"], 0, 0, 0])
        r = scoring.evaluate(row, item, mapping)
        self.assertEqual(r["scores"]["joint_f1"], 1)
        self.assertEqual(r["unseen"], 2)
        self.assertEqual(r["visible_citation_recall"], 0)
        self.assertTrue(all(not p["visible"] and p["identity_only"] is None for p in r["exhibits"]))

    def test_labels_and_title_and_non_utf8_boundary(self):
        t = self.mapping[0]["title"]
        title = dict(file=0, start=t["start"], end=t["end"])
        whitespace = dict(self.ids["A0"], end=self.ids["A0"]["start"] + 1)
        label = dict(file=0, start=0, end=t["start"])
        malformed = dict(title, end=t["start"] + 2)
        cited = scoring.convert(
            self.mapping, [title, whitespace, label, malformed, None], self.ends
        )
        self.assertEqual(cited["invalid"], 5)
        self.assertEqual(len(set(map(tuple, cited["sources"]))), 5)
        self.assertEqual(cited["exhibits"][0]["identity_only"], "Míra")
        self.assertEqual(cited["exhibits"][0]["cited"], "")
        cross = dict(title, end=self.ids["A1"]["start"] + 2)
        cited = scoring.convert(self.mapping, [cross, self.ids["A0"]], self.ends)
        self.assertEqual(cited["sources"], [["Míra", 0], ["Míra", 1]])
        self.assertEqual(cited["exhibits"][1]["cited"], "Sh")

    def test_omission_and_alternative(self):
        # The benchmark gives full sentence credit even if the quote omits "not".
        start = self.ids["A1"]["start"]
        omitted = dict(self.ids["A1"], start=start + len("She was not "))
        item = result("evidence", self.mapping, spans=[omitted])
        r = scoring.evaluate(self.row, item, self.mapping)
        self.assertEqual(r["scores"]["joint_f1"], 1)
        exhibit = r["exhibits"][0]
        self.assertEqual(exhibit["before"], "She was not ")
        self.assertNotIn("Ada", exhibit["cited"])
        self.assertIn("Ada", exhibit["prior_context"])
        item["spans"] = [self.ids["B0"]]
        other = scoring.evaluate(self.row, item, self.mapping)
        self.assertEqual(other["exhibits"][0]["identity_only"], "Marta")
        self.assertEqual(other["scores"]["joint_f1"], 0)
        self.row["context"]["sentences"][0][1] = "She was born in Helsinki."
        mapping = scoring.sidecar(self.row["context"])
        cited = scoring.convert(
            mapping,
            [scoring.lookup(mapping)[k] for k in ("A1", "B0")],
            [a["size"] for a in mapping],
        )
        self.assertEqual([p["identity_only"] for p in cited["exhibits"]], ["Míra", "Marta"])
        self.assertEqual(len({p["cited"] for p in cited["exhibits"]}), 1)

    def test_annotation_defect_and_missing_file(self):
        row = dict(
            id=trial.DEFECT,
            answer="swingman",
            context=dict(
                title=["Shooting guard", "Jimmy Butler (basketball)"],
                sentences=[["s"] * 7, ["b"] * 5],
            ),
            supporting_facts=dict(
                title=["Shooting guard"] * 2 + ["Jimmy Butler (basketball)"] * 2,
                sent_id=[4, 5, 0, 902],
            ),
        )
        for bad in ("Jimmy Butler (basketball)", "Missing article"):
            row["supporting_facts"]["title"][-1] = bad
            mapping = scoring.sidecar(row["context"])
            item = result("reader", mapping, answer="swingman | A4,A5,B0")
            scored = scoring.evaluate(row, item, mapping)
            self.assertEqual(scored["unavailable"], [[bad, 902]])
            self.assertAlmostEqual(scored["scores"]["sp_f1"], 6 / 7)
            self.assertIsNone(scored["delivery_recall"])
            item["ends"].pop()
            with self.assertRaises(ValueError):
                scoring.evaluate(row, item, mapping)

    def test_completed_scores_unchanged_and_invalid_refs_do_not_erase_em(self):
        for text in ("Helsinki | A1,X4,X4", "yes | A0", "no", "the | A1", "| A1"):
            expect = hotpot.score(
                self.row, **hotpot.parse_answer(hotpot.passages(self.row["context"]), text)
            )
            pred = result("reader", self.mapping, answer=text)
            self.assertEqual(scoring.evaluate(self.row, pred, self.mapping)["scores"], expect)
        for status in ("failed", "paused", "unresolved", "incomplete", "abstained"):
            item = result("reader", self.mapping, status, answer="Helsinki | A1")
            self.assertFalse(any(scoring.evaluate(self.row, item, self.mapping)["scores"].values()))

    def test_paired_gate_is_conjunctive(self):
        arms = {}
        for mode in trial.ARMS:
            item = result(mode, self.mapping, spans=[self.ids["A1"]])
            arms[mode] = scoring.evaluate(self.row, item, self.mapping)
        rows = [dict(id=i, arms=arms) for i in range(8)]
        summary = scoring.report(rows, samples=100)
        self.assertTrue(summary["qa_metric_gate"])
        self.assertFalse(summary["support_gate"])
        self.assertFalse(summary["default_change"])
        arms["matched"] = arms["evidence"]
        self.assertFalse(scoring.report(rows, samples=100)["qa_metric_gate"])


class Panel(unittest.TestCase):
    def test_selection_and_rotation(self):
        rows = [dict(id=str(i)) for i in range(1600)] + [dict(id=trial.DEFECT)]
        ids, excluded, pilot_ids = trial.select(rows, 128, ["1234"])
        self.assertTrue({trial.DEFECT, *pilot_ids, "1234"} <= set(excluded))
        self.assertTrue(set(ids).isdisjoint(excluded))
        self.assertEqual(trial.select(list(reversed(rows)), 128, ["1234"])[0], ids)
        order = trial.schedule(ids, trial.ARMS)
        self.assertEqual(len(set(map(tuple, order))), 640)
        blocks = [[m for _, m in order[i : i + 5]] for i in range(0, 50, 5)]
        for i in range(0, 10, 2):
            self.assertEqual(blocks[i], blocks[i + 1][::-1])
        for col in zip(*blocks):
            self.assertEqual(set(Counter(col).values()), {2})
        with self.assertRaises(ValueError):
            trial.select(rows, 127)
        self.assertEqual(trial.estimate(128, trial.ARMS)["max_calls"], 128 * (3 * 128 + 4))

    def test_no_example_only(self):
        self.assertEqual(trial.runner.goal("reader", "q"), pilot.task("q"))
        self.assertEqual(
            trial.runner.goal("matched", "q"),
            pilot.task("q").replace(" Example: Paris | A0,D2.", ""),
        )
        self.assertNotIn("A0", trial.runner.goal("evidence", "q"))


class Script:
    def __init__(self, ctx, width, key):
        self.epoch = "epoch"
        self.identity = "backend"
        self.key = key
        self.ctx = ctx

    def close(self):
        pass

    def encode(self, text):
        return list(text.encode()[::3])

    def prepare(self, text, limit):
        tokens = self.encode(text)
        if len(tokens) + limit + 8 > self.ctx:
            raise ValueError("Overflow")
        return tokens

    def infer(self, slot, req):
        answer = {
            "probe": "OK",
            "plan": "NONE",
            "control": "Helsinki | A0",
            "read": "NONE",
            "merge": "NONE",
            "write": "NONE",
            "search": "NONE",
            "challenge": "NONE",
            "answer": "Helsinki | A",
            "support": "SUPPORTED",
            "coverage": "MATCH" if "field ::=" in (req.get("grammar") or "") else "YES",
        }[req["role"]]
        tokens = self.prepare(req["text"], req["limit"])
        proof = dict(
            backend=self.identity,
            slot=slot,
            request=digest(canonical(req)),
            observed=digest(canonical(tokens)),
            submitted=digest(canonical(tokens)),
            output=digest(answer.encode()),
            prefill=len(tokens),
            tokens=tokens,
            generated=2,
            epoch=self.epoch,
        )
        proof["mac"] = ledger.tag(self.key, proof)
        return answer, proof


class Journal(unittest.TestCase):
    def setUp(self):
        # Isolate this legacy unit test from the production study launcher.
        from tests.study_fixtures import archived_functions, HOTPOT_V2

        archived_functions(self, HOTPOT_V2)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.path = self.folder / "trial.db"
        self.item = dict(
            id="case",
            question="Where was Mira born?",
            docs=[["A.txt", ["Mira was born in Helsinki."]], ["B.txt", ["Mira owns the photo."]]],
        )
        initialize(self.path, {"version": 2})
        self.client = Client(self.folder / "state", max_workers=1)
        self.client.complete_reader.controller.local_pool.path = self.folder / "mock-pool.lock"
        self.client.complete_reader.native_factory = Script
        self.addCleanup(self.client.close)
        patcher = patch.object(trial.runner, "Worker", Script)
        patcher.start()
        self.addCleanup(patcher.stop)

    def invoke(self, mode="prefix"):
        return execute(
            self.client, self.folder, self.item, mode, 2 if mode in trial.runner.DIRECT else 64, "a"
        )

    def test_crash_after_inference(self):
        with patch.object(trial.runner, "direct_result", side_effect=SystemExit):
            with self.assertRaises(SystemExit):
                self.invoke()
        with patch.object(Script, "infer", side_effect=AssertionError("Reissued")):
            recovered = self.invoke()
            self.assertEqual(recovered, self.invoke())
            self.assertEqual(recovered["response"], "Helsinki | A0")
            self.assertEqual(recovered["calls"], 2)
            self.assertTrue(recovered["recovered"])
        with connect(self.path) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM calls").fetchone()[0], 2)
            db.execute("UPDATE calls SET output='forged' WHERE seq=2")
        with self.assertRaises(ValueError):
            trial.runner.control_calls(self.folder, recovered["id"], 1024)

    def test_cannot_downgrade_completed_control_to_uncertain(self):
        record = self.invoke()
        with connect(self.path) as db:
            db.execute("UPDATE calls SET proof=NULL,output=NULL WHERE seq=2")
            probe = json.loads(db.execute("SELECT proof FROM calls WHERE seq=1").fetchone()[0])
            changed = dict(
                record,
                status="failed",
                response="",
                retrieval={},
                ends=[0, 0],
                unknown_usage=1,
                input_tokens=probe["prefill"],
                output_tokens=probe["generated"],
            )
            db.execute("UPDATE arms SET prediction=?", (canonical(changed).decode(),))
        with self.assertRaisesRegex(ValueError, "dispatch totals"):
            verify_prediction(self.client.complete_reader, self.folder, self.item, changed, 2)
        with self.assertRaisesRegex(ValueError, "committed arm"):
            self.invoke()

    def test_interrupted_arm_cannot_change_reservation_time(self):
        with patch.object(trial.runner, "direct_result", side_effect=SystemExit):
            with self.assertRaises(SystemExit):
                self.invoke()
        with connect(self.path) as db:
            db.execute("UPDATE arms SET start=start-36000")
        with self.assertRaisesRegex(ValueError, "reservation"):
            self.invoke()

    def test_cleared_prediction_cannot_be_resigned(self):
        result = self.invoke()
        with connect(self.path) as db:
            db.execute("UPDATE arms SET prediction=NULL")
        with patch.object(Script, "infer", side_effect=AssertionError("Reissued")):
            self.assertEqual(result, self.invoke())
            with connect(self.path) as db:
                db.execute("UPDATE calls SET proof=NULL,output=NULL WHERE seq=2")
                db.execute("UPDATE arms SET prediction=NULL")
            with self.assertRaisesRegex(ValueError, "dispatch totals"):
                self.invoke()

    def test_unknown_charge(self):
        infer = Script.infer

        def stop(model, slot, req):
            if req["role"] == "control":
                raise KeyboardInterrupt()
            return infer(model, slot, req)

        with patch.object(Script, "infer", stop), self.assertRaises(KeyboardInterrupt):
            self.invoke()
        result = self.invoke()
        self.assertEqual(
            (result["calls"], result["unknown_usage"], result["status"]), (2, 1, "failed")
        )

    def test_probe_without_task_receipt_cannot_authorize_a_panel(self):
        profile = [
            dict(mode=m, probes=1, calls=2, unknown_usage=0, retrieval={"search": []}, seconds=1)
            for m in trial.ARMS + trial.ABLATIONS
        ]
        trial.estimate(128, trial.ARMS, profile=profile)
        for r in profile:
            with self.assertRaisesRegex(ValueError, "Incomplete profile"):
                trial.estimate(
                    128, trial.ARMS, profile=[dict(x, unknown_usage=int(x is r)) for x in profile]
                )

    def test_cost_of_unserved_shared_requests(self):
        infer = Script.infer

        def ask(model, slot, req):
            answer, proof = infer(model, slot, req)
            if req["role"] == "read":
                answer = "ASK Where is Mira?"
                proof.pop("mac")
                proof["output"] = digest(answer.encode())
                proof["mac"] = ledger.tag(model.key, proof)
            return answer, proof

        with patch.object(Script, "infer", ask):
            record = execute(self.client, self.folder, self.item, "evidence", 6, "a")
        self.assertEqual(
            (
                record["scratchpad"],
                record["served_requests"],
                record["shared_requests"],
                record["inquiries"],
            ),
            (2, 0, 1, 0),
        )
        verify_prediction(self.client.complete_reader, self.folder, self.item, record, 6)

    def test_legacy_root_must_be_a_writer(self):
        record = self.invoke("reader")
        reader = self.client.complete_reader
        with reader.connection(record["id"]) as db:
            db.execute("UPDATE run SET root=(SELECT MIN(id) FROM nodes)")
        with self.assertRaisesRegex(ValueError, "Changed writer"):
            verify_prediction(reader, self.folder, self.item, record, 64)

    def test_oversize_full_retained(self):
        self.item["docs"][0][1][0] = "a" * 30000
        result = self.invoke("full")
        self.assertEqual(
            (result["status"], result["calls"], result["error"]), ("failed", 1, "Overflow")
        )

    def test_end_to_end_and_development_ablation(self):
        for mode in (*trial.ARMS, *trial.ABLATIONS):
            result = self.invoke(mode)
            self.assertEqual(
                result["status"], "unresolved" if mode == "no_retrieval" else "complete", result
            )
            self.assertEqual(result["probes"], 1)
            verify_prediction(self.client.complete_reader, self.folder, self.item, result, 64)
        with self.assertRaises(ValueError):
            initialize(self.path, {"version": 3})

    def test_invalid_receipt_is_a_charged_failure(self):
        original = Script.infer

        def invalid(worker, slot, req):
            answer, proof = original(worker, slot, req)
            if req["role"] == "read":
                answer = "NOTE 9999"
                proof["output"] = digest(answer.encode())
                del proof["mac"]
                proof["mac"] = ledger.tag(worker.key, proof)
            return answer, proof

        with patch.object(Script, "infer", invalid):
            result = self.invoke("evidence")
        reader = self.client.complete_reader
        self.assertEqual(result["status"], "paused")
        self.assertIn("Unknown note handle", result["error"])
        self.assertEqual((result["response"], result["calls"], result["unknown_usage"]), ("", 2, 0))
        self.assertEqual(result["output_tokens"], 4)
        self.assertTrue(verify_prediction(reader, self.folder, self.item, result, 64))
        with patch.object(Script, "infer", side_effect=AssertionError("Reissued")):
            self.assertEqual(result, self.invoke("evidence"))
        with reader.connection(result["id"]) as db:
            db.execute("UPDATE ev_turns SET output='NONE' WHERE state='invalid'")
        with self.assertRaisesRegex(ValueError, "partial receipt"):
            verify_prediction(reader, self.folder, self.item, result, 64)

    def test_partial_receipts_and_measurements(self):
        result = execute(self.client, self.folder, self.item, "evidence", 6, "a")
        reader = self.client.complete_reader
        self.assertEqual(result["status"], "paused")
        self.assertTrue(verify_prediction(reader, self.folder, self.item, result, 6))
        for changed in (
            dict(probes=0),
            dict(scratchpad=19),
            dict(calls=2),
            dict(seconds=-1),
            dict(seconds=result["seconds"] + 1),
            dict(peak_rss_bytes=-1),
            dict(peak_rss_bytes=result["peak_rss_bytes"] + 1),
            dict(recovered=True),
        ):
            with self.assertRaises(ValueError):
                verify_prediction(reader, self.folder, self.item, {**result, **changed}, 6)
        with reader.connection(result["id"]) as db:
            db.execute("UPDATE ev_turns SET output='changed' WHERE id=2")
        with self.assertRaisesRegex(ValueError, "partial receipt"):
            verify_prediction(reader, self.folder, self.item, result, 6)

    def test_ablated_answer_requires_seal(self):
        result = self.invoke("no_challenge")
        reader = self.client.complete_reader
        with reader.connection(result["id"]) as db:
            db.execute("UPDATE ev_results SET body='changed'")
        with self.assertRaisesRegex(ValueError, "development outcome"):
            verify_prediction(reader, self.folder, self.item, result, 64)

    def test_profile_replays_each_prediction_before_estimating(self):
        records = [self.invoke(mode) for mode in trial.ARMS + trial.ABLATIONS]
        (self.folder / "inputs.json").write_bytes(canonical([self.item]))
        study = dict(
            kind="development",
            code={},
            backend={},
            cpu_threads=None,
            estimate=dict(common_cap=64),
            modes=list(trial.ARMS + trial.ABLATIONS),
            schedule=[[self.item["id"], r["mode"]] for r in records],
        )
        self.client.close()
        with (
            patch.object(trial, "validate", return_value=study),
            patch.object(trial, "sources", return_value={}),
        ):
            self.assertEqual(trial.verified_profile(self.folder, {}), records)
            with connect(self.path) as db:
                db.execute(
                    "UPDATE arms SET prediction=json_set(prediction,'$.calls',1024) WHERE mode='reader'"
                )
            with self.assertRaisesRegex(ValueError, "dispatch totals"):
                trial.verified_profile(self.folder, {})


class BlindAudit(unittest.TestCase):
    def setUp(self):
        # Isolate this legacy unit test from the production study launcher.
        from tests.study_fixtures import archived_functions, HOTPOT_V2

        archived_functions(self, HOTPOT_V2)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.ids = [f"hidden-{i}" for i in range(64)]
        mapping = scoring.sidecar(question()["context"])
        options = scoring.lookup(mapping)
        # The same article can contribute a misleading negation omission or just an article.
        the = dict(options["A0"], start=options["A0"]["start"] + 1, end=options["A0"]["start"] + 4)
        omitted = dict(options["A1"], start=options["A1"]["start"] + len("She was not "))
        arms = {}
        for mode in trial.ARMS:
            spans = [dict(reader=the, matched=omitted).get(mode, options["B0"])]
            item = result("evidence", mapping, spans=spans)
            item["mode"] = "evidence"
            arm = scoring.evaluate(question(), item, mapping)
            arm["mode"] = mode
            arms[mode] = arm
        prefix = result("prefix", mapping, answer="Helsinki | B0")
        prefix["ends"] = [mapping[0]["size"], 0]
        arms["prefix"] = scoring.evaluate(question(), prefix, mapping)
        self.rows = [
            dict(id=i, question="Where was Marta born?", gold=[["Míra", 1]], arms=arms)
            for i in self.ids
        ]

    def run_audit(self):
        return audit.review(self.rows, self.ids, "secret", self.folder, samples=100)

    def submit(self, role, name, disagree=False):
        form = json.loads((self.folder / (role + ".json")).read_bytes())
        form["reviewer"] = name
        for i, r in enumerate(form["items"]):
            [p] = r["passages"]
            if not p["visible"]:
                verdict = "invalid"
            elif p["cited"] == "The":
                verdict = "insufficient"
            elif "not" in p["before"]:
                verdict = "contradicted"
            else:
                verdict = "supported"
            if disagree and i == 0:
                verdict = "missing" if verdict != "missing" else "invalid"
            r.update(
                verdict=verdict,
                guess="unknown",
                invalid=not p["visible"],
                links=[
                    "Birthplace follows from cited predicate"
                    if verdict == "supported"
                    else "Missing or contradicted birthplace"
                ],
            )
        (self.folder / (role + "-submitted.json")).write_bytes(canonical(form))

    def test_adjudication_and_gates(self):
        self.assertFalse(self.run_audit()["support_gate"])
        first = json.loads((self.folder / "first.json").read_bytes())
        second = json.loads((self.folder / "second.json").read_bytes())
        self.assertEqual(len(first["items"]), 320)
        self.assertNotEqual(first["items"][0]["code"], second["items"][0]["code"])
        for r in first["items"]:
            self.assertTrue({"mode", "qid", "id", "status", "gold", "scores"}.isdisjoint(r))
        self.submit("first", "one")
        self.submit("second", "One")
        with self.assertRaises(ValueError):
            self.run_audit()
        self.submit("second", "two", True)
        self.assertEqual(self.run_audit()["waiting_for"], "third")
        self.assertEqual(len(json.loads((self.folder / "third.json").read_bytes())["items"]), 1)
        self.submit("third", "three")
        summary = self.run_audit()
        self.assertTrue(summary["support_gate"])
        self.assertEqual(summary["agreement"], 319 / 320)
        for m in scoring.GATED:
            self.assertEqual(summary["totals"][m]["supported"], 0)
        self.assertEqual(summary["totals"]["evidence"]["supported"], 64)
        alternate = [
            x
            for x in json.loads((self.folder / "unblinded.json").read_bytes())
            if x["mode"] == "evidence"
        ]
        self.assertTrue(all(r["differs_from_gold"] for r in alternate))

    def test_cannot_resubmit_after_unblinding_or_ignore_invisible_sources(self):
        self.run_audit()
        self.submit("first", "one")
        self.submit("second", "two")
        path = self.folder / "first-submitted.json"
        form = json.loads(path.read_bytes())
        next(x for x in form["items"] if x["verdict"] == "invalid")["invalid"] = False
        path.write_bytes(canonical(form))
        with self.assertRaisesRegex(ValueError, "flagged"):
            self.run_audit()
        self.submit("first", "one")
        self.run_audit()
        self.submit("first", "changed")
        with self.assertRaisesRegex(ValueError, "Changed accepted review"):
            self.run_audit()

    def test_zero_issued_inconclusive(self):
        for row in self.rows:
            row["arms"]["matched"].update(status="unresolved", answer="")
        votes = {
            (i, m): dict(verdict="abstained" if m == "matched" else "supported", invalid=False)
            for i in self.ids
            for m in trial.ARMS
        }
        summary = audit.summarize(dict(zip(self.ids, self.rows)), self.ids, votes, 100)
        self.assertFalse(summary["support_gate"])
        self.assertIsNone(summary["totals"]["matched"]["unsupported_per_issued"])


class ThreadPinning(unittest.TestCase):
    def setUp(self):
        # Isolate this legacy unit test from the production study launcher.
        from tests.study_fixtures import archived_functions, HOTPOT_V2

        archived_functions(self, HOTPOT_V2)

    def test_verify_environment_and_independent_runtime_identity(self):
        import os
        from benchmarks import hotpot_v2_backend as native
        from myrmia.native import LIBRARIES, WEIGHTS
        from myrmia.delivery import Llama

        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(native.threads(), 8)
            os.environ["MYRMIA_CPU_THREADS"] = "0"
            self.assertEqual(native.threads(), 1)
            os.environ["MYRMIA_CPU_THREADS"] = "65"
            with self.assertRaises(ValueError):
                native.threads()
            os.environ["MYRMIA_CPU_THREADS"] = "3"
            self.assertEqual(native.verify_threads(dict(cpu_threads=3)), 3)
            with self.assertRaisesRegex(ValueError, "MYRMIA_CPU_THREADS"):
                trial.score(Path("."), dict(cpu_threads=4))
            identity = digest(canonical([WEIGHTS, LIBRARIES, 1024, 1, 3, "epoch", Llama.template]))
            proof = dict(backend=identity, epoch="epoch", slot=0)
            native.verify_backend(proof, 1024, 3)
            for context, threads in ((8192, 3), (1024, 8)):
                with self.assertRaisesRegex(ValueError, "thread count"):
                    native.verify_backend(proof, context, threads)
