"""Guarantees concern byte-level retrieval, independent of any semantic grader."""

from io import BytesIO
from pathlib import Path
import random
from tempfile import TemporaryDirectory
import unittest

from myrmia import Client, DocumentOptions, Job, extract_value, find_exact
from myrmia.exact import BLOCK, matches, chunks, result_page
from myrmia.board import add_trace_edges


class ExactTests(unittest.TestCase):
    def test_every_boundary_and_overlap(self):
        for length in [1, 2, 3, 4, 9, 256, 257, 4097, 2 * BLOCK + 17]:
            needle = "x" * (length - 1) + "y"
            text = b"xxxy" + b"?" * (BLOCK - 6) + needle.encode() * 2 + b"?"
            for block in (197, 4096, BLOCK):
                found = list(
                    matches("a", (text[i : i + block] for i in range(0, len(text), block)), needle)
                )
                expected = []
                pos = 0
                while (hit := text.find(needle.encode(), pos)) >= 0:
                    expected.append(hit)
                    pos = hit + 1
                self.assertEqual([r["start"] for r in found], expected)
        raw = b"a" * 9000
        page = result_page(matches("a", [raw[:5000], raw[5000:]], "aaa"), 8970)
        self.assertEqual(page["total"], 8998)
        self.assertEqual(page["rows"][0]["start"], 8970)
        self.assertEqual(page["rows"][-1]["start"], 8989)

    def test_random_multibyte_partitions_match_contiguous_bytes(self):
        rng = random.Random(37)
        text = "".join(rng.choices("🍊漢aA\n", k=10000))
        raw = text.encode()
        for _ in range(25):
            step = rng.randint(1, 3000)
            start = rng.randrange(len(text) - 20)
            term = text[start : start + rng.randint(1, 20)]
            results = list(
                matches("file", (raw[i : i + step] for i in range(0, len(raw), step)), term)
            )
            expected = [i for i in range(len(raw)) if raw.startswith(term.encode(), i)]
            self.assertEqual([r["start"] for r in results], expected)
            for r in results:
                self.assertTrue(raw[r["excerpt_start"] :].startswith(r["text"].encode()))
                self.assertEqual(raw[r["start"] : r["end"]], term.encode())

    def test_distinct_files_and_value_contract(self):
        with TemporaryDirectory() as folder:
            a, b = Path(folder, "a"), Path(folder, "b")
            a.write_bytes(b"end")
            b.write_bytes(b"start KEY=" + "猫".encode() * 50000 + b"<END>")
            self.assertFalse(list(find_exact([a, b], "endstart")))
            self.assertEqual(extract_value([a, b], "KEY=", until="<END>"), "猫" * 50000)
            with self.assertRaisesRegex(ValueError, "missing"):
                extract_value([a, b], "key=")
            with self.assertRaisesRegex(ValueError, "delimiter"):
                extract_value(b, "KEY=")
            a.write_bytes(b"KEY=secret\n")
            with self.assertRaisesRegex(ValueError, "Ambiguous"):
                extract_value([a, b], "KEY=")
            with self.assertRaises(ValueError):
                list(find_exact(a, ""))
            with self.assertRaisesRegex(ValueError, "ended"):
                list(chunks(BytesIO(b"short"), length=8))

    def test_quote_survives_lossy_summaries_and_crosses_pages(self):
        def answer(request):
            if request.meta["section"]:
                return "Irrelevant notes."
            return "green" if "secret signal = green" in request.prompt else "unknown"

        with TemporaryDirectory() as folder, Client(folder, repair_limit=0) as client:
            job = Job(
                'Read the value of "secret signal".',
                client.scripted("reader", answer),
                "green",
                filename="answer.txt",
                files={"report": "x" * 4093 + "secret signal = green" + "?" * 6200},
                documents=DocumentOptions(context=4096, evidence_fraction=0.60, summary_bytes=400),
                max_calls=100,
            )
            run = client.submit(job).wait(20)
            self.assertEqual(run.status, "completed", run.snapshot()["run"]["error"])
            self.assertEqual([r["start"] for r in run.find_exact("secret signal")], [4093])
            self.assertEqual(len(next(run.find_exact("x" * 4000))["text"]), 4093 + 67)
            state = run.snapshot()
            add_trace_edges(client._store, state, run.id)
            root = next(t for t in state["tasks"] if not t["parent_id"])
            self.assertTrue(
                any("Quote “secret signal”" in link["labels"] for link in root["source_links"])
            )
            history = run.trace(consumer=root["id"])["rows"]
            quote = next(row["detail"] for row in history if row["kind"] == "quote")
            self.assertEqual((quote["hits"], quote["shown"]), (1, 1))
            with client._store.atomic():
                client._store._conn.execute(
                    "DELETE FROM source_pages WHERE run=? AND seq=2", (run.id,)
                )
            with self.assertRaisesRegex(ValueError, "incomplete"):
                list(run.find_exact("absent"))
