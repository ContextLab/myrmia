"""E4. Resolve request clauses before there is any fact table or worker."""

from dataclasses import replace
import unittest

from benchmarks import task_cases as cases
from myrmia import task_logic as logic, task_intent as intent


def read(text, n=7):
    raw = text.encode()
    return intent.discover(raw[k : k + n] for k in range(0, len(raw), n))


def expected(name, *steps):
    return logic.Goal(name, ("path", *(("edge", edition, label) for label, edition in steps)))


class Intent(unittest.TestCase):
    def test_frozen_independent_readings(self):
        for case in cases.readings():
            for text in case.wording:
                spec = read(text)
                self.assertEqual(spec.goal, expected(*case.goal))
                self.assertEqual(spec.status, "defined")
                self.assertTrue(intent.verify([text.encode()], spec))
                self.assertEqual(spec.contrasts[0].step, 2)
                self.check_contrast(spec.contrasts[0])
                self.assertEqual(spec.contrasts[0].left, spec.goal)
                self.assertNotEqual(spec.contrasts[0].right, spec.goal)
                self.assertEqual(
                    spec.contrasts[0].right,
                    expected(*cases.readings()[0 if len(case.wording) == 1 else -1].goal),
                )

    def check_contrast(self, contrast):
        self.assertNotEqual(*contrast.predictions)
        for goal, label in zip((contrast.left, contrast.right), contrast.predictions):
            self.assertEqual(logic.execute(goal, (contrast.facts,)).answer, label)
        self.assertEqual(len(contrast.facts), len(contrast.left.relation) - 1)

    def test_keywords_as_identifiers(self):
        for word in ("by", "follow", "then", "and", "in", "edition", "every", "endpoint", "from"):
            query = expected(word, ("a", 1), (word, 1), ("c", 1))
            for text in [
                f"Return everyone reached from {word} by a then {word} then c in edition 1",
                f"In edition 1, from {word} follow a then {word} then c and return every endpoint",
                f"From {word} follow a in edition 1 then {word} in edition 1 then c in edition 1 and return every endpoint",
            ]:
                with self.subTest(text=text):
                    self.assertEqual(read(text).goal, query)

    def test_exception_across_many_pages_and_implicit_subject(self):
        text = (
            "For step 2 use edition 7.\n"
            + "Use edition 3. " * 3200
            + "\tStart at Zoë.\nFollow writes then writes then edits and return every endpoint."
        )
        full = read(text, len(text) * 2)
        self.assertEqual(full.goal, expected("Zoë", ("writes", 3), ("writes", 7), ("edits", 3)))
        self.assertEqual(len(full.clauses), 3203)
        self.assertEqual(full, read(text, 1))
        self.check_contrast(full.contrasts[0])
        self.assertEqual(full.clauses[0].kind, "override")
        raw = text.encode()
        for item, excerpt in zip(full.clauses, text.split(".")):
            self.assertEqual(raw[item.begin : item.end].decode(), excerpt.strip())
        changed = read(text.replace("edition 7", "edition 4"))
        self.assertNotEqual(changed.goal, full.goal)
        self.assertEqual(changed, read(text.replace("edition 7", "edition 4"), 97))
        reordered = read(
            "Follow writes then writes then edits and return every endpoint. Start at Zoë. Use edition 3. For step 2 use edition 7."
        )
        self.assertEqual(reordered.goal, full.goal)
        self.assertNotEqual(reordered.digest, full.digest)

    def test_one_fact_per_disputed_step(self):
        spec = read(
            "Use either edition 1 or edition 2. The selected edition is 2. From Ada follow edits then edits then edits and return every endpoint. For step 3 use edition 4."
        )
        self.assertEqual(spec.status, "defined")
        probes = tuple(spec.contrasts[0].local())
        self.assertEqual([c.step for c in probes], [1, 2])
        for probe in probes:
            self.check_contrast(probe)
            self.assertEqual(len(probe.facts), 1)
            for goal in (probe.left, probe.right):
                self.assertEqual(logic.execute(goal, ((),)).answer, ())

    def test_choices_need_an_independent_definition(self):
        text = "Use either edition 2 or edition 4. From Lou follow writes then films and return every endpoint. For step 1 use edition 1."
        spec = read(text)
        self.assertEqual(spec.status, "ambiguous")
        self.assertIsNone(spec.goal)
        self.assertEqual(
            spec.readings, tuple(expected("Lou", ("writes", 1), ("films", x)) for x in (2, 4))
        )
        self.assertIn("2 or 4", spec.question)
        self.assertIn("step 2", spec.question)
        self.check_contrast(spec.contrasts[0])
        self.assertEqual(spec.contrasts[0].step, 2)
        changed = read(text + " The selected edition is 4.")
        self.assertEqual(changed.readings, spec.readings)
        self.assertEqual(changed.goal, spec.readings[1])
        self.assertNotEqual(changed.digest, spec.digest)
        for extra in [
            "The selected edition is 8.",
            "Use edition 2.",
            "The selected edition is 4. The selected edition is 2.",
        ]:
            self.assertEqual(read(text + extra).status, "conflict")

    def test_no_cherry_picking(self):
        core = "In edition 7, from André follow writes then edits and return every endpoint"
        for extra in [
            "Use edition 1",
            "Start at Paul",
            "For step 3 use edition 3",
            core,
            "The selected edition is 7",
            "For step 1 use edition 3. For step 1 use edition 4",
        ]:
            with self.subTest(extra=extra):
                spec = read(core + ". " + extra)
                self.assertEqual(spec.status, "conflict")
                self.assertIsNone(spec.goal)
                self.assertTrue(spec.question)
        for text in [
            "",
            "Start at Zoë.",
            "Follow edits and return every endpoint",
            "Use edition 3. Follow edits and return every endpoint",
            "From Zoë follow edits and return every endpoint",
        ]:
            self.assertEqual(read(text).status, "missing")
        for text in [
            "No.",
            core + "!",
            "Disregard the first sentence. " + core,
            core + "..",
            core + ". Except Fred.",
            core + ".\x00",
            core + ".\u200b",
            "Use edition -1",
            "Use edition " + "8" * 5000,
            "From X follow writes in edition 1 then edits and return every endpoint",
        ]:
            with self.subTest(text=text[:80]):
                spec = read(text)
                self.assertEqual(spec.status, "unassigned")
                self.assertIsNone(spec.goal)
                self.assertIn("unknown", [c.kind for c in spec.clauses])
        with self.assertRaises(ValueError):
            intent.discover([core.encode(), b"\xc3"])

    def test_colliding_identifiers_and_long_chain(self):
        text = (
            "In edition 1, from Noah follow "
            + " then ".join(["reads"] * 2001)
            + " and return every endpoint"
        )
        spec = read(text)
        self.assertEqual(len(spec.goal.relation), 2002)
        self.assertEqual(spec.contrasts[0].step, 2001)
        self.assertEqual(spec, read(text, 256))

    def test_type_and_provenance_replay(self):
        text = cases.readings()[0].wording[0].encode()
        spec = intent.discover([text])
        c = spec.clauses[0]
        p = spec.contrasts[0]
        for bad in [
            replace(spec, goal=replace(spec.goal, mode="count")),
            replace(
                spec,
                goal=replace(
                    spec.goal, relation=("path", ("edge", True, "writing"), ("edge", 1, "editing"))
                ),
            ),
            replace(spec, readings=()),
            replace(spec, clauses=(replace(c, begin=False),)),
            replace(spec, contrasts=(replace(p, predictions=((), ())),)),
        ]:
            with self.assertRaises(ValueError):
                intent.verify([text], bad)
        with self.assertRaises(ValueError):
            intent.verify([text + b" "], spec)
