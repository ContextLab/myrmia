"""Ordinary first-use boundaries with scripted HTTP fixtures, never live grades."""

import json
from pathlib import Path
from myrmia import Client
from tests.test_single_review import LocalWorker, ordinary, PLAN, response, review, rows

LUNCH = json.loads(
    (Path(__file__).resolve().parents[1] / "plans/allocation/single-return/cases.json").read_bytes()
)[1]
TEXT = "Book Elm Kitchen for 42 people."
PASS = 'PASS "Book Elm Kitchen for 42 people."'


class Public(LocalWorker):
    def setUp(self):
        super().setUp()
        self.inputs = self.root / "inputs"
        self.inputs.mkdir()
        for k, v in LUNCH["files"].items():
            (self.inputs / k).write_text(v)

    def test_original_request(self):
        # A fixed client-boundary diagnostic. No claim about the content.
        saved = []
        for level in ["auto", review.FILES]:
            self.client.configure_worker(self.worker, reasoning=level)
            replies = [
                ordinary(json.dumps(PLAN)),
                ordinary(TEXT),
                response(PASS) if level == review.FILES else ordinary(PASS),
            ]
            run = self.submit(
                replies,
                LUNCH["prompt"],
                sole_model=True,
                plan=True,
                project=self.inputs,
                max_calls=16,
            )
            self.assertEqual(run.status, "completed", run.snapshot()["run"]["error"])
            self.assertEqual(rows(run, "requested_files")[0]["filenames"], [LUNCH["path"]])
            self.assertEqual(rows(run, "requirements")[0]["filename"], LUNCH["path"])
            self.assertEqual([s["role"]["kind"] for s in self.sends], ["draft", "solve", "verify"])
            for send in self.sends:
                content = "\n".join(m["content"] for m in send["payload"]["messages"])
                self.assertIn(LUNCH["prompt"], content)
                if send["role"]["kind"] == "solve":
                    self.assertIn(f"Myrmia saves your reply as {LUNCH['path']}.", content)
                if send["role"]["kind"] == "verify":
                    self.assertIn(f"## {LUNCH['path']}\n{TEXT}", content)
                for raw in LUNCH["files"].values():
                    self.assertIn(json.dumps(raw, ensure_ascii=False)[1:-1], content)
            self.assertEqual(
                self.sends[-1]["payload"]["reasoning_effort"],
                "medium" if level == review.FILES else "none",
            )
            if level == review.FILES:
                self.assertEqual(self.sends[-1]["generation"]["policy"], review.SINGLE)
                self.assertEqual(len(rows(run, "single_review")), 1)
                self.assertEqual(len(rows(run, "single_dispatch")), 1)
                self.assertEqual(
                    rows(run, "single_review")[0]["slot"], rows(run, "single_dispatch")[0]["slot"]
                )
            self.assertEqual(
                [e["detail"]["verdict"] for e in run.events() if e["type"] == "check"], ["PASS"]
            )
            [path] = run.result_manifest()["publication"]["files"]
            self.assertEqual(path.split("/", 2)[2], LUNCH["path"])
            self.assertEqual(run.file(path).read_bytes(), TEXT.encode())
            saved.append((run.id, path))
        self.client.close()
        with Client(self.state) as client:
            for rid, path in saved:
                self.assertEqual(client.run(rid).file(path).read_bytes(), TEXT.encode())

    def test_preflight(self):
        for prompt in [
            "Prepare a project plan in attendance.txt.",
            "Compose a memo in out.md and in ATTENDANCE.txt.",
            "Draft a comparison in out.md or prepare a memo in two.md.",
            "Draft a memo in out.md or a review in ../outside.md.",
            "Write a report in main.md or prepare a short project proposal for our regional planning committee in ../outside.md.",
            "Draft a review in out.md. Do not write a review in out.md.",
            "Write a recommendation in out.md. Only prepare a proposal in other.md.",
            "Draft a recommendation in out.md and a workbook.",
            "Write a memo in x.md as a PDF from source.md.",
            "Draft a review in out.md comparing a.csv and b.csv as a PDF.",
            "Draft a memo in one.md. Never write to one.md.",
            "Draft a memo in x.md. Do not return x.md.",
            "Draft a memo in x.md. Return only other.md.",
            "Draft a memo in x.md and an HTML page.",
            "Write a memo in x.md with a copy saved as y.md or z.md.",
            "Write a memo in x.md with a new file named y.md or in z.md.",
            "Draft a memo in one.md. Do not save it as one.md.",
            "Draft a memo in one.md. Do not create a file named one.md.",
            "Draft a memo in one.md. Do not create a new file named one.md.",
            "Draft a memo in one.md. Only write a memo named y.md.",
            "Draft a memo in one.md. Do not save a copy as one.md.",
            "Write a notice in ../outside.md.",
            "Write a report in main.md with the totals from June saved as ../outside.csv.",
            "Draft a review in main.md with links to the reports in a.md and b.md and a separate memo in ../notes.md.",
            "Draft a review in main.md with links to the reports in a.md and b.md and a separate memo in notes.md or other.md.",
            "Write a memo in x.md with links to a.csv and b.csv and a separate appendix saved as ../other.md.",
            "Write a report in main.md with a separate CSV file named ../outside.csv.",
            "Write a report in main.md from a.csv with a separate CSV named ../outside.csv.",
            "Write a report in main.md with a table of totals from a.csv and b.csv as ../outside.csv.",
            "Write y.csv. Do not write a report in main.md from a.csv with a copy saved as y.csv.",
            "Write a report in main.md with a table of totals as y.csv or z.csv.",
        ]:
            with self.subTest(prompt=prompt), self.assertRaises(ValueError):
                self.client.submit_prompt(
                    prompt, worker=self.worker, project=self.inputs, sole_model=True
                )
            self.post.assert_not_called()

    def test_limits(self):
        self.client.configure_worker(self.worker, reasoning="auto")
        for project in (None, self.inputs):
            prompt = "Draft a notice in result.md."
            with self.assertRaises(ValueError):
                self.client.submit_prompt(
                    prompt, worker=self.worker, project=project, sole_model=True, max_calls=1
                )
            run = self.submit(
                [ordinary(TEXT), ordinary(PASS)],
                prompt,
                project=project,
                max_calls=2,
                sole_model=True,
            )
            self.assertEqual(run.status, "completed")
            self.assertEqual(run.artifacts()[0].name, "result.md")

    def test_no_rejected_file(self):
        self.client.configure_worker(self.worker, reasoning=review.FILES)
        run = self.submit(
            [ordinary(TEXT), response("FAIL Wrong event")],
            "Compose a notice in event.md.",
            sole_model=True,
            max_calls=2,
        )
        self.assertEqual(rows(run, "requested_files")[0]["filenames"], ["event.md"])
        self.assertEqual(self.sends[-1]["generation"]["policy"], review.SINGLE)
        self.assertEqual(len(rows(run, "single_dispatch")), 1)
        self.assertEqual(
            [e["detail"]["verdict"] for e in run.events() if e["type"] == "check"], ["FAIL"]
        )
        self.assertFalse(run.artifacts())
        self.assertIsNone(run.result_manifest()["publication"])

    def test_three_call_boundary(self):
        self.client.configure_worker(self.worker, reasoning="auto")
        goal = "Draft a notice in hours.md and a review in tasks.md."
        for attached in (False, True):
            project = None
            minimum = 3
            if attached:
                project = self.inputs
                (project / "source.txt").write_text("x" * 5000)
                goal = "Read source.txt at byte offset 3000. " + goal
                minimum = 4
            self.post.reset_mock()
            with self.assertRaises(ValueError):
                self.client.submit_prompt(
                    goal, worker=self.worker, project=project, max_calls=minimum - 1
                )
            self.post.assert_not_called()
            # Check admission separately from the simulated writing and verdict tests.
            self.post.side_effect = [ordinary('MYRMIA {"question":"Which time?"}')]
            run = self.client.submit_prompt(
                goal, worker=self.worker, project=project, max_calls=minimum, plan=False
            ).wait(6)
            self.assertEqual(rows(run, "requested_files")[0]["filenames"], ["hours.md", "tasks.md"])
            self.assertEqual(run.submission_trace()["balance"]["initial_ceiling"], minimum)
            self.assertTrue(rows(run, "send"))

    def test_document_boundary(self):
        with self.assertRaises(ValueError):
            self.client.submit_prompt(
                LUNCH["prompt"], worker=self.worker, files=LUNCH["files"], sole_model=True
            )
        self.post.assert_not_called()

    def test_note_and_optional_plan(self):
        self.client.configure_worker(self.worker, reasoning="auto")
        prohibition = "Do not draft a recommendation in answer.md."
        proposed = PLAN | dict(instructions=prohibition)
        run = self.submit(
            [
                ordinary(json.dumps(proposed)),
                ordinary("MYRMIA " + json.dumps(dict(note=prohibition))),
                ordinary(TEXT),
                ordinary(PASS),
            ],
            "Prepare a recommendation in answer.md.",
            sole_model=True,
            plan=True,
            max_calls=9,
        )
        self.assertTrue(rows(run, "discarded_suggestion"))
        self.assertTrue(rows(run, "discarded_note"))
        self.assertFalse(rows(run, "note"))
        self.assertEqual(run.artifacts()[0].name, "answer.md")
        with self.assertRaisesRegex(ValueError, "alternatives"):
            run.guide("Draft a memo in answer.md or prepare a proposal in other.md.")

    def test_case_preserving_coordination(self):
        from myrmia import allocation

        for verb in ("Write", "Prepare", "Draft", "Compose"):
            head = f"{verb} a short recommendation for our event coordinator in "
            for tail in [
                "comparing data.csv and sales.csv",
                "with files named a.csv and b.csv",
                "with data files named a.csv and b.csv",
                "with CSV files named a.csv and b.csv",
                "comparing a.csv and b.csv using c.csv",
                "comparing a.csv and b.csv from June",
                "with links to files named a.csv and b.csv from the source folder",
                "comparing a.csv and b.csv to c.csv",
                "describing differences between data.csv and the report in b.md",
                "comparing data.csv and a report in b.md",
                "comparing a.csv and a file named b.csv",
                "using a template saved as attendance.txt",
                "using the report in a.csv and the summary in b.csv",
                "using a.csv and the report in b.md",
                "using a report in a.md and a summary in b.md",
                "linking to a.csv and b.csv",
                "using the same template as a.csv and b.csv",
                "comparing both a.csv and b.csv",
                "with links to both a.csv and b.csv",
                "comparing the old file named old.csv to the new file named new.csv",
                "with links to files named a.csv and b.csv",
                "with links to a file named a.csv and a file named b.csv",
                "with links to a.csv and a file named b.csv",
                "with links to a.csv and a CSV file named b.csv",
                "with links to a.csv and a CSV named b.csv",
                "using a CSV named a.csv and a CSV named b.csv",
                "based on a CSV named a.csv and a CSV named b.csv",
                "using a.csv and an attached CSV named b.csv",
                "with links to a.csv and a second file named b.csv",
                "on files named a.csv and b.csv",
                "for the files named a.csv and b.csv",
                "using the style in template.md and old.md",
                "summarizing two files named a.csv and b.csv",
                "with the same layout as sample.md",
                "explaining the changes to app.py and tests.py",
                "and use a template saved as file.md",
            ]:
                with self.subTest(verb=verb, tail=tail):
                    self.assertEqual(
                        allocation.destinations(head + "result.md " + tail + "."), ["result.md"]
                    )
            self.assertEqual(
                allocation.destinations(head + "out.md with new files named y.md and z.md."),
                ["out.md", "y.md", "z.md"],
            )
            phrase = head + '"R&D/Résumé and plan.md" and in "R&D/Notes v2.txt"'
            loc = []
            names, _ = allocation._requirements(phrase, [], locations=loc)
            self.assertEqual(names, ["R&D/Résumé and plan.md", "R&D/Notes v2.txt"])
            self.assertEqual(loc, names)
            for suffix in (
                " with a new file named copy.md",
                " with a second file named copy.md",
                " with a second copy saved as copy.md",
                " with a separate summary saved as copy.md",
                " and a proposal in copy.md",
                " with a copy saved as copy.md",
                " and save copy.md",
            ):
                self.assertEqual(
                    allocation.destinations(head + "out.md" + suffix + "."), ["out.md", "copy.md"]
                )

    def test_limited_scope(self):
        from myrmia import allocation

        for prompt in (
            "How do I draft a report in test.md?",
            "Do not prepare an analysis in data.md.",
            "Write a recommendation for each team in owners.md.",
            "Show a button to draft a note in file.md.",
            "For example, draft a summary in outline.md.",
            "Write about the proposed changes in docs.md.",
            "In the manual, draft a note in x.txt is an example.",
            "Write a plan using data in source.txt.",
            "Write a proposal about the plans in roadmap.md.",
            "Compose a report on the figures in fees.csv.",
            "Draft memo.txt.",
        ):
            self.assertEqual(allocation.destinations(prompt), [], prompt)
        for prompt in (
            "Never compose a proposal in copy.md or plan.md.",
            "Only draft a proposal in other.md.",
        ):
            with self.assertRaisesRegex(ValueError, "Conflicting"):
                allocation.check_group_fields(["plan.md", "result.txt"], prompt)
        allocation.check_restrictions(
            ["a.txt"], "Do not draft a note in b.txt, then write a note in a.txt."
        )

    def test_secondary_transfers(self):
        from myrmia import allocation

        path = "notes and an HTML page for staff.md"
        self.assertEqual(allocation.outputs(f'Write a report in "{path}".', [])[2], path)
        for verb in ("Write", "Draft"):
            for detail in (
                "with the totals from June saved as notes.csv",
                "from src.txt and notes.csv from src.txt",
                "using src.txt and notes.csv using data.txt",
                "with a table of totals saved as notes.csv",
                "with a table of totals as notes.csv",
                "with a separate CSV file named notes.csv",
                "with a separate CSV named notes.csv",
                "with links to a.csv and b.csv and a separate appendix saved as notes.csv",
                "with links to the reports in a.md and b.md and a separate memo in notes.csv",
                "using the report in a.md and the summary in b.md and a separate memo in notes.csv",
                "with links to a.csv and b.csv and a copy saved as notes.csv",
                "with links to a.csv and b.csv and a separate CSV named notes.csv",
                "with a separate CSV saved as notes.csv",
                "from a.csv with a separate CSV named notes.csv",
                "from a.csv with a copy saved as notes.csv",
                "with a table of totals from a.csv and b.csv saved as notes.csv",
                "with a table of totals from a.csv and b.csv as notes.csv",
                "from a.csv and b.csv with a separate CSV named notes.csv",
                "from a.csv and b.csv saved as notes.csv",
                "with a table of totals from a.csv as notes.csv",
                "with a separate appendix saved as notes.csv",
                "comparing src.csv with other.csv and a table in notes.csv",
                "comparing src.csv and a report in b.md and a table in notes.csv",
                "comparing the prices in src.csv and other.csv and a table in notes.csv",
            ):
                goal = f"{verb} a report in main.md {detail}."
                self.assertEqual(allocation.destinations(goal), ["main.md", "notes.csv"], goal)

    def test_limits_do_not_grant_writes(self):
        from myrmia import allocation

        for prompt in (
            "Only draft a memo in x.md and write a report in y.md.",
            "Only write x.md and prepare a proposal in y.md.",
            "Only return x.md and draft a report in y.md.",
            "Only write a file named x.md and prepare a memo in y.md.",
            "Check totals, then only draft a memo in x.md and write a report in y.md.",
            "Compose only a memo in x.md and a report in y.md.",
        ):
            self.assertEqual(allocation.destinations(prompt), [])
            allocation.check_restrictions(["x.md", "y.md"], prompt)
        for limit in (
            "Only return y.md and x.md.",
            "Only write x.md and y.md.",
            "Only write y.md and x.md.",
        ):
            self.assertEqual(allocation.destinations("Draft a memo in x.md. " + limit), ["x.md"])
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            allocation.check_group_fields(["x.md", "y.md"], "Only compose a report in other.md.")
        for name, prompt in (
            ("result.md", "Draft a memo in result.md. Do not write result.md."),
            (
                "Résumé.md",
                "Draft a report in Résumé.md. Never draft a report in Re\u0301sume\u0301.md.",
            ),
        ):
            with self.assertRaisesRegex(ValueError, "Conflicting"):
                allocation.check_restrictions([name], prompt)
        allocation.check_restrictions(
            ["result.md"], "Draft a memo in result.md. For example, only draft a memo in guide.md."
        )
        with self.assertRaisesRegex(ValueError, "HTML"):
            allocation.check_group_fields(
                ["x.md", "y.md"], "Draft a memo in x.md and a report in y.md and an HTML page."
            )
        self.assertEqual(
            allocation.destinations(
                "Draft a memo in x.md comparing sales.csv and labels.csv and the report in y.md."
            ),
            ["x.md", "y.md"],
        )

    def test_content_limit(self):
        from myrmia import allocation

        prompt = "Write just a paragraph thanking the canoe painters and save it as Thanks.txt."
        self.assertEqual(allocation.outputs(prompt, [])[2], "Thanks.txt")
        for sentence in (
            "Write just a paragraph using the attached file named source.md and save it as answer.md.",
            "Write just a paragraph referring to data.csv and write a note in answer.md.",
            "Write only a paragraph according to data.csv and save it as answer.md.",
            "Write only a review with references to data.csv and save it as answer.md.",
            "Write just a summary of files named data.csv and backup.csv and write a note in answer.md.",
        ):
            self.assertEqual(allocation.outputs(sentence, [])[2], "answer.md")
        self.assertEqual(
            allocation.destinations("Write just a paragraph and write a summary in summary.md."),
            ["summary.md"],
        )

    def test_examples(self):
        from benchmarks import file_wording, intent

        for r in file_wording.examples():
            self.assertEqual(intent.current(r["goal"], r["inputs"]), r["outputs"], r["goal"])
