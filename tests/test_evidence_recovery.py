"""First outcomes, spare calls and immutable verification on local text submissions."""

import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

from myrmia import Client, documents, review_retry
from tests.test_models import reply

ANSWER = "**Inventory**\nBlue has 15 units."
WRONG = 'PASS "**Blue has 15 units.**"'
PASS = 'PASS "Blue has 15 units."'
ENDPOINT = "http://127.0.0.1:18999/v1"


def response(text):
    return dict(reply(text), model="mock")


class Records(unittest.TestCase):
    def test_full_rows_and_wrapped_amendment(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d) / "stock.tsv", Path(d) / "changes.txt"
            a.write_text("height\tID\twidth\n32\tA-97\t63\n15\tA-971\t80\n")
            b.write_text(
                "Revised Monday\nA-97 has changed.\nReplace width with 72.\n\nA-97A has no update."
            )
            rows = documents.excerpts([b, a], "Find A-97", 350)
            for line in (
                "changes.txt:1 Revised Monday",
                "changes.txt:2 A-97 has changed.",
                "changes.txt:3 Replace width with 72.",
                "stock.tsv:1 height\tID\twidth",
                "stock.tsv:2 32\tA-97\t63",
            ):
                self.assertIn(line, rows)
            self.assertNotIn("A-971", rows)
            self.assertNotIn("A-97A", rows)
            b.write_text("A-97 update. Replace the small shelf. " + "界" * 201)
            rows = documents.excerpts([a, b], "Find A-97 shelf", 220)
            self.assertIn("Partial", rows)
            self.assertNotIn("small shelf", rows)
            self.assertLessEqual(len(rows.encode()), 220)

    def test_fit_and_exact_commands(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.txt"
            p.write_text(
                "A-11 correction. New size is 16.\n\nA-11 update. New size is 12.\n\npython -m foo\n"
            )
            for n in (0, 6, 30, 68, 320):
                rows = documents.excerpts([p], "Find A-11 size", n)
                self.assertLessEqual(len(rows.encode()), n)
            self.assertIn("New size is 12.", rows)
            self.assertIn("New size is 16.", rows)
            self.assertIn(
                "python -m foo", documents.excerpts([p], "exact commands for python A-11", 90)
            )
            (Path(d) / "child-a.txt").write_text("IDs found")
            task = dict(workspace=d, goal="Merge", document=json.dumps(dict(level=1, window=800)))
            self.assertEqual(documents.prompt(task, []), "Merge\n\n<source>\nIDs found\n</source>")


class Review(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.c = Client(tmp.name)
        self.addCleanup(self.c.close)
        self.worker = self.c.add_worker("mock", endpoint=ENDPOINT)
        for stub in (
            patch.object(self.c._store, "transport_slot", return_value=nullcontext()),
            patch(
                "myrmia.documents._get_json",
                return_value=dict(
                    model_alias="mock", default_generation_settings=dict(n_ctx=32768)
                ),
            ),
            patch("myrmia.workers.openai_compat._post_json"),
        ):
            self.post = stub.start()
            self.addCleanup(stub.stop)

    def ask(self, outputs, limit=15, **kw):
        self.post.reset_mock()
        self.post.side_effect = [response(x) if isinstance(x, str) else x for x in outputs]
        run = self.c.submit_prompt(
            "Summarize the inventory.", worker=self.worker, plan=False, max_calls=limit, **kw
        ).wait(5)
        trace = run.submission_trace()
        self.assertEqual(trace["balance"]["discrepancies"], [])
        self.assertEqual(trace["balance"]["held"], 0)
        self.assertEqual(self.post.call_count, trace["balance"]["dispatched"])
        return run, trace

    def test_funded_recheck_and_receipt(self):
        r, t = self.ask([ANSWER, WRONG, PASS], files={"notes.txt": "Blue has 15 units."})
        self.assertEqual(r.status, "completed", t["run"])
        self.assertEqual(r.artifacts()[0].read_bytes(), ANSWER.encode())
        a, b, c = [e["data"] for e in t["events"] if e["kind"] == "send"]
        self.assertEqual(b["balance"]["uncommitted"], 13)
        self.assertEqual(b["role"], c["role"])
        self.assertEqual(c["review_of"], b["call"])
        self.assertEqual(b["payload"]["max_tokens"], c["payload"]["max_tokens"])
        self.assertEqual(
            c["payload"]["messages"][-1]["content"],
            b["payload"]["messages"][-1]["content"] + review_retry.INSTRUCTION,
        )
        self.assertNotIn(WRONG, str(c["payload"]))
        self.assertNotIn("previous approval", str(c["payload"]))
        self.assertEqual(self.c._store.get_receipt(b["role"]["attempt"]), PASS)
        kinds = [e["type"] for e in t["run_events"]]
        self.assertEqual(kinds.count("review_round"), 1)
        self.assertNotIn("tool_round", kinds)
        self.assertEqual(t["balance"]["linked_turns"], 3)

    def test_no_spare_and_wrong_initial_identity(self):
        for verdict, n in [
            (WRONG, 2),
            (dict(reply(WRONG), model="other"), 6),
            (reply(WRONG), 5),
            (WRONG + " commentary", 5),
        ]:
            r, t = self.ask([ANSWER, verdict], n)
            self.assertEqual(self.post.call_count, 2)
            self.assertEqual(r.status, "failed")
            if n == 2:
                self.assertIn("absent from the output", t["run"]["error"])
                self.assertIn("no spare call", str(t["events"]))

    def test_cannot_approve_or_run_tools(self):
        for verdict in [
            WRONG,
            "PASS",
            'PASS "**Inventory**"',
            'PASS "Inventory"',
            'MYRMIA {"list":0}',
            dict(response(PASS), model="other"),
            dict(reply(PASS, "length"), model="mock"),
            TimeoutError("stop"),
        ]:
            with self.subTest(verdict=verdict):
                r, t = self.ask([ANSWER, WRONG, verdict])
                self.assertEqual(self.post.call_count, 3)
                self.assertEqual(r.status, "failed")
                self.assertFalse(r.artifacts())
                self.assertNotIn("workspace", [e["kind"] for e in t["events"]])

    def test_real_failure_does_not_retry_approval(self):
        r, t = self.ask([ANSWER, "FAIL Use the corrected count of 18 units."], 2)
        self.assertFalse(any(e["kind"] == "review_decision" for e in t["events"]))
        self.assertEqual(r.status, "failed")

    def test_tree_repair_keeps_records_despite_lossy_merge(self):
        files = {
            "list.tsv": "height\tID\twidth\tlabel\n15\tBX-40\t20\tBlue vase\n10\tBX-51\t25\tAmber tray\n"
            + ("14\tZ-9\t34\tAnother piece\n" * 530),
            "change.txt": "Width excludes the outer frame.\n\nLate update\nBX-40 correction. Width is now 30, replacing 20.",
        }
        answer = "Blue vase 30\nAmber tray 25"

        def dispatch(url, payload, **kw):
            msg = payload["messages"][-1]["content"]
            if "<source>" in msg:
                return response("No matches in the final section.")
            if "acceptance checker" in msg:
                reviews.append(msg)
                return response(
                    'PASS "Blue vase 30" "Amber tray 25"'
                    if len(reviews) > 1
                    else 'PASS "**Blue vase 30**" "Amber tray 25"'
                )
            writers.append(msg)
            return response(answer)

        writers, reviews = [], []
        self.post.side_effect = dispatch
        r = self.c.submit_prompt(
            "List the titles and widths for BX-40 and BX-51.",
            worker=self.worker,
            files=files,
            plan=False,
        ).wait(8)
        self.assertEqual(r.status, "completed", r.snapshot()["run"])
        self.assertEqual((len(writers), len(reviews)), (1, 2))
        for msg in writers + reviews:
            for part in [
                "height\tID\twidth\tlabel",
                "15\tBX-40\t20\tBlue vase",
                "10\tBX-51\t25\tAmber tray",
                "Width is now 30",
                "Width excludes the outer frame.",
                "Apply explicit corrections",
            ]:
                self.assertIn(part, msg)
        self.assertIn("Combine matches", str(self.post.call_args_list))
        self.assertEqual(r.artifacts()[0].read_bytes(), answer.encode())
        self.assertFalse(r.submission_trace()["balance"]["discrepancies"])

    def test_tight_reader_repair_includes_original_prompt(self):
        from myrmia.workers.openai_compat import _request_bytes

        goal = "Describe the room."
        sent = []

        def dispatch(url, payload, **kw):
            msg = payload["messages"][-1]["content"]
            sent.append(payload)
            if "<source>" in msg:
                return response("a" * 1200 if len(sent) == 1 else "The room is blue.")
            return response('PASS "blue"' if "acceptance checker" in msg else "The room is blue.")

        self.post.side_effect = dispatch
        with patch(
            "myrmia.documents._get_json",
            return_value=dict(model_alias="mock", default_generation_settings=dict(n_ctx=4096)),
        ):
            r = self.c.submit_prompt(
                goal, worker=self.worker, files={"rooms.txt": "A blue room. " * 380}, plan=False
            )
            r.guide("Keep it short.")
            r.wait(7)
        self.assertEqual(r.status, "completed", r.snapshot()["run"])
        self.assertIn("Keep this revision shorter", str(sent[1]))
        for req in sent:
            self.assertIn(goal, req["messages"][-1]["content"])
            self.assertLessEqual(
                _request_bytes(req["messages"], req) + req["max_tokens"] + 144, 4096
            )
        self.assertIn("Keep it short.", str(sent))

    def test_retry_failure_is_not_an_approval(self):
        r, t = self.ask([ANSWER, WRONG, "FAIL Correct the count to 19 units."], 3)
        self.assertEqual(r.status, "failed")
        self.assertEqual(self.post.call_count, 3)
        self.assertFalse(r.artifacts())
        self.assertEqual(t["balance"]["uncommitted"], 0)

    def test_malformed_receipt_roles(self):
        for step in (1, 2):
            replies = [response(x) for x in [ANSWER, WRONG, PASS]]
            replies[step]["choices"][0]["message"]["role"] = "tool"
            r, _ = self.ask(replies)
            self.assertEqual(self.post.call_count, step + 1)
            self.assertEqual(r.status, "failed")

    def test_heading_or_fragment_cannot_satisfy_retry(self):
        for body, verdict, ok in [
            ("Inventory\n=========\nBlue has 15 units.", 'PASS "Inventory"', False),
            ("**Inventory**:\nBlue has 15 units.", 'PASS "Inventory"', False),
            ("| Item | Quantity |\n| --- | --- |\n| Blue | 15 |", 'PASS "Quantity"', False),
            ("Item | Quantity\n:--- | ---:\nBlue | 15", 'PASS "Blue"', True),
            (ANSWER, 'PASS "u"', False),
            ("**Blue has 15 units.**", PASS, True),
            ("Blue has 15 units.", "PASS", False),
        ]:
            r, _ = self.ask([body, 'PASS "Blue has **15** units."', verdict])
            self.assertEqual(r.status == "completed", ok)
            self.assertEqual(self.post.call_count, 3)

    def test_context_cannot_reduce_output_cap(self):
        from myrmia.workers.openai_compat import _request_bytes

        def measure(messages, payload):
            if review_retry.INSTRUCTION in messages[-1]["content"]:
                return 32768 - 144 - 1023
            return _request_bytes(messages, payload)

        with patch("myrmia.workers.openai_compat._request_bytes", side_effect=measure):
            r, t = self.ask([ANSWER, WRONG, PASS])
        self.assertEqual(r.status, "failed")
        self.assertIn("insufficient context", str(t["events"]))
        self.assertEqual(self.post.call_count, 2)

    def test_prior_tree_failure(self):
        reviews = []

        def dispatch(url, payload, **kw):
            msg = payload["messages"][-1]["content"]
            if "<source>" in msg:
                return response("Blue 15 units")
            if "acceptance checker" in msg:
                reviews.append(msg)
                return response(
                    "FAIL State the correct count." if len(reviews) == 1 else 'PASS "**Blue**" "15"'
                )
            return response(ANSWER)

        self.post.side_effect = dispatch
        r = self.c.submit_prompt(
            "Give the color and quantity for BX-40.",
            worker=self.worker,
            files={"stock.txt": "BX-40 Blue 15 units\n" * 501},
            plan=False,
        ).wait(6)
        self.assertEqual(r.status, "failed")
        self.assertEqual(len(reviews), 2)
        self.assertNotIn("review_decision", [x["kind"] for x in r.submission_trace()["events"]])

    def test_stop_or_guidance_before_extra_dispatch(self):
        from myrmia.submission import Submission

        original = Submission.event
        for halt in (True, False):
            self.post.reset_mock()
            self.post.side_effect = [response(ANSWER), response(WRONG)]
            r = self.c.submit_prompt(
                "Summarize inventory.", worker=self.worker, plan=False, max_calls=3
            )

            def decision(session, kind, *args, **kw):
                value = original(session, kind, *args, **kw)
                if kind == "review_decision":
                    if halt:
                        r.halt()
                    else:
                        r.guide("Use the revised totals.")
                return value

            with patch.object(Submission, "event", decision):
                r.wait(4)
                controller = self.c._controller
                with controller._inflight_lock:
                    pending = list(controller._inflight.values())
                for f in pending:
                    f.result(timeout=3)
            self.assertNotEqual(r.status, "completed")
            self.assertFalse(r.artifacts())
            self.assertFalse(
                any(e["data"].get("review_of") for e in r.submission_trace()["events"])
            )

    def test_restart_on_either_side_of_final_receipt(self):
        script = """
from myrmia import Client
from tests.test_models import reply
from unittest.mock import patch
from contextlib import nullcontext
import os,sys
from pathlib import Path
client=Client(sys.argv[1])
w=client.add_worker("mock",endpoint="http://127.0.0.1:18999/v1")
finish=client._controller._finish_check
def interrupt(task,run,attempt,paths,*args,**kw):
    if not task["parent_id"]:
        if sys.argv[2]=="change":
            (Path(client._controller._run_dir(run["id"]))/paths[0]).write_text("Changed Blue 15")
        os._exit(43)
    return finish(task,run,attempt,paths,*args,**kw)
client._controller._finish_check=interrupt
def dispatch(url,payload,**kw):
    msg=payload['messages'][-1]['content']
    if '<source>' in msg: text="Blue 15"
    elif 'Review again from the supplied evidence' in msg:
        if sys.argv[2]=='between':os._exit(42)
        text='PASS "Blue" "15"'
    elif 'acceptance checker' in msg:text='PASS "**Blue**" "15"'
    else:text="Blue 15"
    return dict(reply(text),model="mock")
with patch.object(client._store,"transport_slot",return_value=nullcontext()),patch("myrmia.documents._get_json",return_value=dict(model_alias="mock",default_generation_settings=dict(n_ctx=32768))),patch("myrmia.workers.openai_compat._post_json",side_effect=dispatch):
    client.submit_prompt("Give color and quantity for BX-40.",files={"orders.txt":"BX-40 Blue 15 units\\n"*501},worker=w,plan=False).wait(8)
"""
        for when in ("between", "complete", "change"):
            with self.subTest(when=when), tempfile.TemporaryDirectory() as d:
                result = subprocess.run([sys.executable, "-c", script, d, when], timeout=14)
                self.assertEqual(result.returncode, 42 if when == "between" else 43)
                with Client(d) as c:
                    r = c.run(c.submissions()[0]["run_id"]).wait(5)
                    self.assertEqual(r.status, "completed" if when == "complete" else "failed")
                    self.assertEqual(bool(r.artifacts()), when == "complete")
                    self.assertEqual(r.snapshot()["run"]["calls_made"], 4)
        self.post.assert_not_called()


class SelectionSafety(unittest.TestCase):
    def test_physical_lines_and_distractors(self):
        from myrmia.record_excerpts import identifiers

        self.assertEqual(identifiers("Jan-2025 A-07.1 A-072 A-07z"), {"a-072"})
        with tempfile.TemporaryDirectory() as d:
            a = Path(d) / "orders.csv"
            a.write_text(
                'ID,Notes,Status\nA-07,"No clearance.\nReplaces old hold: now released.",Released\n'
            )
            b = Path(d) / "update.txt"
            b.write_text(
                "A-07 status on 10 Jan\nReplacement: assigned to B-44.\n\nAmendment: A-07 is now assigned to\nsite west\nonly through October."
            )
            text = documents.excerpts([a, b], "Find A-07", 640)
            for item in [
                'Replaces old hold: now released.",Released',
                "Replacement: assigned to B-44.",
                "only through October.",
            ]:
                self.assertIn(item, text)
            text = documents.excerpts([a], "A-07 clearance", 72)
            self.assertNotIn("No clearance.", text)

    def test_overlapping_keys_and_wrapped_qualification(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "cities.tsv"
            p.write_text("ID\tTown\nA-07\tNewport\nA-07.1\tNewbridge")
            q = Path(d) / "rules.txt"
            q.write_text("Update June\nA-07 only valid until\nA-09 arrives on Monday.")
            result = documents.excerpts([p, q], "Find A-07", 400)
            self.assertNotIn("A-07.1", result)
            self.assertIn("Newport", result)
            self.assertIn("A-09 arrives on Monday.", result)

    def test_corrected_column_takes_priority_with_little_room(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d) / "catalog.tsv", Path(d) / "updates.tsv"
            ids = [f"A-{i:02d}" for i in range(1, 17)]
            a.write_text("ID\twidth\tlabel\n" + "\n".join(f"{k}\t420\t{'x' * 70}" for k in ids))
            b.write_text("ID\tCorrected width\n" + "\n".join(f"{k}\t470" for k in ids))
            result = documents.excerpts([a, b], "Width for " + ", ".join(ids), 960)
            self.assertLessEqual(len(result.encode()), 960)
            self.assertIn("Partial", result)
            self.assertIn("Corrected width", result)
            for k in ids:
                self.assertIn(f"{k}\t470", result)

    def test_dated_table_rule_survives_record_selection(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d) / "items.tsv", Path(d) / "rules.tsv"
            a.write_text("ID\tQty\nA-07\t9")
            b.write_text("Effective\tRule\nJan-2025\tDefault minimum quantity is 10 before release")
            result = documents.excerpts(
                [a, b], "Find A-07 and apply the minimum quantity rule before release", 3200
            )
            self.assertIn("minimum quantity is 10", result)
            self.assertIn("A-07\t9", result)

    def test_unmatched_multiline_cell_does_not_lose_qualification(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "goods.csv"
            p.write_text(
                'ID,Status\nG-24,ready\nG-38,"Declared mass is final\nonly when certified."'
            )
            result = documents.excerpts([p], "Find G-24 and declared mass", 800)
            self.assertIn("G-24,ready", result)
            self.assertNotIn("Declared mass is final", result)
            long_cell = 'G-38,"Declared mass is final. Only when certified by ' + "a" * 150 + '."'
            p.write_text("ID,Status\nG-24,ready\n" + long_cell)
            result = documents.excerpts([p], "Find G-24 and declared mass", 800)
            self.assertIn(long_cell, result)
            absent = documents.excerpts([p], "Find G-23 and declared mass", 800)
            self.assertIn(long_cell, absent)
            self.assertNotIn("G-24,ready", absent)

    def test_hash_field_is_not_a_heading_for_another_record(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "goods.csv"
            p.write_text("ID,Status\nG-24,ready\n#G-58,Provisional mass\nG-59,Uncertified mass")
            for key in ("G-24", "G-23"):
                result = documents.excerpts([p], f"Declared mass {key}", 800)
                self.assertIn("goods.csv:4 G-59,Uncertified mass", result.splitlines())
                self.assertIn("goods.csv:3 #G-58,Provisional mass", result.splitlines())

    def test_longer_neighbor_is_not_the_requested_key(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "cities.tsv"
            for neighbor in ("A-07.1", "A-07A", "A-071", "A-07-Q", "XA-07", "X.A-07", "XN-A-07"):
                for extra in ("", "A-07\tNewport\n"):
                    p.write_text(f"ID\tTown\n{neighbor}\tNewbridge\n" + extra)
                    for query in ("Find A-07", "Find town A-07"):
                        with self.subTest(neighbor=neighbor, query=query, extra=extra):
                            result = documents.excerpts([p], query, 400)
                            self.assertNotIn("Newbridge", result)
                            self.assertEqual("Newport" in result, bool(extra))
