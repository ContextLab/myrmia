"""Synthetic probes for the planner-only historical comparison."""

from copy import deepcopy
from unittest import TestCase

from benchmarks.long_papers import planning as replay


def fixture():
    source = {
        "prompt": "What is the count for Blue?",
        "inputs": {"paper.txt": "[E1] Blue 15 units.\n" * 2600},
    }
    events = []
    for i in range(12):
        data = {
            "role": {"kind": "draft"},
            "finish": "stop",
            "tools": None,
            "model": replay.trial.MODEL,
            "content": f'MYRMIA {{"read":0,"offset":{4000 + i * 160}}}',
            "usage": {"prompt_tokens": 60, "completion_tokens": 8, "total_tokens": 68},
        }
        events.append({"kind": "receive", "data": data})
    return source, {"events": events}


class PaperPlanning(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source, trace = fixture()
        cls.raw = cls.source["inputs"]["paper.txt"].encode()
        cls.default = replay.submit(cls.source, trace, False)
        cls.baseline = cls.default[0]
        cls.limited = replay.submit(cls.source, cls.baseline, True)

    def test_overlap(self):
        self.assertEqual(replay.intervals({1, 2, 4, 5, 6}), [[1, 3], [4, 7]])
        default = replay.snapshot(self.baseline, self.default, self.raw, False)
        changed = replay.snapshot(self.baseline, self.limited, self.raw, True)
        self.assertEqual(default["spare"], 0)
        self.assertEqual(changed["spare"], 2)
        self.assertEqual(changed["omitted_bytes"], 320)
        self.assertEqual(changed["dropped_turns"], 2)
        self.assertEqual(changed["first_changed_request"], changed["planning_calls"])
        self.assertTrue(changed["last_request_refused"])
        self.assertEqual(default["visible_bytes"] - changed["visible_bytes"], 320)

    def test_no_invented_turn(self):
        script = replay.Script({"events": []})
        with self.assertRaises(ValueError):
            script("unused", {})
        self.assertTrue(script.extra)
        self.assertFalse(script.seen)

    def test_final_planning_instruction(self):
        before = replay.planning(self.baseline, "send")
        after = replay.planning(self.limited[0], "send")
        old = before[len(after) - 1]["payload"]["messages"]
        final = after[-1]["payload"]["messages"]
        self.assertIn(replay.TREE_PLAN, old[0]["content"])
        self.assertIn(replay.FINAL_PLAN, final[0]["content"])
        for index, invalid in [
            (0, old[0]["content"]),
            (0, final[0]["content"] + " added"),
            (-1, old[-1]["content"]),
        ]:
            with self.subTest(index=index, invalid=invalid[-20:]):
                changed = deepcopy(self.limited)
                messages = replay.planning(changed[0], "send")[-1]["payload"]["messages"]
                messages[index]["content"] = invalid
                with self.assertRaises(AssertionError):
                    replay.snapshot(self.baseline, changed, self.raw, True)

    def test_tampering(self):
        with self.assertRaises(AssertionError):
            replay.access(self.baseline, self.raw[:-1])
        changed = deepcopy(self.baseline)
        replay.planning(changed, "workspace")[0]["result"]["text"] = "wrong"
        with self.assertRaises(AssertionError):
            replay.access(changed, self.raw)
        current = deepcopy(self.limited)
        replay.planning(current[0], "send")[0]["payload"]["messages"][0]["content"] += "added"
        with self.assertRaises(AssertionError):
            replay.snapshot(self.baseline, current, self.raw, True)
        with self.assertRaises(AssertionError):
            replay.snapshot(self.baseline, self.limited, self.raw, False)

    def test_release_is_not_negative_spend(self):
        events = [
            {
                "kind": "send",
                "data": {
                    "role": {"kind": "integrate", "attempt": "write"},
                    "balance": {"optional": x, "held": 1},
                },
            }
            for x in (7, 6, 5, 4)
        ]
        t = {"events": events, "balance": {"uncommitted": 5}, "run_events": []}
        with self.assertRaises(AssertionError):
            replay.spend(t, 7)
        t["run_events"].append(
            {"type": "release", "detail": '{"attempt":"write-review","balance":{"uncommitted":5}}'}
        )
        self.assertEqual(
            replay.spend(t, 7),
            {"optional_spent": 3, "unused_review_released": 1, "net_spare_used": 2},
        )
