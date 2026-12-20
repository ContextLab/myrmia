"""Evidence must come from the current answer or delivered original passages."""

import json
from pathlib import Path
import tempfile
from unittest.mock import patch

from myrmia import DocumentOptions
from tests.test_answer_checks import LinkedChat, QUESTION, CLEAR, BASIS
from tests.test_models import reply
from tests.test_rechecks import sends
from tests.test_support import prompt

HEADER = "| Source | Rate per Chair | Total |\n|--------|---------------|-------|\n"
A = "| Rental desk email | $7 | **$322** |"
B = "| Rental desk price sheet | $9 | **$414** |"
CHAIRS = HEADER + A + "\n" + B
ROWS = f'CASES "{A}" "{B}"'
STOCK = """|Team|Available|Per session|Remaining|
|---|---:|---:|---:|
|Arts|12|3|0|
|Books|16|2|0|"""
ARTS = "The Arts team is booked for 4 sessions at the tent."
BOOKS = "The Books team is scheduled for 8 sessions."
FILES = {"arts.txt": "Office schedule\n" + ARTS, "books.txt": BOOKS}
WHY = '"Bookings justify 4 and 8 sessions."'
PAIR = "EXCEPTION " + json.dumps([ARTS, BOOKS]) + " " + WHY
GOAL = "Use the schedules to show remaining stock."


def links(run):
    return [
        e["data"]["links"] for e in run.submission_trace()["events"] if e["kind"] == "review_links"
    ]


