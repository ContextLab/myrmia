"""Public controls. Private full-capture checks live in tests.step_browser."""

import json
import unittest

from benchmarks.step_view import intervals, matches, operations, render


def stopped_example(sent):
    """Synthetic view data only, never a recovered observation."""
    prompt = "Summarize </script><b>meeting</b>\r\n"
    role = dict(kind="solve", provider="local")
    balance = dict(ceiling=2, dispatched=int(sent), held=0, charged=0, uncommitted=2 - int(sent))
    step = dict(
        title="Attempt",
        model="requested model",
        role=role,
        node="Root task",
        identity="Identity unknown",
        messages=[dict(role="user", content=prompt)],
        reply=None,
        tools="None advertised.",
        matches=[],
        ranges=[],
        listed=[],
        record="Transport error recorded.",
        action="Stopped.",
        paths=[],
        service=0,
        storage="Unknown.",
        events=[],
        balance=balance,
    )
    return dict(
        title="Scripted control",
        prompt=prompt,
        files=[],
        setup=[],
        steps=[step] if sent else [],
        route="Scripted control",
        outcome=dict(
            type="Error", message="Transport error" if sent else "Missing attachment", elapsed=0
        ),
        balance=balance,
    )


class StepView(unittest.TestCase):
    def test_untrusted_prompt(self):
        for sent in (True, False):
            data = dict(control=stopped_example(sent))
            page = render(data)
            raw = page.split('id="guide">')[1].split("</script>")[0]
            self.assertNotIn("<", raw)
            self.assertEqual(json.loads(raw), data)

    def test_event_coverage(self):
        rows = [
            dict(raw=dict(kind=k), stream="submission")
            for k in ("setup", "send", "receive", "send", "transport_error")
        ]
        rows.insert(3, dict(raw=dict(type="dispatch"), stream="run"))
        self.assertEqual([len(g) for g in intervals(rows)], [1, 3, 2])
        self.assertEqual([len(g) for g in intervals(rows[:1])], [1])

    def test_matches_include_repeated_and_escaped_text(self):
        prior = [dict(receipt=dict(content='A\n"B"'))] * 2
        self.assertEqual(matches([dict(content=json.dumps('A\n"B"'))], prior), [1, 2])
        self.assertEqual(matches([dict(content="different")], prior), [])

    def test_final_turn_overrides(self):
        earlier = dict(content='Reply only MYRMIA {"list":0}')
        self.assertIn("List", operations([earlier]))
        self.assertIn(
            "without another request",
            operations([earlier, dict(content="Finish now without another request.")]),
        )
        with self.assertRaises(ValueError):
            operations([dict(content="unrecognized")])
