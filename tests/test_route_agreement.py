"""Exercise the new route with captured ordinary plans and scripted transport."""

from pathlib import Path
import json
from unittest import TestCase
from unittest.mock import patch

from benchmarks.assignment_report import record, rows
from benchmarks.child_role.capture import scripted
from myrmia import Client, allocation, route_agreement as route, route_directions
from tests.test_ollama_review import LocalWorker, writes


def draft(names):
    items = ", ".join(names)
    return dict(
        title="Plan", instructions="Save files " + items, check="Files exist: " + items, subtasks=[]
    )


def proposal(goal, names, sources=None):
    return list(route.evidence(goal, sources or [], draft(names)))


def probe():
    groups = json.loads(Path("plans/allocation/file-wording/comparison.json").read_text())["groups"]
    for key, group in groups.items():
        seen = matched = 0
        for item in group["cases"]:
            goal, src = item["goal"], item["inputs"]
            if allocation.destinations(goal) or allocation.brief(goal, [])[0] != "unknown":
                continue
            seen += 1
            names = [p for p, m in route_directions._literals(goal) if p not in src]
            actual = proposal(goal, names, src)
            if actual:
                assert actual == item["outputs"], (key, item["id"])
                matched += 1
        yield key, seen, matched


class Direction(TestCase):
    def test_archives(self):
        self.assertEqual(len(list(probe())), 5)
        for key, d in record()["records"].items():
            tr = d["trace"]
            f = rows(tr, "draft")[0]["fields"]
            names = route.evidence(tr["request"]["goal"], [], f)
            if key in ("garden", "pickup", "workshop"):
                self.assertEqual(
                    list(names), next(c for c in record()["cases"] if c["id"] == key)["expected"]
                )
            elif key == "filename":
                self.assertFalse(names)

    def test_veto(self):
        for text in [
            "Do not save a note in out.md.",
            "Save a note in out.md. Never mind.",
            "Save a note in out.md. Ask me first.",
            "Save a note in out.md. Actually, just paste the text.",
            "Save a note in out.md only if I approve.",
            "Save a note in out.md or other.txt.",
            "Save a note in out.md. Save a poster in other.pdf.",
            "Save a note in out.md. Leave the files untouched.",
            "Save a note in out.md. Make a page in output.html.",
            "Save the amounts listed in out.md.",
            "Save time by reading the facts in out.md.",
            "Save a note in my out.md.",
            "Save a note in ../out.md.",
            "Save a note in /out.md.",
            "Save a note in out.md.bak.",
            "Save a note in out.md and delete the original.",
            "Is my note in out.md?",
            'The manual said "Save a note in out.md."',
            "In out.md, read the proposal and comment.",
        ]:
            self.assertFalse(proposal(text, ["out.md"]), text)

    def test_withheld_permission(self):
        base = "Save a one-line greeting in out.md"
        self.assertFalse(allocation.destinations(base + "."))
        self.assertEqual(allocation.brief(base + ".", [])[0], "unknown")
        self.assertEqual(proposal(base + ".", ["out.md"]), ["out.md"])
        for text in [
            base + suffix
            for suffix in (
                ". Get my OK first.",
                ". Scratch that. Just reply here.",
                ". Save another copy in README.",
                ". Reply with text only.",
                ". Leave it untouched.",
                ". Only after my go-ahead.",
                ". Wait for instructions.",
                ". On second thought, never mind.",
                ". First show me the text.",
                " unless I say otherwise.",
                ",archive.",
                "!backup.",
                ".tmp",
                " and README.",
                " or write to memo.txt.",
                " if the meeting happens.",
            )
        ] + ["Check the grammar of these directions:\n" + base + ".", "Example. " + base + "."]:
            with self.subTest(text=text):
                self.assertFalse(proposal(text, ["out.md"]))

    def test_draft_roles(self):
        goal = "Save a one-line greeting in out.md."
        for instruction, check in [
            ("Read the file out.md.", "Check the source in out.md."),
            ("Skip out.md.", "Verify file out.md was left unchanged."),
            ("Write the note in old out.md.", "old out.md exists."),
            ("Write out.md and src.txt.", "Verify file out.md and src.txt."),
            ("Write out.md.", "Leave out.md unchanged."),
            ("Read out.md.", "The file out.md exists."),
            ("Save out.md.", "Verify input out.md."),
            ("Write out.md and other.txt.", "The file out.md exists."),
            ("Write out.md.", "If authorized, out.md exists."),
        ]:
            with self.subTest(instruction=instruction, check=check):
                f = dict(draft(["out.md"]), instructions=instruction, check=check)
                self.assertFalse(route.evidence(goal, ["src.txt"], f))
        goal = "Read src.txt. " + goal
        self.assertTrue(
            route.evidence(
                goal,
                ["src.txt"],
                dict(
                    draft(["out.md"]),
                    instructions="Read src.txt. Write out.md.",
                    check="The file out.md exists.",
                ),
            )
        )

    def test_second_review(self):
        base = "Save a one-sentence greeting in out.md."
        for goal in [
            base + " Ask for my sign-off first.",
            base + " Keep it off disk.",
            base + " Give me a second version in README.",
            base + " Include a second one in ARCHIVE.",
            base + " Include the same greeting in archive.",
            base + " Give the text here first.",
            base[:-1] + " with three words — I retract this request.",
            base[:-1] + " with three words, request revoked.",
            base + " Include identical text at the path ARCHIVE.",
            base + " Include a second note under ARCHIVE.",
            base + " Include a note in a separate document.",
            base[:-1] + " for Sam, but on second thought, leave it.",
            "Save the amounts recorded in out.md.",
            "In out.md, write over the introduction.",
            "In out.md, write a line at the end of the document.",
            "In out.md, write a paragraph between lines 4 and 5.",
            base + " Ask the user to grant access first.",
            "Save a one-sentence summary in out.md using the attached email.",
        ]:
            self.assertFalse(proposal(goal, ["out.md"]), goal)
        for title, instructions, check in [
            (
                "Summarize out.md",
                "out.md contains the source material. Summarize it.",
                "Ensure out.md exists and is used as the input.",
            ),
            (
                "Read",
                "Files exist: out.md. Read it and extract the greeting.",
                "out.md contains the greeting to extract.",
            ),
            ("Create two notes", "Create out.md and README.", "Files exist: out.md and README."),
            ("Create two notes", "Write out.md and archive.", "Files exist: out.md and archive."),
            (
                "Summary",
                "Write a summary of the text in out.md.",
                "The file out.md contains the text to summarize.",
            ),
            (
                "Await user consent",
                "Create out.md after the user confirms.",
                "Ensure out.md exists after the user confirms.",
            ),
        ]:
            self.assertFalse(
                route.evidence(base, [], dict(title=title, instructions=instructions, check=check)),
                instructions,
            )
        self.assertFalse(
            route.evidence(
                base, [], dict(draft(["out.md"]), instructions="Create out.md. Create README.")
            )
        )
        self.assertFalse(
            route.evidence(
                base,
                [],
                dict(draft(["out.md"]), instructions="Create out.md. Create extra_notice."),
            )
        )
        names = ["out.md", "b.md"]
        two = base + " Save a one-line greeting in b.md."
        self.assertEqual(proposal(two, names), names)
        f = dict(draft(names), instructions="Create out.md and b.md.")
        self.assertEqual(list(route.evidence(two, [], f)), names)
        self.assertFalse(
            route.evidence(
                "Write two notes after I sign off. In out.md, tell Jan hello. In b.md, tell Sue hi.",
                [],
                f,
            )
        )

    def test_literal_names(self):
        quoted = 'Save a note in "Report Files/Total line.md".'
        path = "Report Files/Total line.md"
        # Real drafts often retain an unquoted path. Never infer its beginning.
        f = draft(['"' + path + '"'])
        spans = route.evidence(quoted, [], f)
        self.assertEqual(list(spans), [path])
        for k, text in (
            ("user", quoted),
            ("instructions", f["instructions"]),
            ("check", f["check"]),
        ):
            self.assertEqual(text[slice(*spans[path][k])], '"' + path + '"')
        self.assertFalse(route.evidence(quoted, [], draft([path])))
        self.assertFalse(proposal("Save a note in out.md.", ["out.md"], ["OUT.MD"]))
        self.assertFalse(proposal("Save a note in out.md.", ["out.md"], ["out.md"]))
        self.assertFalse(proposal("Save a note in response.txt.", ["response.txt"]))
        for k, v in [
            ("instructions", "Save a.md."),
            ("check", "Use b.md."),
            ("check", "No file."),
            ("title", "Make a.md and b.md."),
        ]:
            self.assertFalse(
                route.evidence("Save a note in out.md.", [], dict(draft(["out.md"]), **{k: v}))
            )