class EvidenceLinks(LinkedChat):
    def test_rows(self):
        catering = """| | Qty | Rate | Cost |
|---|---|---|---|
| Volunteer lunches | 36 | $12 | **$432** |

| Scenario | Volunteer Lunch Budget |
|---|---|
| **Combined order** (60 total qualifies for discount) | **$432** |
| **Separate orders** (36 alone doesn't qualify) | **$540** |"""
        for body in (CHAIRS, catering):
            a, b = body.splitlines()[-2:]
            raw = f'PASS CASES "{b}" "{a}" "{a}"'
            run = self.job(QUESTION, body, raw)
            self.assertEqual(run.artifacts()[0].read_text(), body)
            self.assertIn("entire", prompt(sends(run)[1]))
            self.assertEqual(
                links(run),
                [
                    [
                        dict(source="answer", line=i)
                        for i in (len(body.splitlines()), len(body.splitlines()) - 1)
                    ]
                ],
            )
            self.assertEqual(
                [e["detail"]["evidence"] for e in run.events() if e["type"] == "check"], [raw]
            )

    def test_partial(self):
        raw = 'PASS CASES "| Rental desk email | $7 |" "| Rental desk price sheet | $9 |" "Source"'
        with patch("myrmia.final_text.CURRENT", 3):
            self.assertTrue(self.job(QUESTION, CHAIRS, raw).artifacts())
        for bad in (
            raw,
            'PASS CASES "$322" "$414" "Source"',
            f'PASS {ROWS} "missing"',
            f'PASS {ROWS} "Source" FAIL',
        ):
            run = self.job(QUESTION, CHAIRS, bad)
            self.assertFalse(run.artifacts())
            self.assertFalse(links(run))

    def test_passages(self):
        for scoped in (False, True):
            for repair in (False, True):
                evidence = PAIR + ("\n" + BASIS.strip() if scoped else "")
                raw = (
                    evidence + '\nPASS\n1 FIXED "Books"'
                    if repair
                    else "PASS " + evidence.replace("\n", " ") + ' "Team"'
                )
                prior = (STOCK.replace("Books", "Wrong"), "FAIL fix group") if repair else ()
                run = self.job(
                    CLEAR if scoped else GOAL,
                    *prior,
                    STOCK,
                    raw,
                    files=FILES,
                    documents=DocumentOptions(context=8192),
                )
                self.assertEqual(run.status, "completed", run.snapshot()["run"])
                self.assertIn("booked", prompt(sends(run)[-1]))
                self.assertEqual(len(links(run)[0]), 2)
                self.assertEqual(
                    [e["detail"]["evidence"] for e in run.events() if e["type"] == "check"][-1], raw
                )

    def test_timeout_boundary(self):
        for suffix, continues in ((".", False), ("?", True)):
            self.post.reset_mock()
            self.post.side_effect = [
                TimeoutError("Operation stopped before the protected remainder"),
                reply("Ready"),
                reply('PASS "Ready"'),
            ]
            try:
                self.client.ask(
                    "I’m checking our stock. We have 14 units. Show the balance" + suffix,
                    worker=self.worker,
                    max_calls=4,
                )
            except ValueError as exc:
                self.assertFalse(continues)
                self.assertIn("TimeoutError", str(exc))
            sub = self.client.submissions()[0]
            kinds = [e["kind"] for e in self.client.trace(sub["id"])["events"]]
            self.assertEqual(kinds.count("transport_error"), 1)
            self.assertEqual("discarded_plan" in kinds, continues)
            self.assertEqual(bool(sub["run_id"]), continues)
            self.assertEqual(self.post.call_count, 3 if continues else 1)

    def test_table_boundaries(self):
        from myrmia import review_links

        for bad in (
            CHAIRS.replace("$414", "€414"),
            CHAIRS.replace("$414", "$322.00"),
            CHAIRS.replace("price sheet", "email"),
            CHAIRS.replace("Total", "Unit Cost"),
            CHAIRS.replace("Source", "Qty"),
            CHAIRS.replace("$9 |", ""),
            CHAIRS + "\n" + A,
            CHAIRS + "\n\n" + CHAIRS,
            CHAIRS.replace(B, "\n" + HEADER + B),
            CHAIRS.replace("$9", "$9 | abc"),
            CHAIRS.replace("$322", "$322 per hour"),
        ):
            with self.subTest(body=bad):
                self.assertIsNone(review_links.rows(bad, bad.splitlines()[-2:]))
        run = self.job(QUESTION, CHAIRS, "FAIL clarify", CHAIRS, ROWS + '\nPASS\n1 FIXED "Source"')
        self.assertTrue(links(run))
        run = self.job(
            QUESTION,
            CHAIRS,
            "FAIL fix amount",
            CHAIRS.replace("322", "321"),
            ROWS + '\nPASS\n1 FIXED "Source"',
        )
        self.assertFalse(run.artifacts())
        self.assertFalse(links(run))

    def test_invalid_sources(self):
        raw = "PASS " + PAIR + ' "Team"'
        with patch("myrmia.final_text.CURRENT", 3):
            self.assertFalse(self.job(GOAL, STOCK, raw, files=FILES).artifacts())
        for value in (
            [ARTS],
            [BOOKS, ARTS],
            [ARTS, ARTS],
            [ARTS, BOOKS, ARTS],
            [ARTS, 3],
            [[ARTS], BOOKS],
            [ARTS[:14], BOOKS],
        ):
            self.assertFalse(
                self.job(
                    GOAL,
                    STOCK,
                    "PASS EXCEPTION " + json.dumps(value) + " " + WHY + ' "Team"',
                    files=FILES,
                ).artifacts()
            )
        for phrase in (
            "It is not true that " + ARTS,
            ARTS.replace("4", "8"),
            ARTS.replace("sessions", "rooms"),
            ARTS.replace("booked", "eligible"),
            ARTS.replace("Arts", "Books"),
            ARTS.replace("Arts", "Arts and Books"),
            ARTS.replace("is booked", "is not booked"),
            ARTS.replace("booked for", "booked for up to"),
            ARTS.replace(".", " unless cancelled."),
            ARTS + " " + ARTS,
            "Only stock is given.",
        ):
            with self.subTest(phrase=phrase):
                run = self.job(
                    GOAL,
                    STOCK,
                    raw.replace(
                        ARTS,
                        phrase if ARTS not in phrase and phrase != "Only stock is given." else ARTS,
                    ),
                    files=dict(FILES, **{"arts.txt": phrase}),
                )
                self.assertFalse(run.artifacts())
                self.assertFalse(links(run))
        for bad in (
            raw.replace("and 8", "and 9"),
            raw + ' "extra"',
            raw.replace("Team", "Absent"),
            raw.replace("PASS ", "FAIL "),
        ):
            self.assertFalse(self.job(GOAL, STOCK, bad, files=FILES).artifacts())

    def test_clipped_bytes(self):
        body = STOCK.replace("|Books", "|Music|20|5|0|\n|Books")
        with tempfile.TemporaryDirectory() as d:
            before = "Café. " * 1800
            text = before + ARTS + " " + BOOKS + " More. " * 2700
            Path(d, "notes.txt").write_text(text)
            start = len(before.encode())
            for offset, ok in ((start - 17, True), (start, False), (18000, False)):
                run = self.job(
                    GOAL,
                    'MYRMIA {"read":0,"offset":18000}',
                    body,
                    f'MYRMIA {{"read":0,"offset":{offset}}}',
                    "PASS " + PAIR + ' "Team"',
                    project=d,
                    documents=DocumentOptions(context=9600),
                    calls=6,
                )
                self.assertEqual(bool(run.artifacts()), ok, run.snapshot()["run"])
                if ok:
                    pair = links(run)[0]
                    self.assertEqual([x["row"] for x in pair], [1, 3])
                    self.assertEqual(
                        [text.encode()[x["start"] : x["end"]].decode() for x in pair], [ARTS, BOOKS]
                    )

    def test_review_controls(self):
        prose = "Shared 32 | Separate 36"
        raw = 'PASS CASES "Shared 32" "Separate 36" "Shared 32"'
        self.assertTrue(self.job(QUESTION, prose, raw).artifacts())
        for body in ("Source | Cost\n---|---\n" + prose, "| Shared 32 | Separate 36 |"):
            self.assertFalse(self.job(QUESTION, body, raw).artifacts())
        for header in ("Hourly Cost", "Daily Cost", "Total per Day"):
            self.assertFalse(
                self.job(
                    QUESTION, CHAIRS.replace("Total", header), f'PASS {ROWS} "Source"'
                ).artifacts()
            )
        for body in (
            CHAIRS.replace("Rate per Chair", "Currency").replace("$7", "EUR").replace("$9", "USD"),
            CHAIRS.replace("$7", "€7"),
        ):
            a, b = body.splitlines()[-2:]
            self.assertFalse(
                self.job(QUESTION, body, f'PASS CASES "{a}" "{b}" "Source"').artifacts()
            )
        for heading, ok in (
            ("Outdated schedule", False),
            ("Do not use this schedule", False),
            ("Community arts schedule", True),
        ):
            run = self.job(
                GOAL,
                STOCK,
                "PASS " + PAIR + ' "Team"',
                files={"a.txt": heading + "\n" + ARTS, "b.txt": BOOKS},
            )
            self.assertEqual(bool(run.artifacts()), ok)
        for label in ("Arts team", "The Arts", "Arts group"):
            run = self.job(
                GOAL,
                STOCK.replace("Books", label),
                "PASS " + PAIR.replace("Books", "Arts") + ' "Team"',
                files={"a.txt": ARTS, "b.txt": BOOKS.replace("Books", "Arts")},
            )
            self.assertFalse(run.artifacts())

    def test_mixed_approval(self):
        raw = "FAIL update the group. PASS " + PAIR + ' "Team"'
        run = self.job(GOAL, STOCK, raw, STOCK, PAIR + '\nPASS\n1 FIXED "Books"', files=FILES)
        self.assertEqual(len(sends(run)), 2)
        self.assertFalse(run.artifacts())
        self.assertFalse(links(run))
        for a, b in (("USD", "EUR"), ("usd", "eur"), ("dollars", "euros")):
            first, second = f"| Retail ({a}) | 322 |", f"| Flyer ({b}) | 414 |"
            body = f"| Source | Total |\n| --- | --- |\n{first}\n{second}"
            run = self.job(QUESTION, body, f'PASS CASES "{first}" "{second}" "Source"')
            self.assertFalse(run.artifacts())

    def test_quotes_are_not_an_explanation(self):
        for copy in (ARTS + " " + BOOKS, BOOKS + " " + ARTS, ARTS + " and " + BOOKS):
            raw = "PASS " + PAIR.replace(WHY, json.dumps(copy)) + ' "Team"'
            run = self.job(GOAL, STOCK, raw, files=FILES)
            self.assertFalse(run.artifacts())
            self.assertFalse(links(run))
