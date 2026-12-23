"""Check bounded paragraph associations outside the publication and quote machinery."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from benchmarks.field_return.report import rows
from myrmia import passage_links as links
from myrmia import documents
from tests.test_live_planning import live, simulate, study


def task(notes, window=262144):
    return {
        "source_notes": notes,
        "goal": "Which region had the largest count?",
        "context_window": window,
    }


class Links(TestCase):
    def test_ids_and_line_endings(self):
        body = "[Ref-11] First. Again.\r\n[Part23] Again.\r\n[E6] Other."
        files = {"sub/résumé.txt": body}
        notes = "résumé.txt:1 Again.\nrésumé.txt:2 Again.\nrésumé.txt:3 [E6] Other."
        self.assertEqual(
            links.associations(files, notes),
            {"résumé.txt:1": "[Ref-11]", "résumé.txt:2": "[Part23]"},
        )
        self.assertFalse(links.associations({**files, "résumé.txt": body}, notes))

    def test_no_association(self):
        for body in (
            "[ID9] Word.\n[id9] Duplicate.",
            "[ID9] [S7] Word.",
            "[xx] Word.",
            "[12] Word.",
            "[ID9]Word.",
            "[ID9] First\nWord.",
            "Header.\n[ID9] Word.",
        ):
            with self.subTest(body=body):
                self.assertFalse(links.associations({"x.md": body}, "x.md:1 Word."))
        for line in (
            "x.md:0 Word.",
            "x.md:2 Word.",
            "x.md:-1 Word.",
            "x.md:1 Heading — Word.",
            "x.md:1 Word. More.",
        ):
            self.assertFalse(links.associations({"x.md": "[ABC1] Word.\nMore."}, line))
        files = {"x.csv": "[ID9] Word.", "x.tsv": "[ID9] Word."}
        self.assertFalse(links.associations(files, "x.csv:1 Word.\nx.tsv:1 Word."))
        labels = {"x.md": "[ID9] Word."}
        self.assertFalse(links.block(task("Requested record excerpts\nx.md:1 Word."), labels))
        for goal in ("Give the exact commands to run.", "List exact commands."):
            self.assertTrue(documents.EXACT_COMMANDS.search(goal))
            self.assertFalse(links.block(dict(task("x.md:1 Word."), goal=goal), labels))

    def test_map_limits(self):
        files = {"x.md": "\n".join(f"[Q{i}] Match." for i in range(1, 71))}
        lines = [f"x.md:{i} Match." for i in range(1, 71)]
        extra = links.block(task("\n".join(lines)), files)
        self.assertLessEqual(len(extra.encode()), 512)
        entries = extra.removeprefix(links.HEADER).strip().splitlines()
        self.assertLess(len(entries), 70)
        self.assertEqual(entries, [f"x.md:{i} → [Q{i}]" for i in range(1, len(entries) + 1)])
        first = links.block(task(lines[0]), files)
        window = 4 * (3200 + len(first.encode()))
        self.assertFalse(links.block(task(lines[0], window - 1), files))
        self.assertEqual(links.block(task(lines[0], window), files), first)
        self.assertEqual(links.block(task(lines[0], window + 1), files), first)

    def test_never_shrink_reserve_or_count_the_map_as_a_quote(self):
        t = task("x.md:1 Matches.")
        extra = links.block(t, {"x.md": "[AB9] First. Matches."})
        m = {
            "role": "user",
            "content": "x" * 15400 + documents.evidence(t) + "\ncommand instructions",
        }
        payload = {"messages": [m], "max_tokens": 512, "tools": [{"name": "lookup"}]}
        original = json.dumps(payload)
        out = links.fit(payload, (documents.evidence(t), extra), t["context_window"])[0]
        self.assertEqual(json.dumps(payload), original)
        self.assertEqual(out["tools"], payload["tools"])
        self.assertEqual(out["max_tokens"], 512)
        self.assertIn(extra, out["messages"][0]["content"])
        limit = links._request_bytes(out["messages"], out) + 512 + 144
        self.assertIs(links.fit(payload, (documents.evidence(t), extra), limit - 1)[0], payload)
        self.assertEqual(links.fit(payload, (documents.evidence(t), extra), limit)[0], out)
        self.assertEqual(links.fit(payload, (documents.evidence(t), extra), limit + 1)[0], out)
        repeated = dict(payload, messages=[m, m])
        self.assertIs(
            links.fit(repeated, (documents.evidence(t), extra), t["context_window"])[0], repeated
        )
        self.assertTrue(
            documents.quote_error(
                'PASS x.md:1 "[AB9]" "Blue" "15"', "Blue 15", t["source_notes"], minimum=2
            )
        )

    def test_scripted_requests(self):
        make = study.qasper.Packet
        body = (
            "[A17] "
            + ("Introductory detail. " * 13)
            + "Blue count 15 units.\n\n"
            + "Other material.\n" * 3100
        )

        def packet(prompt, _, *args):
            return make(prompt, body, *args)

        original = live.Accounting.__init__
        delivered = []

        def wrap(wire):
            original(wire)
            post = wire.post

            def scripted(url, payload, **kwargs):
                revised = links.fit(payload, (documents.evidence(t), extra), t["context_window"])[0]
                if revised is not payload:
                    delivered.append(revised)
                return post(url, revised, **kwargs)

            wire.post = scripted

        with (
            TemporaryDirectory() as tmp,
            patch.object(study.qasper, "Packet", side_effect=packet),
            patch.object(live.Accounting, "__init__", wrap),
        ):
            path = Path(tmp) / "paper.txt"
            path.write_text(body)
            goal = "What is the count for Blue?\n\n" + study.qasper.CONTRACT
            t = task(documents.excerpts([path], goal, 3200))
            extra = links.block(t, {"paper.txt": body})
            self.assertIn("paper.txt:1 → [A17]", extra)
            case = Path(tmp) / "case"
            case.mkdir()
            source, data = simulate(case, "A")
            self.assertEqual(source.prompt, goal)
            self.assertEqual(len(delivered), 2)
            sends = rows(data["trace"]["events"], "send")
            for send, actual in zip(sends[-2:], delivered, strict=True):
                request = send["payload"]
                updated = links.fit(request, (documents.evidence(t), extra), t["context_window"])[0]
                self.assertEqual(updated, actual)
                self.assertNotEqual(updated, request)
                text = updated["messages"][0]["content"]
                self.assertEqual(text.replace(extra, ""), request["messages"][0]["content"])
                self.assertEqual(updated["max_tokens"], request["max_tokens"])

    def test_ambiguous_ids_and_structured_text(self):
        for body, entry in [
            ("[AB1] Blue | 15", "1 Blue | 15"),
            ("[AB1] Blue\t15", "1 Blue"),
            ("~~~text\r[AB1] Blue\n~~~", "2 Blue"),
            ("[AB1] Blue", "1 AB1"),
            ("[AB1] First. [2B] Second.", "1 Second."),
            ("[AB1] First. [B2.1] Second.", "1 Second."),
            ("[AB1] First. [ref 12] Second.", "1 Second."),
            ("[AB1] First.\r\n[B2] [AB1] Second.", "1 First."),
            ("[AB1] Blue" + "X" * 1048576, "1 Blue"),
        ]:
            with self.subTest(entry=entry):
                self.assertFalse(links.associations({"x.txt": body}, "x.txt:" + entry))
        proof = 'PASS x.md:1 "[AB9]" "Blue" "15"'
        self.assertIn(
            "absent from the cited source",
            documents.quote_error(proof, "Blue 15", "x.md:1 Matches.", minimum=2),
        )
        self.assertIsNone(documents.quote_error(proof, "Blue 15", "x.md:1 → [AB9]", minimum=2))

    def test_archived_totals(self):
        path = Path(__file__).resolve().parents[1] / "plans/allocation/passage-labels/results.json"
        for cohort in json.loads(path.read_text()).values():
            rows = cohort["cases"].values()
            for field, value in cohort["totals"].items():
                self.assertEqual(value, sum(r[field] for r in rows))
            self.assertGreaterEqual(cohort["distinct_restored"], 0.9 * cohort["distinct_missing"])
            self.assertGreaterEqual(cohort["totals"]["restored"], 0.9 * cohort["totals"]["missing"])
            for r in rows:
                self.assertLessEqual(r["map_bytes"], 512)
                self.assertLessEqual(r["inline_retained"], 3200)
                for label in ("writer", "reviewer"):
                    sends = [s for s in r["requests"] if s["role"] == label]
                    self.assertEqual(len(sends), r[label + "_sends"])
                    self.assertEqual(
                        sum(s["after"] - s["before"] for s in sends), r[label + "_bytes"]
                    )