class Delivery(LocalWorker):
    def setUp(self):
        super().setUp()
        self.client.configure_worker(self.worker, reasoning="auto")

    def submit_case(
        self,
        key="garden",
        *,
        limit=16,
        files=None,
        version=1,
        raw=None,
        verdict=None,
        question=None,
    ):
        info = record()
        c = next(c for c in info["cases"] if c["id"] == key)
        result = {p: "Public text." for p in c["expected"]}
        msg = rows(info["records"][key]["trace"], "receive")[0]
        seq = [scripted(raw or msg["content"])]
        seq[0]["choices"][0]["message"]["role"] = "assistant"
        if question:
            seq.append(scripted(question))
        if allocation.grouped(c["expected"]):
            seq.extend(dict(m, model=msg["model"]) for m in writes(result))
            seq.append(scripted(verdict or "PASS " + json.dumps(result)))
        else:
            seq.extend([scripted("Public text."), scripted(verdict or 'PASS "Public text."')])
        self.post.side_effect = seq
        with patch.object(route, "VERSION", version):
            return self.client.submit_prompt(
                c["prompt"], worker=self.worker, sole_model=True, files=files, max_calls=limit
            ).wait(8)

    def test_permission_at_assignment(self):
        base = "Save a one-line greeting in out.md."
        for goal in (
            base,
            base + " Scratch that. Just reply here.",
            base + " Get my OK first.",
            base + " Save another copy in README.",
            "Check the grammar of these directions:\n" + base,
        ):
            with self.subTest(goal=goal), patch.object(route, "VERSION", 1):
                data = scripted(json.dumps(draft(["out.md"])))
                data["choices"][0]["message"]["role"] = "assistant"
                self.post.side_effect = [data, scripted("Hello."), scripted('PASS "Hello."')]
                job = self.client.submit_prompt(
                    goal, worker=self.worker, sole_model=True, max_calls=16
                ).wait(8)
                trace = job.submission_trace()
                self.assertEqual(rows(trace, "requirements")[0]["qualification"], "unresolved")
                self.assertEqual(bool(rows(trace, "route_bound")), goal == base)
                self.assertEqual(bool(rows(trace, "route_abstained")), goal != base)
                self.assertEqual(
                    [p.name for p in job.artifacts()],
                    ["out.md" if goal == base else "response.txt"],
                )

    def test_worker_changed(self):
        data = scripted(json.dumps(draft(["out.md"])))
        data["choices"][0]["message"]["role"] = "assistant"

        def changed(*args, **kwargs):
            self.client.configure_worker(self.worker, reasoning="none")
            return data

        self.post.side_effect = changed
        with (
            patch.object(route, "VERSION", 1),
            self.assertRaisesRegex(ValueError, "delivery worker changed"),
        ):
            self.client.submit_prompt(
                "Save a one-line greeting in out.md.",
                worker=self.worker,
                sole_model=True,
                max_calls=16,
            )
        trace = self.client.trace(self.client.submissions()[0]["id"])
        self.assertFalse(rows(trace, "assignment") or rows(trace, "route_bound"))
        self.assertEqual(self.post.call_count, 1)

    def test_replay(self):
        from copy import deepcopy
        from myrmia import submission

        job = self.submit_case("garden")
        session = submission.load(self.client._store, job.id)
        root = self.client._store.get_task(job.submission_trace()["run"]["root_task_id"])
        route.verify(session, root, None)
        for field in ("worker_id", "goal", "check_spec", "reply_name"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                route.verify(session, dict(root, **{field: "other"}), None)

        for kind in (
            "route_bound",
            "requirements",
            "requested_files",
            "file_set",
            "write_required",
            "draft",
            "assignment",
            "receive",
        ):
            for change in ("missing", "duplicate", "modified"):
                with self.subTest(kind=kind, change=change):
                    events = deepcopy(session.events())
                    target = next(e for e in events if e["kind"] == kind)
                    if change == "missing":
                        events.remove(target)
                    elif change == "duplicate":
                        events.append(target)
                    elif kind == "route_bound":
                        target["data"]["evidence"] = {}
                    elif kind == "requirements":
                        target["data"]["outputs"] = ["other"]
                    elif kind == "draft":
                        target["data"]["fields"]["check"] = "No check."
                    elif kind == "assignment":
                        target["data"]["fields"]["worker"] = "other"
                    elif kind == "receive":
                        target["data"]["complete_plan"] = False
                    else:
                        target["data"]["filenames"] = ["other.txt"]

                    def read(k=None):
                        return [e for e in events if k is None or e["kind"] == k]

                    with patch.object(session, "events", read), self.assertRaises(ValueError):
                        route.verify(session, root, None)
        with self.assertRaises(ValueError):
            route.verify(session, root, dict(file_set=["out.md"], write_required=True))

    def test_reloaded_manifest(self):
        for key in ("pickup", "garden"):
            job = self.submit_case(key)
            root = job.submission_trace()["run"]["root_task_id"]
            self.assertTrue(job.result_manifest()["publication"]["current"])
            with self.client._store.atomic():
                self.client._store._conn.execute(
                    "UPDATE tasks SET reply_name=? WHERE id=?", ("other.md", root)
                )
            self.assertFalse(job.result_manifest()["publication"])
            self.assertFalse(job.submission_trace()["result_manifest"]["publication"])

    def test_groups(self):
        for key in ["garden", "workshop"]:
            job = self.submit_case(key)
            t = job.submission_trace()
            self.assertEqual(job.status, "completed")
            paths = rows(t, "route_bound")[0]["filenames"]
            self.assertEqual(rows(t, "file_set")[0]["filenames"], paths)
            self.assertEqual([s["write"]["path"] for s in rows(t, "tool_result")], paths)
            self.assertEqual(
                [s["kind_of_request"] for s in rows(t, "requirements")], ["unknown", "artifact"]
            )
            self.assertFalse(rows(t, "owner_suggestion"))
            self.assertEqual(t["balance"]["dispatched"], 4)
            self.assertTrue(all(row["options"][0]["minimum"] == 3 for row in rows(t, "allocation")))
            self.assertEqual(
                [
                    job.file(
                        "artifacts/" + t["result_manifest"]["publication"]["version"] + "/" + p
                    ).read_text()
                    for p in paths
                ],
                ["Public text."] * 2,
            )
            self.assertTrue(rows(t, "send")[1]["payload"]["tools"])

    def test_single(self):
        job = self.submit_case("pickup")
        self.assertEqual([p.name for p in job.artifacts()], ["pickup.txt"])
        self.assertIn(
            "Myrmia saves your reply as pickup.txt",
            rows(job.submission_trace(), "send")[1]["payload"]["messages"][0]["content"],
        )
        self.client.close()
        with Client(self.state) as c:
            self.assertEqual(c.run(job.id).artifacts()[0].read_text(), "Public text.")

    def test_inline(self):
        for key in ("garden", "pickup"):
            r = self.submit_case(key, files={"file.txt": "Distinct document text."})
            t = r.submission_trace()
            self.assertTrue(rows(t, "route_bound"))
            self.assertEqual(r.status, "completed")
            for s in rows(t, "send"):
                self.assertIn("Distinct document text.", str(s["payload"]))

    def test_unchanged(self):
        for version, raw in [(0, None), (1, "Invalid"), (1, json.dumps(draft(["other.txt"])))]:
            r = self.submit_case("pickup", version=version, raw=raw)
            self.assertFalse(rows(r.submission_trace(), "route_bound"))
            self.assertEqual([p.name for p in r.artifacts()], ["response.txt"])

    def test_limit(self):
        with self.assertRaisesRegex(ValueError, "insufficient calls"):
            self.submit_case(limit=3)
        self.assertEqual(self.post.call_count, 1)
        t = self.client.trace(self.client.submissions()[0]["id"])
        self.assertEqual(t["balance"]["dispatched"], 1)
        self.assertFalse(rows(t, "assignment"))
        self.assertFalse(t["run_id"])

    def test_rejection(self):
        job = self.submit_case(limit=4, verdict="FAIL Wrong event.")
        self.assertFalse(job.artifacts())

    def test_question(self):
        job = self.submit_case(question='MYRMIA {"kind":"permission","question":"May I continue?"}')
        [pending] = job.submission_trace()["pending"]
        self.client.close()
        with Client(self.state) as c:
            r = c.run(job.id)
            r.respond(pending["id"], "Yes", decision="approve").wait(8)
            self.assertEqual(r.status, "completed")
            self.assertEqual(len(r.artifacts()), 2)
