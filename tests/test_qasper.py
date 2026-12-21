import unittest
import json

from benchmarks.spending.qasper import render, prediction


class QasperTest(unittest.TestCase):
    def test_input_isolation(self):
        packet = render(
            dict(
                title="Title",
                abstract="Summary",
                full_text=[dict(section_name="Results", paragraphs=["one", "one"])],
                figures_and_tables=[dict(file="fig.png", caption="Caption")],
                qas=[dict(answer="PRIVATE")],
            ),
            "Which?",
        )
        self.assertNotIn("PRIVATE", str(packet))
        self.assertEqual(packet.text.count("one"), 2)
        self.assertTrue(packet.prompt.startswith("Which?"))

        def evidence(ids, **kw):
            raw = json.dumps(dict(answer="Unanswerable", evidence=ids))
            return prediction(packet, "q", raw, **kw)["predicted_evidence"]

        self.assertEqual(evidence([]), [])
        self.assertEqual(evidence(["E2", "E2", "E3"]), ["one"] * 3)
        self.assertEqual(evidence(["E4"]), ["FLOAT SELECTED: Caption"])
        actual = evidence(["E4", "E2", "unknown"], text_only=True)
        self.assertEqual(actual[0], "one")
        self.assertEqual(len(actual), 2)
        self.assertNotIn(actual[1], packet.references.values())
        self.assertTrue(evidence(["invented"], text_only=True))
        for bad in [
            None,
            "",
            "[]",
            "{}",
            '{"answer":"A","answer":"B","evidence":[]}',
            '{"answer":"A","evidence":[1]}',
        ]:
            self.assertIsNone(prediction(packet, "q", bad))
