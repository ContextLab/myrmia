"""Model-visible instructions and recorded dispatch are different observations."""

from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from myrmia import submission
from myrmia.project_tokens import Size
from myrmia.shared_pool import Pool
from myrmia.workers.openai_compat import _pool_estimate
from tests import test_shared_pool as shared, test_tree_planning as tree

UPDATE = "Estimated shared spare calls after this turn: "


class Estimates(TestCase):
    def submit(self, answers, *, version=9, **options):
        intake = submission.intake

        def configured(*args, **kw):
            if version == 8:
                kw["communication_version"] = version
            return intake(*args, **kw)

        with patch.object(submission, "intake", configured):
            return shared.Shared.submit(self, answers, **options)

    def test_protected_and_reviewer(self):
        answers = [tree.LIST, tree.DRAFT] + shared.GOOD[:-1] + [shared.READ, shared.GOOD[-1]]
        t = self.submit(answers, plan=True)
        self.assertEqual(t["outcome"], "completed")
        sends = tree.rows(t, "send")
        self.assertEqual([s["balance"]["optional"] for s in sends[:2]], [4, 3])
        for a, b, first, second in [(0, 1, 2, 1), (-2, -1, 3, 2)]:
            self.assertIn(
                f"~{first} shared spare calls after turn 1",
                sends[a]["payload"]["messages"][-1]["content"],
            )
            self.assertTrue(
                sends[b]["payload"]["messages"][-1]["content"].endswith(UPDATE + str(second) + ".")
            )
            self.assertEqual(sends[b]["pool_parent"], sends[a]["call"])
        self.assertIn("Tools may cost retries.", str(sends[0]["payload"]))
        old = self.submit(answers, version=8, plan=True)
        self.assertIn("Shared optional calls now: 3.", str(tree.rows(old, "send")[0]["payload"]))
        self.assertNotIn(UPDATE, str(tree.rows(old, "send")))
        self.assertEqual(t["balance"], old["balance"])
        final = tree.rows(self.submit(answers, plan=True, n=15), "send")[1]["payload"]["messages"][
            -1
        ]["content"]
        self.assertIn("Final call", final)
        self.assertNotIn(UPDATE, final)

    def test_two_turns_tight_and_roomy(self):
        answers = [shared.LOOK, shared.READ] + shared.GOOD
        for window in (16500, 18000):
            with patch("myrmia.documents.active_window", return_value=window):
                old = self.submit(answers, version=8)
                new = self.submit(answers)
            self.assertEqual(new["outcome"], "completed")
            self.assertEqual(old["balance"], new["balance"])
            for n, (a, b) in enumerate(
                zip(tree.rows(old, "send")[:3], tree.rows(new, "send")[:3], strict=True)
            ):
                left, right = a["payload"], b["payload"]
                self.assertEqual(left["max_tokens"], right["max_tokens"])
                self.assertEqual(len(right["messages"]), 1 + n * 2)
                for j, (x, y) in enumerate(
                    zip(left["messages"][1:], right["messages"][1:], strict=True), 1
                ):
                    text = y["content"]
                    if j == 2 * n and (n == 1 or window == 18000):
                        self.assertTrue(text.endswith(UPDATE + str(5 - n) + "."))
                        text = text.rsplit("\n", 1)[0]
                    self.assertEqual(x, dict(y, content=text))

    def test_boundary(self):
        for free in (None, 1, 2, 3, 4, 10, 11, 20):

            def pool(v, meta):
                s = SimpleNamespace(request=dict(options=dict(communication_version=v)))
                p = Pool(s, {}, meta, True)
                p.balance = lambda: free
                return p

            length = len(pool(8, {}).hint(1000))
            self.assertIsNone(pool(9, {}).hint(length))
            self.assertLessEqual(len(pool(9, {}).hint(length + 1)), length)
            for name in ("meter_project", "budget"):
                p = pool(9, {name: True})
                if free is not None:
                    self.assertIsNone(p.hint(length + 1))
                    self.assertIsNotNone(p.deferred_hint)

    def test_counted_fit(self):
        user = "~1 shared spare call after turn 1. Tools may cost retries."
        request = dict(messages=[dict(role="user", content=user)])
        for room in (511, 512):
            size = Size(4096, 4096 - 257 - room)
            meter = Mock()
            meter.measure.return_value = size
            budget = Mock(output_room=520)
            budget.rendered.return_value = 400 + 520 - room
            for kw in (dict(budget=budget, rendered=400), dict(meter=meter)):
                sent, measured, count = _pool_estimate(request, "~2", 512, 4096, **kw)
                fits = room == 512
                self.assertEqual(sent["messages"][0]["content"], user + ("\n~2" if fits else ""))
                self.assertEqual(measured, size if fits and "meter" in kw else None)
                if "budget" in kw:
                    self.assertEqual(count, 408 if fits else 400)
                self.assertEqual(request["messages"][0]["content"], user)
