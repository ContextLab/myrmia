"""Exercise linked table hints and the exact send receipts exposed by Client."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from myrmia import project, record_links, submission
from tests import test_tree_planning as tree
from tests.test_shared_pool import GOOD, LOOK
from tests.test_tree_planning import rows


class LinkedReaders(TestCase):
    def submit(self, *, plan=False):
        files = {
            "stock.csv": "part,label,count\nZZ-73,Blue"
            + "x" * 820
            + ",15\n"
            + "ZZ-19,Other,33\n" * 824,
            "link.csv": "order,part\nBX-40,ZZ-73\n",
            "labels.txt": tree.FILES["labels.txt"],
            "details.txt": tree.FILES["details.txt"],
        }
        replies = [LOOK.replace("BX-40", "ZZ-73")] + GOOD
        if plan:
            replies.insert(0, tree.DRAFT.replace("Check updates.", "Find BX-40."))
        return tree.TreePlanning.submit(
            self,
            replies,
            enabled=False,
            plan=plan,
            shared_pool=True,
            execute=True,
            files=files,
            goal="Give a short table with label and count for the selected order."
            if plan
            else tree.QUESTION,
        )

    def test_reader_precedes_mapping_and_planner_can_supply_id(self):
        for plan in (False, True):
            t = self.submit(plan=plan)
            self.assertEqual(t["outcome"], "completed")
            first = rows(t, "send")[int(plan)]
            data = first["record_hint"]
            self.assertEqual(data["linked"], {"ZZ-73": [1, 2, "BX-40"]})
            self.assertEqual(data["rows"], [2])
            self.assertEqual(data["variant"], "rows")
            self.assertIn(
                "Tentative target IDs in this passage: ZZ-73.",
                first["payload"]["messages"][-1]["content"],
            )
            self.assertFalse(any("record_hint" in s for s in rows(t, "send")[-3:]))
            self.assertFalse(rows(t, "note"))

    def test_owner_and_planner_scope_apply_to_text_fallback(self):
        for instruction in ("LOOKUP inventory.txt for BX-40.", "Find BX-40. Use only labels.txt."):
            draft = tree.DRAFT.replace("Check updates.", instruction)
            t = tree.TreePlanning.submit(
                self,
                [draft] + GOOD,
                enabled=False,
                plan=True,
                shared_pool=True,
                execute=True,
                goal="Use the attached files. Give the label and count for the selected order.",
            )
            self.assertEqual(t["outcome"], "completed")
            self.assertTrue(rows(t, "owner_suggestion"))
            self.assertNotIn("Tentative planner matches", str(rows(t, "send")))

    def test_earlier_queue(self):
        intake = submission.intake

        def v3(store, origin, goal, **options):
            options["communication_version"] = 3
            return intake(store, origin, goal, **options)

        with patch.object(submission, "intake", v3):
            t = self.submit(plan=True)
        self.assertEqual(t["outcome"], "completed")
        self.assertFalse(rows(t, "record_candidates"))
        self.assertIn("Tentative planner matches", str(rows(t, "send")))
        self.assertFalse(any("record_hint" in s for s in rows(t, "send")))

    def test_hint_yields_to_lookup_and_preserves_receipts(self):
        for size, variant in [(15200, "ids"), (15800, "rows")]:
            with patch("myrmia.documents.active_window", return_value=size):
                t = self.submit()
            self.assertEqual(t["outcome"], "completed")
            first, second = rows(t, "send")[:2]
            self.assertEqual(first["record_hint"]["variant"], variant)
            self.assertNotIn("record_hint", second)
            a, b = (s["payload"]["messages"] for s in (first, second))
            self.assertIn("Tentative target", a[-1]["content"])
            self.assertEqual(b[-3]["content"], a[-1]["content"].split("\nTentative target")[0])
            self.assertIn("ZZ-73", b[-1]["content"])
            self.assertEqual(second["payload"]["max_tokens"], 512)


class LinkScope(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.session = s = Mock(root=Path(folder.name) / "sources")
        self.data = "part\tamount\r\nAA-40\t€9\r\nZZ-73\t10\r\nZZ-73\t15\r\nZZ-730\t2\r\n"
        s.files = project.snapshot(
            s.root,
            [
                ("data.tsv", self.data.encode()),
                (
                    "map.csv",
                    b'order,part,note\n"BX-40","ZZ-73","test, sample"\nAX-10,AA-40,more\nZZ-73,AA-40,chain\n',
                ),
            ],
        )
        self.events = {"assignment": [{"data": {"fields": {"subtasks": []}}}]}
        s.events.side_effect = lambda kind: self.events.get(kind, [])
        s.current_source_events.side_effect = s.events.side_effect
        s.request = {"goal": "Find BX-40. LOOKUP AX-10.", "options": {}}
        self.meta = {"document_file": "data.tsv", "document_start": 0}

    def hints(self, passage=None, selection=None, notes=()):
        return record_links.hints(
            self.session, self.meta, self.data if passage is None else passage, selection, notes
        )

    def test_duplicate_rows_one_hop_exact_fields_and_scope(self):
        (text, info), _ = self.hints()
        self.assertEqual(info["identifiers"], ["ZZ-73"])
        self.assertEqual(info["rows"], [3, 4])
        self.assertIn("ZZ-73\\t10", text)
        self.assertIn("ZZ-73\\t15", text)
        self.assertNotIn("ZZ-730", text)
        self.assertNotIn("BX-40", text)
        self.assertNotIn("AA-40", text)
        self.assertNotIn("test, sample", text)
        self.assertLessEqual(len(text.encode()), 1536)

    def test_cut_and_modified_passages(self):
        before, rest = self.data.split("ZZ-73", 1)
        self.meta["document_start"] = len(before.encode())
        self.assertFalse(self.hints("ZZ-73\t1"))
        self.assertFalse(self.hints("ZZ-73\t90"))
        self.assertEqual(self.hints("ZZ-73" + rest)[0][1]["rows"], [3, 4])
        self.meta["document_start"] += 1
        self.assertFalse(self.hints("Z-73\t10"))

    def test_large_table_keeps_filtered_direct_hint_without_scan(self):
        self.events["owner_suggestion"] = [
            {"data": {"instructions": "Find ZZ-73. LOOKUP costs.csv for AA-40."}}
        ]
        with patch.object(record_links, "MAX_BYTES", 10), patch.object(project, "read") as read:
            self.assertFalse(self.hints())
            read.assert_not_called()
            self.assertIn("ZZ-73", self.meta["planner_matches"])
            self.assertNotIn("AA-40", self.meta["planner_matches"])

    def test_limits_and_integrity(self):
        with patch.object(record_links, "MAX_BYTES", 10), patch.object(project, "read") as read:
            self.assertFalse(self.hints())
            read.assert_not_called()
        (self.session.root / "1").write_bytes(b"replacement")
        self.assertFalse(self.hints())

    def test_restrictions_precede_access(self):
        with patch.object(project, "read") as read:
            self.assertFalse(self.hints(selection={0}))
            self.assertFalse(self.hints(notes=["revised"]))
            self.events["owner_suggestion"] = [
                {"data": {"instructions": "Use BX-40.", "check": "Use only data.tsv."}}
            ]
            self.assertFalse(self.hints())
            self.events.pop("owner_suggestion")
            self.events["source_selection"] = [{"data": {"changed": False}}]
            self.assertFalse(self.hints())
            self.events.pop("source_selection")
            self.events["assignment"][0]["data"]["fields"]["subtasks"] = ["part"]
            self.assertFalse(self.hints())
            read.assert_not_called()

    def test_no_partial_echo_or_malformed_table(self):
        s = self.session
        self.data = "item\tcount\n" + "ZZ-73\t12\n" * 9
        s.files = project.snapshot(s.root.parent / "duplicate", [("data.tsv", self.data.encode())])
        s.root = s.root.parent / "duplicate"
        s.request["goal"] = "Find ZZ-73."
        [(text, info)] = self.hints()
        self.assertEqual(info["variant"], "ids")
        self.assertEqual(info["count"], 9)
        self.assertNotIn("count", text)
        self.assertFalse(record_links.table(b"id,val\nAA-91,2,3", ","))
        self.assertFalse(record_links.codes("Jan-22 2020-22 BX-400-part"))

    def test_owner_directives_and_dotted_names(self):
        self.assertEqual(
            list(record_links.codes("Find AB-99. LOOKUP inventory.csv for BX-40. Then CD-18.")),
            ["AB-99", "CD-18"],
        )
        self.assertFalse(record_links.codes("BX-40.2 test.BX-40 BX-40.csv"))
        for raw in (
            b"BX-40,AA-50\nBX-41,BB-77\n",
            b'id,key,note\nBX-41,BB-77,st"ray',
            b'id,key,note\nBX-41,BB-77,"two\nlines"',
            b"id, \nBX-41,BB-77",
        ):
            self.assertFalse(record_links.table(raw, ","))
