"""Offline checks of the published comparison and advancement rule."""

from unittest import TestCase
from unittest.mock import patch

from benchmarks import line_report as report


class LineReport(TestCase):
    def test_line_definition(self):
        self.assertTrue(report.one_line(["text\r"]))
        self.assertFalse(report.one_line(["a\nb"]))
        self.assertFalse(report.one_line(["a", "b"]))

    def test_repair_with_shared_prefix(self):
        send = dict(
            call="c",
            role=dict(kind="repair", task="t"),
            payload=dict(messages=[dict(content="Previous work\n## a.txt\nx plus y")]),
        )
        trace = dict(
            run=dict(updated_at=5), events=[dict(kind="send", ts=4, data=send)], run_events=[]
        )
        drafts = {"versions/a/a.txt": "x", "versions/b/a.txt": "x plus y"}
        links = {}
        for i, ref in enumerate(drafts):
            version = ref.split("/")[1]
            links[ref] = dict(task="t", version=version)
            trace["run_events"].append(
                dict(
                    type="artifact_version",
                    ts=i + 1,
                    task_id="t",
                    detail='{"attempt":"' + version + '"}',
                )
            )
        info = dict(writers=[], reviews=[])
        data = dict(
            records={"x": dict(trace=trace, drafts=drafts)},
            scores={"x": dict(links=links)},
            versions={"x": dict.fromkeys(drafts, info)},
        )
        self.assertEqual(report.timeline(data)["x"]["c"]["drafts"], ["versions/b/a.txt"])

    def test_planning_only(self):
        trace = dict(events=[dict(kind="send", data=dict(call="p"))], run=None, run_events=[])
        turns = report.timeline(dict(records={"x": dict(trace=trace)}, versions={"x": {}}))
        self.assertEqual(turns["x"]["p"]["checks"], [])

    def test_recorded_steps(self):
        with patch(
            "myrmia.workers.openai_compat._post_json", side_effect=AssertionError("offline")
        ):
            data = report.record()
            self.assertEqual(
                report.verify(data), sum(len(r["usage"]["calls"]) for r in data["records"].values())
            )
            self.assertEqual(report.PAGE.read_text(), report.render(data))
        self.assertEqual(len(data["records"]), 24)
        for key, row in data["records"].items():
            turns = data["timeline"][key]
            versions = data["versions"][key]
            self.assertEqual(list(turns), [s["call"] for s in report.rows(row["trace"], "send")])
            shown = {
                k: [ref for turn in turns.values() for ref in turn[k]]
                for k in ("writes", "checks", "published")
            }
            self.assertCountEqual(shown["writes"], row["drafts"])
            self.assertCountEqual(
                shown["checks"],
                [ref for ref, info in versions.items() if info["checks"] and info["reviews"]],
            )
            self.assertCountEqual(
                [ref.split("/", 2)[2] for ref in shown["published"]], row["files"]
            )
            for call in data["scores"][key]["medium"]:
                [ref] = turns[call]["drafts"]
                self.assertIn(call, versions[ref]["reviews"])
        data["decision"]["promising"] = not data["decision"]["promising"]
        with self.assertRaises(AssertionError):
            report.verify(data)

    def test_exact_reopened_match(self):
        # Synthetic decision inputs. No submission or model involved.
        data = dict(
            cases=[],
            versions={},
            records={},
            scores={},
            comparison=dict(
                gains=["r1", "r2"],
                losses=[],
                incorrect=[],
                unexpected=[],
                reached=["documented", "natural"],
            ),
        )
        ref = "versions/d1/file.txt"
        for i in (1, 2):
            k = f"r{i}"
            data["cases"].append(dict(id=k, expected=["file.txt"]))
            for a in "AB":
                passed = a == "B"
                key = k + a
                data["scores"][key] = dict(
                    links={ref: dict(task="root", version="d1")},
                    medium=["m"],
                    passed=passed,
                    initial=["file.txt"],
                )
                data["records"][key] = dict(
                    drafts={ref: "work" if i == 1 or passed else "different"},
                    trace=dict(
                        run=dict(root_task_id="root"),
                        result_manifest=dict(publication=dict(current=passed, version="d1")),
                        events=[dict(kind="receive", data=dict(call="m", content='PASS "work"'))],
                    ),
                )
                data["versions"][key] = {
                    ref: dict(
                        votes=[dict(content=True)] * 2,
                        reviews=["m"],
                        checks=[dict(attempt="d1", verdict="PASS" if passed else "NO VERDICT")],
                    )
                }
        result = report.decisions(data)
        self.assertTrue(result["promising"])
        self.assertEqual(result["matched"], ["r1"])
        for target, change in (
            (data["scores"]["r1A"], dict(medium=["another"])),
            (data["versions"]["r1A"][ref], dict(votes=[dict(content=False)] * 2)),
            (data["records"]["r1B"]["trace"]["result_manifest"]["publication"], dict(version="d2")),
            (data["records"]["r1A"]["drafts"], {ref: "work\n"}),
        ):
            with patch.dict(target, change):
                self.assertFalse(report.decisions(data)["promising"])
