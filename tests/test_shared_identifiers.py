"""Selection, isolation and delivery when two source tables share a primary ID."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from myrmia import project, source_targets, submission
from tests import test_tree_planning as tree
from tests.test_tree_planning import rows

GOAL = "For each item in list.txt, compare stock.csv and sales.tsv."
FILES = {
    "list.txt": "BX-40\r\nBX-20\r\n",
    "stock.csv": "item_id,color\nBX-20,Red\nBX-40,Blue\n",
    "sales.tsv": "item_id\tunits\nBX-40\t15\nBX-20\t30\n",
}


class IndependentTables(TestCase):
    def select(self, files=FILES, goal=GOAL, *, version=8, check=None, scope=None, tamper=False):
        with TemporaryDirectory() as folder:
            root = Path(folder) / "files"
            session = Mock(
                root=root,
                request=dict(goal=goal, options=dict(communication_version=version, check=check)),
            )
            session.files = project.snapshot(
                root, [(name, text.encode()) for name, text in files.items()]
            )
            session.events.side_effect = lambda k: (
                [dict(data=dict(fields=dict(subtasks=[])))] if k == "assignment" else []
            )
            session.current_source_events.return_value = []
            if tamper:
                (root / "2").write_bytes(b"other")
            return source_targets.match(session, scope)

    def test_each_selected_directly(self):
        for files in [FILES, dict(reversed(FILES.items()))]:
            for goal in (
                GOAL,
                "For the items in list.txt, compare stock.csv and sales.tsv.",
                "Which items on the garden center’s delivery list (list.txt) sold? Use stock.csv and sales.tsv.",
            ):
                selected = self.select(files, goal)
                self.assertEqual(selected.keys, ["BX-40", "BX-20"])
                self.assertIsNone(selected.links)
                for name in ("sales.tsv", "stock.csv"):
                    local = selected.reader(dict(document_file=name, document_start=0), FILES[name])
                    self.assertEqual(local[0][1]["linked"], {})
                    self.assertTrue(local[0][1]["source"]["parallel"])
                    self.assertEqual(local[0][1]["source"]["file"], list(files).index("list.txt"))
                block, info = selected.owner(None)
                self.assertEqual(len(info["source_evidence"]["rows"]), 4)
                self.assertIn("BX-40,Blue", block)
                self.assertIsNone(selected.owner(("x" * 3072, [])))
                self.assertEqual(
                    selected.reader(dict(document_file="sales.tsv", document_start=0), "bad"), []
                )
        self.assertIsNone(self.select(version=7))
        self.assertIsNone(self.select(scope={0, 1}))
        self.assertIsNone(self.select(tamper=True))

    def test_existing_link_eligibility_unchanged(self):
        self.assertFalse(source_targets.ambiguous("Compare BX-40. Do not write report.pdf."))
        self.assertTrue(source_targets.ambiguous("Compare BX-40. Do not use stock.csv."))

    def test_scope_and_selection(self):
        for goal in (
            "Use stock.csv and sales.tsv. list.txt describes items.",
            "Use stock.csv and sales.tsv. list.txt lists cancelled items. Report the remaining items.",
            GOAL + " Omit BX-20.",
            GOAL + " Skip cancelled entries.",
            GOAL + " Compare archive/stock.csv.",
            GOAL + " Compare reference.xlsx.",
            GOAL + " No red. Give counts.",
            GOAL + " Return all but red.",
            GOAL + " Return colors. Blue items.",
            GOAL + " Return colors; blue items.",
            "I previously asked for each item in list.txt. Now compare all items in stock.csv and sales.tsv.",
            GOAL + " Blue items are out of scope.",
            GOAL.replace("item in", "item missing in"),
            GOAL + " Limit the result to the first ID.",
            GOAL + " Disregard the last ID.",
            GOAL + " Leave the second item out.",
            GOAL + " Use just the second item.",
            GOAL + " Limit your comparison to blue items.",
            GOAL + " Include _BX-50_ too.",
            GOAL.replace("list.txt", "list.txt or others.txt"),
            GOAL + " Use list.txt.",
            GOAL.replace("stock.csv", "path/stock.csv"),
            GOAL.replace("sales.tsv", "SALES.tsv"),
            GOAL.replace("list.txt", "list.txt.old"),
            GOAL + " LOOKUP some other records.",
        ):
            with self.subTest(goal=goal):
                self.assertIsNone(self.select(goal=goal))
        self.assertIsNone(self.select(check="Omit BX-20. Only report active orders."))
        self.assertTrue(self.select(check="Use short lines."))

    def test_selection_position_is_independent_of_entity(self):
        orders = {k: v.replace("item_id", "order_id") for k, v in FILES.items()}
        ask = GOAL.replace("item", "order")
        self.assertIsNotNone(self.select(orders, ask))
        for restriction in (
            "Exclusions: the first order.",
            "Use the last order.",
            "Exclusions: blue orders.",
        ):
            self.assertIsNone(self.select(orders, ask + " " + restriction))

    def test_alias_after_hyphen(self):
        files = {k.replace("stock.csv", "stock-.csv"): v for k, v in FILES.items()}
        goal = GOAL.replace("stock.csv", "stock-.csv")
        self.assertIsNotNone(self.select(files, goal))
        self.assertIsNone(self.select(files, goal + " Compare archive/stock-.csv."))

    def test_invalid_keys_and_headers(self):
        for changes in (
            {"list.txt": "Header\nBX-40\nBX-20\n"},
            {"list.txt": "BX-20\nBX-40\nBX-40\n"},
            {"list.txt": "BX-20\nBX-50\n"},
            {"extra.txt": "Other"},
            {"stock.csv": FILES["stock.csv"] + "BX-20,Blue\n"},
            {"stock.csv": FILES["stock.csv"] + "x,White\nx,Black\n"},
            {"stock.csv": FILES["stock.csv"] + ",White\n"},
            {"stock.csv": FILES["stock.csv"].replace("color", "Units")},
            {"stock.csv": FILES["stock.csv"].replace("item_id", "item_ID")},
            {k: v.replace("item_id", "id") for k, v in FILES.items()},
        ):
            with self.subTest(changes=changes):
                self.assertIsNone(self.select({**FILES, **changes}))

    def test_ordinary_send_boundaries(self):
        files = FILES.copy()
        files["stock.csv"] += "".join(f"ZX-{n},Orange\n" for n in range(100, 800))
        files["sales.tsv"] += "".join(f"ZX-{n}\t10\n" for n in range(100, 800))
        intake = submission.intake

        def old(*args, **options):
            return intake(*args, **dict(options, communication_version=7))

        def run(plan, check=None, goal=GOAL):
            answers = ([tree.DRAFT] if plan else []) + ["Blue 15"] * 5 + ['PASS "Blue" "15"']
            return tree.TreePlanning.submit(
                self,
                answers,
                enabled=False,
                shared_pool=True,
                plan=plan,
                execute=True,
                files=files,
                goal=goal,
                check=check,
            )

        request = (
            "Can you check which items on the shop’s order list (list.txt) qualify for a bonus? "
            "We offer a bonus when the order is at least $10 and the quantity is above 4. "
            "Use stock.csv and sales.tsv to write a short note with the color, units and decision for each item."
        )
        positive = run(False, goal=request)
        self.assertTrue(rows(positive, "source_candidates"))
        for plan in (True, False):
            t = run(plan)
            sends = rows(t, "send")
            self.assertEqual(len(sends), 6 + int(plan))
            self.assertEqual(t["balance"]["uncommitted"], 16 - len(sends))
            self.assertEqual([s["role"]["kind"] for s in sends[-2:]], ["integrate", "verify"])
            for s in sends[-2:]:
                self.assertEqual(len(s["source_evidence"]["rows"]), 4)
                self.assertEqual(s["source_evidence"]["lines"], [1, 2])
                for name in ("stock.csv", "sales.tsv"):
                    header, *records = FILES[name].splitlines()
                    for line in records:
                        self.assertIn(
                            json.dumps([name, header, line]),
                            s["payload"]["messages"][-1]["content"],
                        )
            for send in sends:
                if hint := send.get("record_hint"):
                    self.assertEqual(hint["source"]["lines"], [1, 2])
                    for i, name in enumerate(("stock.csv", "sales.tsv"), 1):
                        for line in FILES[name].splitlines()[1:]:
                            self.assertEqual(
                                line in send["payload"]["messages"][-1]["content"],
                                hint["file"] == i,
                            )

            self.assertEqual(
                [s["record_hint"]["file"] for s in sends if s.get("record_hint")], [1, 2]
            )
        with patch.object(submission, "intake", old):
            self.assertFalse(rows(run(False), "source_candidates"))
        for goal in (
            GOAL.replace("item in", "item missing in"),
            GOAL + " Disregard the last ID.",
            GOAL + " Compare archive/stock.csv.",
            GOAL.replace("sales.tsv", "sales.tsv~"),
            "I previously asked for each item in list.txt. Now compare all items in stock.csv and sales.tsv.",
            *(
                GOAL[:-1] + sep + "red items are out of scope."
                for sep in [". ", ", but ", "; ", " and "]
            ),
        ):
            restricted = run(False, goal=goal)
            self.assertFalse(rows(restricted, "source_candidates"))
            self.assertNotIn("parallel", str(rows(restricted, "record_candidates")))
        restricted = run(False, check="Omit BX-20. Only report active orders.")
        self.assertFalse(rows(restricted, "source_candidates"))
        self.assertNotIn("parallel", str(rows(restricted, "record_candidates")))
