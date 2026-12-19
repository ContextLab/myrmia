"""Offline source access checks through the project planner, writer and reviewer."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from myrmia import Client, project
from tests.test_models import reply


class SourceViews(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name, "project")
        self.folder.mkdir()
        self.client = Client(Path(temp.name, "state"), repair_limit=0)
        self.addCleanup(self.client.close)
        self.worker = self.client.add_worker("mock", endpoint="http://127.0.0.1:18623/v1")
        props = patch(
            "myrmia.documents._get_json",
            return_value=dict(model_alias="mock", default_generation_settings=dict(n_ctx=32768)),
        )
        props.start()
        self.addCleanup(props.stop)
        post = patch("myrmia.workers.openai_compat._post_json")
        self.post = post.start()
        self.addCleanup(post.stop)

    def draft(self, goal, calls=8):
        self.post.return_value = reply(
            json.dumps(dict(title="Read", instructions="Use the source", check="Cite", subtasks=[]))
        )
        self.client.draft(goal, self.worker, project=self.folder, max_calls=calls)
        return self.post.call_args.args[1]["messages"][-1]["content"]

    def solve(self, goal, *turns, calls=3):
        self.post.side_effect = [reply(t) for t in turns]
        return self.client.submit_prompt(
            goal, worker=self.worker, plan=False, project=self.folder, max_calls=calls
        ).wait(5)

    def notebook(self, source="x=215"):
        cell = dict(cell_type="code", outputs=["large" * 5000], source=source)
        (self.folder / "study.ipynb").write_text(json.dumps(dict(cells=[cell])))

    def test_duplicate_basename_priority(self):
        for i in range(70):
            folder = self.folder / f"{i:02}"
            folder.mkdir()
            (folder / "run.py").write_text(f"VALUE_{i}" + "x" * 5000)
        msg = self.draft("Read 69/run.py and explain its code")
        self.assertIn("VALUE_69", msg)
        self.assertNotIn('"cells":true', msg)

    def test_figure_number_and_unreadable_second_pdf(self):
        (self.folder / "a.pdf").write_bytes(b"%PDF-1.7")
        (self.folder / "b.pdf").write_bytes(b"%PDF-1.7")
        layer = "Figure 80: unrelated\n" + "Other text " * 700 + "\nFigure 8: growth."
        with patch("myrmia.source_views.pdf_text", side_effect=[layer, None]):
            msg = self.draft("Read a.pdf and explain Fig. 8")
        self.assertIn("Figure 8: growth", msg)
        with patch("myrmia.source_views.pdf_text", side_effect=[layer, None]):
            with self.assertRaisesRegex(ValueError, "binary"):
                self.solve("Read a.pdf and b.pdf")

    def test_cell_read_reaches_writer_and_reviewer(self):
        self.notebook("x=215\n" * 800 + "print(x)")
        run = self.solve(
            "Read study.ipynb and explain the code",
            'MYRMIA {"read":0,"cells":true,"find":"print(x)"}',
            "Prints 215",
            "PASS",
        )
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.assertEqual(self.post.call_count, 3)
        for call in self.post.call_args_list[1:]:
            self.assertIn("print(x)", str(call.args[1]["messages"]))
        event = next(e for e in run.submission_trace()["events"] if e["kind"] == "source_read")
        self.assertIn("notebook cells", event["data"]["view"])
        review = self.post.call_args.args[1]["messages"][-1]["content"]
        self.assertNotIn('add "cells":true', review)

    def test_notebook_hint_requires_spare_turn(self):
        self.notebook()
        goal = "Read study.ipynb and explain the code"
        self.assertIn('add "cells":true', self.draft(goal))
        self.assertNotIn('add "cells":true', self.draft(goal, 4))
        for calls in (3, 4):
            run = self.solve(goal, 'MYRMIA {"read":0,"cells":true}', "215", "PASS", calls=calls)
            self.assertEqual(run.status, "completed", run.snapshot()["run"])
            writer = self.post.call_args_list[-3].args[1]["messages"][0]["content"]
            self.assertEqual('add "cells":true' in writer, calls > 3)

    def test_cell_offsets_do_not_cover_raw_bytes(self):
        self.notebook("x=215\n" * 800)
        for goal in (
            "Read study.ipynb at byte offset 2100",
            "Read study.ipynb and describe the stored outputs",
            "Read study.ipynb and report its outputs.",
            "Read study.ipynb and report output from cell 1.",
            "Read study.ipynb and report the execution_count of cell 1.",
            "Read study.ipynb and report the metadata for cell 1.",
        ):
            first = self.post.call_count
            run = self.solve(
                goal, 'MYRMIA {"read":0,"cells":true,"offset":2100}', "215", "PASS", calls=4
            )
            self.assertNotIn(
                'add "cells":true',
                self.post.call_args_list[first].args[1]["messages"][0]["content"],
            )
            self.assertEqual(run.status, "failed")
            self.assertFalse(
                any(e["kind"] == "source_read" for e in run.submission_trace()["events"])
            )
            run = self.solve(goal, 'MYRMIA {"read":0,"offset":2100}', "large", "PASS")
            self.assertEqual(run.status, "completed", run.snapshot()["run"])
        # A reviewer's shorter input must retrieve a dropped page in its original view.
        raw = project.range_key({"id": 0})
        cells = project.range_key({"id": 0, "cells": True})
        for a, b in ((raw, cells), (cells, raw)):
            ranges = [(a, 5, 9)]
            self.assertEqual(project.uncovered(ranges, b, 0, 12), ranges)
            self.assertFalse(project.uncovered(ranges, a, 0, 12))

    @patch("myrmia.source_views.pdf_text", return_value="[Page 1]\nStudy result")
    def test_pdf_with_unrelated_binary(self, convert):
        (self.folder / "a.pdf").write_bytes(b"%PDF-1.7")
        (self.folder / "other.png").write_bytes(b"\x00")
        for goal in ("Read a.pdf", "Summarize the attached PDF"):
            run = self.solve(goal, "Study result", "PASS", calls=2)
            self.assertEqual(run.status, "completed", run.snapshot()["run"])
            review = self.post.call_args.args[1]["messages"][-1]["content"]
            self.assertIn("Study result", review)
            self.assertNotIn('"cells":true', review)
        for goal in ("Read a.pdf and other.png", "Read every file", "Describe the image"):
            with self.assertRaisesRegex(ValueError, "binary"):
                self.solve(goal)

    def test_output_format_is_not_a_stored_result(self):
        self.notebook("x=215\n" * 800 + "print(x)")
        run = self.solve(
            "Read study.ipynb and explain the code. Output only a short sentence.",
            'MYRMIA {"read":0,"cells":true,"find":"print(x)"}',
            "It prints 215.",
            "PASS",
        )
        self.assertEqual(run.status, "completed", run.snapshot()["run"])

    def test_review_cannot_silently_drop_supplemental_cells(self):
        self.notebook("x" * 1900 + "SOURCE_SECRET")
        with patch(
            "myrmia.documents._get_json",
            return_value=dict(model_alias="mock", default_generation_settings=dict(n_ctx=12288)),
        ):
            run = self.solve(
                "Read study.ipynb and summarize the code.",
                'MYRMIA {"read":0,"offset":5000}',
                "Length " * 1050,
                "PASS",
                calls=3,
            )
        self.assertEqual(run.status, "failed")
        self.assertTrue(any(e["kind"] == "review_gaps" for e in run.submission_trace()["events"]))

    def test_notebook_discovery_with_other_positional_read(self):
        self.notebook("x=215\n" * 800 + "print(x)")
        (self.folder / "text.txt").write_text("X" * 5000 + "42")
        run = self.solve(
            "Read study.ipynb and explain its code. Read text.txt at byte offset 5000.",
            'MYRMIA {"read":0,"cells":true,"find":"print(x)"}',
            'MYRMIA {"read":1,"offset":5000}',
            "215, 42",
            "PASS",
            calls=4,
        )
        self.assertEqual(run.status, "completed", run.snapshot()["run"])

    def test_sibling_reads_cannot_fund_a_checker(self):
        from myrmia import Job

        for name in "ab":
            (self.folder / f"{name}.txt").write_text("x" * 6000 + name)
        self.post.side_effect = [
            reply(x)
            for x in (
                'MYRMIA {"read":0,"offset":6000}',
                "a",
                "PASS",
                'MYRMIA {"read":1,"offset":6000}',
                "b",
                "PASS",
                "a b",
                "PASS",
            )
        ]
        job = Job(
            "List both words.",
            self.worker,
            "Check both.",
            project=self.folder,
            subtasks=[
                dict(goal=f"Use only {n}.txt. Read byte offset 6000.", check="Check.") for n in "ab"
            ],
            max_calls=8,
        )
        run = self.client.submit(job).wait(6)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.assertIn("Finish now", self.post.call_args_list[1].args[1]["messages"][-1]["content"])
        checker = self.post.call_args_list[2].args[1]["messages"][-1]["content"]
        self.assertIn("No spare calls", checker)
        self.assertNotIn('{"notes":0}', checker)

    def test_new_read_after_a_position_does_not_inherit_it(self):
        self.notebook("x=215\n" * 800 + "print(x)")
        (self.folder / "text.txt").write_text("X" * 5000 + "42")
        for joiner in (" and ", ", then read ", ", read "):
            run = self.solve(
                "Read text.txt at byte offset 5000" + joiner + "study.ipynb.",
                'MYRMIA {"read":1,"offset":5000}',
                'MYRMIA {"read":0,"cells":true,"find":"print(x)"}',
                "215, 42",
                "PASS",
                calls=4,
            )
            self.assertEqual(run.status, "completed", run.snapshot()["run"])

    def test_lists_keep_offsets_with_the_intended_source(self):
        entries = [
            dict(id=i, path=f, text=True, size=9000)
            for i, f in enumerate(["study.ipynb", "text.txt"])
        ]
        for phrase, offsets in [
            ("offset 5000", {5000}),
            ("offsets 5000 and 5100", {5000, 5100}),
            ("offsets 5000, 5100", {5000, 5100}),
        ]:
            for join in (" and ", ", and ", ", "):
                self.assertEqual(
                    project.read_targets(
                        entries, "Read text.txt at byte " + phrase + join + "study.ipynb.", None
                    ),
                    {0: set(), 1: offsets},
                )
            self.assertEqual(
                project.read_targets(
                    entries, "Read study.ipynb and text.txt at byte " + phrase + ".", None
                ),
                {0: offsets, 1: offsets},
            )

    def test_direct_compares_notebook_sources(self):
        from benchmarks.project_comparison import compare_initial_view, direct

        self.notebook()
        goal = "How does study.ipynb calculate its value?"
        self.post.side_effect = [dict(reply(x), model="mock") for x in ("215", "215")]

        def observe():
            direct(self.client, self.worker, goal, self.folder)
            return self.client.trace(self.client.submissions()[0]["id"])

        a, b = observe(), observe()
        self.assertEqual(compare_initial_view(a, b), "same view")
        message = next(e["data"] for e in b["events"] if e["kind"] == "send")["payload"][
            "messages"
        ][-1]
        self.assertIn("x=215", message["content"])
        message["content"] = message["content"].replace("x=215", "x=000")
        self.assertEqual(compare_initial_view(a, b), "unpaired")

    def test_manifest_names_after_position_list(self):
        entries = [
            dict(id=i, path=f, text=True, size=9000)
            for i, f in enumerate(["README", "LICENSE", "folder/data set"])
        ]
        for i, name in enumerate(["LICENSE", "folder/data set"], 1):
            self.assertEqual(
                project.read_targets(
                    entries, "Read README at byte offsets 5000, 5100 and " + name + ".", None
                ),
                {0: {5000, 5100}, i: set()},
            )

        for action in ("read", "consult", "inspect", "summarize", "analyse"):
            self.assertEqual(
                project.read_targets(
                    entries, f"Read README at byte offset 5000, then {action} LICENSE.", None
                ),
                {0: {5000}, 1: set()},
            )
        for join in (
            " and also inspect ",
            ", separately read ",
            " then ",
            " and use attached ",
            ", then finally consult ",
        ):
            self.assertEqual(
                project.read_targets(
                    entries, "Read README at byte offset 5000" + join + "LICENSE.", None
                ),
                {0: {5000}, 1: set()},
            )
        entries.append(dict(id=3, path="2024 report.txt", text=True, size=40))
        for join in (" and then ", " and ", ", and then "):
            self.assertEqual(
                project.read_targets(
                    entries, "Read README at byte offset 5000" + join + "2024 report.txt.", None
                ),
                {0: {5000}, 3: set()},
            )

        for join in (", then ", ", and then ", " and then "):
            self.assertEqual(
                project.read_targets(
                    entries,
                    "Read README at byte offset 5000" + join + "LICENSE at byte offset 6000.",
                    None,
                ),
                {0: {5000}, 1: {6000}},
            )
        self.assertFalse(
            project.requires_notebook_json(["Read README. Return JSON output."], entries, 0)
        )
