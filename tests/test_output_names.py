"""Destination lists are independent of route selection and source references."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from myrmia import Client, Job, allocation, results


class Names(unittest.TestCase):
    def test_lists(self):
        for prompt, expected in [
            (
                "Write report.md and results.csv: a summary and a table.",
                ["report.md", "results.csv"],
            ),
            ("Write the following files: a.txt, b.txt.", ["a.txt", "b.txt"]),
            (
                "Write a summary of notes.md/main.py as out.txt and data.csv.",
                ["out.txt", "data.csv"],
            ),
            ("Write a report as pdf.md.", ["pdf.md"]),
            ("Write a single HTML page that lets users save a.csv and b.csv.", []),
            ("Write answer.md and .env.", ["answer.md", ".env"]),
            ('Write report.md and "my table.csv".', ["report.md", "my table.csv"]),
            ("Write summary.md with a.csv and b.csv as inputs.", ["summary.md"]),
            ("Write a/out.md and b/out.md.", ["a/out.md", "b/out.md"]),
            ("Save foo.md, bar.csv, and baz.json.", ["foo.md", "bar.csv", "baz.json"]),
            ("Write two files: report.md and results.csv.", ["report.md", "results.csv"]),
            ("Write report.v2.md and report.v3.md.", ["report.v2.md", "report.v3.md"]),
            ("Write index.html and review.csv.", ["index.html", "review.csv"]),
            ("Write report.md, review.md, and data.csv.", ["report.md", "review.md", "data.csv"]),
            (
                "Write docs/and/examples.md and then/out.txt.",
                ["docs/and/examples.md", "then/out.txt"],
            ),
            ("Write a.csv and b.csv from c.csv and d.csv.", ["a.csv", "b.csv"]),
            (
                "Write a summary of the input as summary.md and graph.csv.",
                ["summary.md", "graph.csv"],
            ),
            (
                'Write a.md and "research and development.csv".',
                ["a.md", "research and development.csv"],
            ),
            (
                "Write report.md and results.csv using the file named source.csv.",
                ["report.md", "results.csv"],
            ),
            ("Write two files a.md and b.csv.", ["a.md", "b.csv"]),
            ("Write these files: report.md and results.csv.", ["report.md", "results.csv"]),
            ("Write two new files: report.md and results.csv.", ["report.md", "results.csv"]),
            ("Explain how to write report.md, then create results.csv and totals.csv.", []),
            (
                "Write report.md and results.csv using the files named source.csv and info.txt.",
                ["report.md", "results.csv"],
            ),
            ("Write a.md and b.csv. For example, write foo.txt and bar.txt.", ["a.md", "b.csv"]),
            ("Write a single HTML page with buttons to save a.csv and b.csv.", []),
            ("Write a summary of input.csv to foo.md and bar.csv.", ["foo.md", "bar.csv"]),
            ("Write a summary of a.csv and b.csv as a.md and b.md.", ["a.md", "b.md"]),
            ("Write the following files:\na.md, b.csv.", ["a.md", "b.csv"]),
            (
                "Write a summary of a.csv and b.csv to summary.md and data.csv.",
                ["summary.md", "data.csv"],
            ),
            (
                "Write a summary of the file named input.csv as summary.md and data.csv.",
                ["summary.md", "data.csv"],
            ),
            ("Write patch-notes.md and app-config.json.", ["patch-notes.md", "app-config.json"]),
            ("Write a report based on the file named a.csv as x.md and y.csv.", ["x.md", "y.csv"]),
            ("Write a summary of export-data.csv as x.csv and y.md.", ["x.csv", "y.md"]),
            ("Write patch.md and output.csv.", ["patch.md", "output.csv"]),
            (
                'Please create `a/out.md`, "b/out.md" and data.csv.',
                ["a/out.md", "b/out.md", "data.csv"],
            ),
            (
                "Write report.md from src.txt and results.csv from src.txt.",
                ["report.md", "results.csv"],
            ),
            ("Write summary.md from a.csv and b.csv.", ["summary.md"]),
            ("""Write "Bob's report.md" and data.csv.""", ["Bob's report.md", "data.csv"]),
            (
                """Write report.md, results.csv, and "O'Brien export.json".""",
                ["report.md", "results.csv", "O'Brien export.json"],
            ),
            ("Write a summary of a.txt and b.txt.", []),
            ("How do I write foo.md and bar.csv?", []),
            ("How can I create report.md, then write results.csv?", []),
            ("Write instructions on how to create report.md and results.csv.", []),
            ("Use foo.md and bar.csv as sources.", []),
            ("Write the report as report.md using a.csv and b.csv.", ["report.md"]),
            ("Include an export button to save a.csv and b.csv.", []),
        ]:
            with self.subTest(prompt=prompt):
                self.assertEqual(allocation._requirements(prompt, []), (expected, []))

    def test_format_list(self):
        self.assertEqual(
            allocation._requirements("Write a.md, b.csv, and ZIP.", []),
            (["a.md", "b.csv"], ["zip"]),
        )
        for prompt in ("Write a.md, a PDF, and b.csv.", "Write a.md, b.csv, and a PDF."):
            self.assertEqual(allocation._requirements(prompt, []), (["a.md", "b.csv"], ["pdf"]))

    def test_path_collision(self):
        with tempfile.TemporaryDirectory() as root, Client(Path(root) / "state") as client:
            for first, second in [
                ("a.txt", "A.txt"),
                ("a/report.md", "A/data.csv"),
                ("a.txt", "a" * 252 + ".csv"),
                ("é.md", "e\u0301.md"),
                ("a.txt", "a.txt/b.md"),
                ("log.txt", "../escape.csv"),
                ("log.txt", "/escape.csv"),
            ]:
                with (
                    self.subTest(first=first, second=second),
                    self.assertRaisesRegex(ValueError, "project path") as stopped,
                ):
                    client.submit_prompt(f"Write {first} and {second}.", worker="unused")
                sid = stopped.exception.submission_id
                self.assertEqual(
                    [item["target"] for item in results.read(client._store, sid)["items"]],
                    [first, second],
                )
                self.assertFalse(client.trace(sid)["balance"]["dispatched"])

    def test_mixed_obligations(self):
        with tempfile.TemporaryDirectory() as root, Client(Path(root) / "state") as client:
            worker = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
            with self.assertRaises(ValueError) as stopped:
                client.ask(
                    "Modify main.py in place and write report.md and results.csv. Also provide a PDF.",
                    worker=worker,
                    files={"main.py": "code"},
                )
            manifest = results.read(client._store, stopped.exception.submission_id)
            self.assertEqual(
                [i["target"] for i in manifest["items"]],
                ["report.md", "results.csv", "main.py", None],
            )
            self.assertEqual(manifest["items"][-1]["description"], "pdf")

    def test_source_alias(self):
        from myrmia import board

        for path in ("e\u0301.md", "e\u0301.md/x.txt"):
            with self.assertRaisesRegex(ValueError, "distinct"):
                board.output_name(
                    dict(goal="Write é.md.", mode="review"), [dict(id=0, path=path, text=True)]
                )

    def test_invalid_single(self):
        for name in ["C:out.csv", ".hidden.md", "a.csv:stream", "folder/child-1/file.txt"]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                allocation.outputs("Write " + name + ".", [])

    def test_all_surfaces(self):
        with tempfile.TemporaryDirectory() as root, Client(Path(root) / "state") as client:
            worker = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
            goal = "Write a/out.md and b/out.pdf."
            job = Job(goal, worker, "Write b/out.pdf.")
            with patch("myrmia.workers.openai_compat._post_json") as send:
                for submit in (
                    lambda: client.ask(goal, worker=worker),
                    lambda: client.submit_prompt(goal, worker=worker),
                    lambda: client.preview(job),
                    lambda: client.submit(job),
                    lambda: client.draft(goal, worker),
                ):
                    with self.assertRaises(ValueError) as stopped:
                        submit()
                    sid = stopped.exception.submission_id
                    manifest = results.read(client._store, sid)
                    self.assertEqual(client.trace(sid)["result_manifest"], manifest)
                    self.assertEqual(
                        [(x["target"], x["status"]) for x in manifest["items"]],
                        [("a/out.md", "not_started"), ("b/out.pdf", "not_started")],
                    )
                send.assert_not_called()
