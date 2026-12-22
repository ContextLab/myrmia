"""Use only public development cases and synthetic replies."""

import json
from pathlib import Path
import unittest

from benchmarks import directions as study
from myrmia import allocation


class Directions(unittest.TestCase):
    def test_development(self):
        root = Path(__file__).resolve().parents[1] / study.intent.ROOT
        from unittest.mock import patch

        with patch.object(study.intent, "ROOT", root):
            rows = study.intent.development()
        old = json.loads((root / "baseline-e5b2a02.json").read_bytes())
        new = [study.intent.current(r["goal"], r["inputs"]) for r in rows]
        for row, a, b in zip(rows, old, new, strict=True):
            self.assertLessEqual(set(a), set(b))
            self.assertLessEqual(set(b), set(row["outputs"]))
        self.assertGreaterEqual(sum(b == r["outputs"] for b, r in zip(new[:36], rows[:36])), 26)
        self.assertEqual(new[36:], [r["outputs"] for r in rows[36:]])

    def test_scoring(self):
        rows = [dict(outputs=["a", "b"])] * 4
        result = study.summarize(
            rows, [(["a"], 1)] * 4, [([], 2), (["b", "a"], 2), (["a", "c"], 2), (["a", "b"], 2)]
        )
        self.assertFalse(result["preserved"])
        self.assertEqual(result["methods"]["candidate"]["extras"], 1)
        self.assertEqual(result["methods"]["candidate"]["missing"], 3)
        self.assertEqual(result["methods"]["candidate"]["outcomes"]["order"], 1)
        self.assertEqual(result["paired"]["wins"], 1)
        self.assertEqual(result["rows"][0]["lost"], ["a"])
        self.assertFalse(study.passed({}))

    def test_explicit(self):
        for prompt, expected in [
            (
                'Write two files. In "a and b/A file.md", list tasks. In done.csv, show counts.',
                ["a and b/A file.md", "done.csv"],
            ),
            ("Write a.md. In the second file named b.txt, give the total.", ["a.md", "b.txt"]),
            (
                "Save two files. In one.txt, list actions. In two.txt, write decisions. In one.txt, record dates.",
                ["one.txt", "two.txt"],
            ),
            ("The output file must be named notes.txt.", ["notes.txt"]),
            ("Extract the dates into dates.tsv.", ["dates.tsv"]),
            ("Put the dates into out.csv.", ["out.csv"]),
            ("Draft a note in a.md and a copy to b.md and c.md.", ["a.md", "b.md", "c.md"]),
            ("Read both files and put the dates into out.csv.", ["out.csv"]),
            ("Draft a short note in status.md from log.txt.", ["status.md"]),
            ("Put a checklist in list.txt.", ["list.txt"]),
            ("Draft a summary in report.md comparing foo.md and bar.md.", ["report.md"]),
            ("Draft a summary in report.md summarizing a.md and b.md.", ["report.md"]),
            ("Write a summary in report.md with a table as table.csv.", ["report.md", "table.csv"]),
            (
                "Write a summary in report.md from input.txt and a separate file named out.md with the total only.",
                ["report.md", "out.md"],
            ),
            (
                "Write a summary in report.md from the input files data.csv and costs.csv, plus a separate file named out.md.",
                ["report.md", "out.md"],
            ),
            (
                "Write a summary in main.md with copies to foo.md and bar.md.",
                ["main.md", "foo.md", "bar.md"],
            ),
            (
                "Write a summary in main.md with a PDF copy named report.pdf.",
                ["main.md", "report.pdf"],
            ),
            (
                "Write a summary in main.md with an HTML version named view.html.",
                ["main.md", "view.html"],
            ),
            (
                "Draft a summary in report.md using a file named a.md and a file named b.md.",
                ["report.md"],
            ),
            (
                "Draft a brief in output.md from the file called a.md and a second file called b.md.",
                ["output.md"],
            ),
            (
                "Write a report in summary.md with the totals saved as totals.csv.",
                ["summary.md", "totals.csv"],
            ),
            (
                "Write a report in summary.md with a companion file named totals.csv.",
                ["summary.md", "totals.csv"],
            ),
            (
                "Write a report in summary.md with a backup copy saved as totals.csv.",
                ["summary.md", "totals.csv"],
            ),
            (
                "Draft a summary in out.md with a list of changes to main.py and tests.py.",
                ["out.md"],
            ),
            ("Draft a note in out.md with a list of links to a.md and b.md.", ["out.md"]),
            ("Write a new file called out.md with links to b.md and c.md.", ["out.md"]),
            ("Draft a note in out.txt with the same layout as sample.txt.", ["out.txt"]),
            (
                "Write a report in summary.md with an appendix on sales named sales.md.",
                ["summary.md", "sales.md"],
            ),
            (
                "Draft a summary in result.txt comparing the two files named a.md and b.md.",
                ["result.txt"],
            ),
            (
                "Write a report in summary.md with a separate list of errors named errors.md.",
                ["summary.md", "errors.md"],
            ),
            ("Write a brief in a.md with a list of dates named b.md.", ["a.md", "b.md"]),
            (
                "Write a new file named summary.md using the same format as template.md.",
                ["summary.md"],
            ),
            (
                "Create a new file called summary.md summarizing a file called log.txt.",
                ["summary.md"],
            ),
            ("Write a summary in a.md with a copy to b.md and c.md.", ["a.md", "b.md", "c.md"]),
            (
                'Write two files. In "a.md", list tasks. In a.md, list more. In b.md, list dates.',
                ["a.md", "b.md"],
            ),
            (
                'Save two text files. In "Open items.txt", list tasks. In "Open items.txt", include dates. In done.txt, list completions.',
                ["Open items.txt", "done.txt"],
            ),
            (
                "Write a note in reports/a.md with a copy saved as reports/b.md.",
                ["reports/a.md", "reports/b.md"],
            ),
            (
                "Write a brief in summary.md with a checklist named tasks.txt.",
                ["summary.md", "tasks.txt"],
            ),
            (
                "Save a new file called report.md from the spreadsheet named data.csv.",
                ["report.md"],
            ),
            (
                "Write a note in thanks.md to Bob and in welcome.md to Alice.",
                ["thanks.md", "welcome.md"],
            ),
            (
                "Save a new file called summary.md using the previous files named foo.txt and bar.txt.",
                ["summary.md"],
            ),
            (
                "Write report.md. In the first file named data.csv, tell me who signed.",
                ["report.md"],
            ),
            ("Read both inputs and put a list in out.txt and out.csv.", ["out.txt", "out.csv"]),
            ("Draft a note in out.md explaining the changes to src.md and log.md.", ["out.md"]),
            (
                "Write the report in reports/June.md as well as reports/July.md.",
                ["reports/June.md", "reports/July.md"],
            ),
            (
                "Write one file. In a.txt, give the sum. In the second file named log.txt, tell me who signed.",
                ["a.txt"],
            ),
            ("Write two files:\nIn a.txt, list dates.\nIn b.txt, list names.", ["a.txt", "b.txt"]),
            ("Draft a note in out.md explaining the changes to src.md.", ["out.md"]),
            (
                "Create a new file called report.md using a file called a.csv and another called b.csv.",
                ["report.md"],
            ),
            (
                "Write one file. In done.md, list tasks. Answer separately. In log.txt, tell me who signed.",
                ["done.md"],
            ),
            (
                "Create two files. In out.txt, give the total. In sum.txt, list amounts. Now consider my old records. In data.csv, tell me who signed.",
                ["out.txt", "sum.txt"],
            ),
            ("Draft a note in a.txt and b.txt.", ["a.txt", "b.txt"]),
            ("Put a note in a.txt and a summary in b.txt.", ["a.txt", "b.txt"]),
            ("I need a new file called a.txt and another called b.txt.", ["a.txt", "b.txt"]),
        ]:
            with self.subTest(prompt=prompt):
                self.assertEqual(allocation.destinations(prompt), expected)

    def test_linked_actions(self):
        from itertools import product

        first = [
            "Draft a note in a.md",
            "Write a note in a.md",
            "Put a note in a.md",
            "Write a.md",
            "The output file must be named a.md",
            "Extract dates into a.md",
        ]
        joins = [
            " and ",
            ", ",
            ", and ",
            " plus ",
            " and then ",
            ", then ",
            ", and then ",
            " then ",
        ]
        second = [
            "put a report in ../b.md",
            "draft a list in ../b.md",
            "write a file in ../b.md",
            "extract the dates into ../b.md",
            "put the dates into ../b.md",
            "write ../b.md",
        ]
        for request in product(first, joins, second):
            goal = "".join(request) + "."
            with self.subTest(goal=goal):
                self.assertEqual(allocation.destinations(goal), ["a.md", "../b.md"])

    def test_conditions_in_content(self):
        for phrase in ["explaining when the shop opens", "describing if a permit is needed"]:
            goal = f"Draft a note in out.md {phrase}."
            self.assertEqual(allocation.destinations(goal), ["out.md"])
            allocation.check_restrictions(["out.md"], "Only " + goal)

    def test_following_source(self):
        for output in (
            "Draft a note in out.md",
            "Put a list in out.md",
            "Extract dates into out.md",
        ):
            for join in (" and ", ", then ", ", and then ", " then "):
                goal = output + join + "in log.txt, tell me who signed."
                with self.subTest(goal=goal):
                    self.assertEqual(allocation.destinations(goal), ["out.md"])
            self.assertEqual(allocation.destinations(output + " and in b.md."), ["out.md", "b.md"])

    def test_secondary(self):
        for output in (
            "Draft a note in out.md",
            "Create a new file called out.md",
            "Put a note in out.md",
        ):
            for reference in (
                "use the template saved as log.csv",
                "do not use data saved as log.csv",
                "read the old report written to log.csv",
            ):
                goal = f"{output} and {reference}."
                with self.subTest(goal=goal):
                    self.assertEqual(allocation.destinations(goal), ["out.md"])
        for verb in ("Write", "Draft"):
            for description in [
                "comparing a.csv and b.csv",
                "comparing the old file named old.csv with the new file named new.csv",
                "comparing the attached files named a.csv and b.csv",
                "comparing the old files named a.csv and b.csv",
                "summarizing a.csv and b.csv",
                "with the same layout as sample.csv",
                "with links to files named a.csv and b.csv",
                "with an example such as sample.csv",
                "explaining the changes to main.py and tests.py",
                "with a list of changes to main.py and tests.py",
                "on files named a.csv and b.csv",
            ]:
                goal = f"{verb} a note in out.md {description}."
                with self.subTest(goal=goal):
                    self.assertEqual(allocation.destinations(goal), ["out.md"])
        for detail, second in [
            ("with the same content saved as notes.txt", "notes.txt"),
            ("with the totals from June saved as notes.csv", "notes.csv"),
            ("with a PDF file called index.pdf", "index.pdf"),
            ("and a companion file called index.md", "index.md"),
            ("with a new data file called b.md", "b.md"),
            ("and save changes to file.txt", "file.txt"),
            ("and the changes to edits.txt", "edits.txt"),
            (", then save the changes to ../b.md", "../b.md"),
        ]:
            goal = f"Write a report in main.md {detail}."
            self.assertEqual(allocation.destinations(goal), ["main.md", second])
        self.assertEqual(
            allocation.destinations("Draft a note in out.md with a copy to b.md and c.md."),
            ["out.md", "b.md", "c.md"],
        )
        self.assertEqual(
            allocation.destinations(
                "Save two files. In a.txt, list totals if any. In b.txt, list names."
            ),
            ["a.txt", "b.txt"],
        )
        self.assertEqual(
            allocation._requirements("Draft a summary in report.md and a workbook.", []),
            (["report.md"], ["workbook"]),
        )

    def test_sources(self):
        for prompt in [
            "In log.txt, tell me where the errors start.",
            "Create a single HTML page. Put the selected rows into selected.csv when I press Export.",
            "Create a single HTML page. Put the selected entries into export.csv when the user clicks Download.",
            "Extract the dates from the records imported into data.csv. Reply here.",
            "Extract the values copied into notes.csv.",
            "Extract amounts that go into input.csv.",
            "Write a macro to read columns and put the totals into out.csv.",
            "Show me a button to choose a sender and put a note in out.csv.",
            "Write a script to read a file and put a summary in output.txt.",
            "For example:\nDraft a note in notes.txt.",
            "Read the attached roster in contacts.csv. Write a note for the clients in contacts.csv. Reply here in chat.",
            "Please explain whether I should save the report and put a note in notes/notes.txt.",
            "Do not extract a name and put a note in notes/notes.txt.",
            "Read both attachments. In the second file named data.csv, tell me who signed.",
            "In the first file named log.txt, tell me who signed.",
            "Extract the dates and explain what goes into report.csv.",
            "Please tell me if I should extract the dates and put them into reports/example.csv.",
            "In a file called issues.txt, list the names you see.",
            "How can I extract the data into out.csv?",
            "Do not put a list in private.txt.",
            "Design a button to extract the labels into labels.csv.",
            "Draft a brief about the text in notes.md.",
            "For example, draft a reminder in notice.txt.",
            "Write about the new file called history.md and another called raw.csv.",
            "I forgot to attach input.csv. Can you tell me which files are missing?",
            "Compare the new file named updates.md with old.md.",
            "Write a report on the new file called data.csv.",
            "Read the draft document and tell me whether to put a note in notes.txt.",
            "Create two files. Read the existing records. In log.txt, tell me who signed.",
        ]:
            with self.subTest(prompt=prompt):
                self.assertFalse(allocation.destinations(prompt))

    def test_alternative_after_recipient(self):
        choices = []
        allocation._requirements(
            "Write a note in thanks.md to Bob and in welcome.md or greeting.md to Alice.",
            [],
            alternatives=choices,
        )
        self.assertEqual(choices, ["welcome.md"])
        choices = []
        allocation._requirements(
            "Write a note in a.md with a copy as b.md or c.md.", [], alternatives=choices
        )
        self.assertEqual(choices, ["b.md"])

    def test_conflicts(self):
        allocation.check_group_fields(
            ["a.md", "b.md"],
            "Write a note in a.md and a report in b.md. Only write a note in a.md and write a report in b.md.",
        )
        allocation.check_restrictions(
            ["a.txt"], "Do not draft a note in b.txt, then write a note in a.txt."
        )
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            allocation.outputs("Draft a note in a.txt. Do not draft a note in b.txt or a.txt.", [])
        for prompt in ["Do not draft a note in lost.md.", "Only put a summary in lost.md."]:
            with self.assertRaisesRegex(ValueError, "Conflicting instructions"):
                allocation.check_group_fields(["lost.md", "other.txt"], prompt)

    def test_decision(self):
        groups = {
            name: dict(
                preserved=True,
                empty_ok=True,
                methods=dict(current=dict(exact=15), candidate=dict(exact=n, extras=0)),
            )
            for name, n in dict(development=26, replays=2, controls=10, fresh=16).items()
        }
        self.assertTrue(study.passed(groups))
        fresh = groups["fresh"]
        fresh["methods"]["current"]["exact"] = 16
        self.assertFalse(study.passed(groups))
        for method in fresh["methods"].values():
            method["exact"] = 24
        self.assertTrue(study.passed(groups))
        fresh["preserved"] = False
        self.assertFalse(study.passed(groups))
        fresh["preserved"] = True
        groups["development"]["methods"]["candidate"]["extras"] = 1
        self.assertFalse(study.passed(groups))
