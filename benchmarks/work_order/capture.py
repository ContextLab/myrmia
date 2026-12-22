"""Reconstruct the first outbound body offline. The interception never supplies a reply."""

import os
import json
from tempfile import TemporaryDirectory
from unittest.mock import patch

from myrmia import project
from tests.test_ollama_review import LocalWorker
from benchmarks.fixed_report import exposure
from benchmarks.single_return import report
from benchmarks.paired_recovery import rows
from benchmarks import queued_trial as trial


def capture(case):
    with (
        TemporaryDirectory() as home,
        patch.dict(os.environ, HOME=home, MYRMIA_STATE=home + "/state"),
    ):
        return _observe(case)


def _observe(case):
    fixture = LocalWorker()
    fixture.setUp()
    try:
        client = fixture.client
        client.configure_worker(fixture.worker, reasoning="auto")
        files = case["files"]
        project.validate_paths(files)
        folder = None
        if files:
            folder = fixture.root / "inputs"
            folder.mkdir()
            for name, body in files.items():
                assert "/" not in name and isinstance(body, str) and body
                (folder / name).write_bytes(body.encode())
        roster = dict(models=[dict(name=trial.MODEL, context_length=262144)])
        fixture.live.return_value = roster
        intercepted = ValueError("Offline transport boundary")
        queued = None

        def intercept(*args, **kwargs):
            if queued is not None:
                queued.halt()
            raise intercepted

        fixture.post.side_effect = intercept
        rejection = None
        with patch("myrmia.documents._get_json", return_value=roster):
            try:
                queued = client.submit_prompt(
                    case["goal"],
                    worker=fixture.worker,
                    project=folder,
                    sole_model=True,
                    max_calls=16,
                    plan=True,
                )
                queued.wait(10)
            except ValueError as error:
                if error is not intercepted and str(error) != str(intercepted):
                    rejection = str(error)
        [submission] = client.submissions()
        trace = client.trace(submission["id"])
        assert trace["request"]["goal"] == case["goal"]
        names = rows(trace, "requested_files")
        assert len(names) <= 1
        result = dict(
            case=case,
            intake=names[0]["filenames"] if names else [],
            imposed=bool(rows(trace, "file_set")),
            direct=rows(trace, "direct"),
            rejection=rejection,
            first=None,
            access=None,
        )
        sends = rows(trace, "send")
        if not sends:
            assert (
                rejection
                and not fixture.post.called
                and rejection.startswith(
                    (
                        "Choose one output path",
                        "Choose a new output path",
                        "Unmet requirement:",
                        "Unavailable source selection:",
                        "Conflicting instructions",
                        "Use unambiguous relative project paths",
                        "Duplicate or conflicting project path",
                        "Multiple requested output names",
                        "Use a short relative project path",
                    )
                )
            ), rejection
            return dict(result, state="stopped")
        assert not rejection
        assert fixture.post.call_count == len(sends) == 1
        [requirements] = rows(trace, "requirements")
        assert names or (requirements["filename"] is None and not result["imposed"])
        first = sends[0]
        body = first["payload"]
        assert fixture.post.call_args_list[0].args[1] == body
        assert body["model"] == trial.MODEL and body["reasoning_effort"] == "none"
        result["first"] = body
        if first["role"]["kind"] != "draft":
            assert first["role"]["kind"] == "solve" and result["direct"]
            return dict(result, state="direct")
        assert fixture.post.call_count == len(sends) == 1 and not result["direct"]
        assert body["max_tokens"] == 1800 and not body["stream"]
        assert body["messages"][-1]["content"].startswith(case["goal"])
        originals = {f["id"]: files[f["path"]].encode() for f in trace["files"]}
        assert len(originals) == len(files)
        evidence = exposure(body["messages"], originals, {})
        assert set(evidence["listed"]) == set(originals)
        if files:
            [index] = [
                json.loads(line)["files"]
                for line in body["messages"][-1]["content"].splitlines()
                if line.startswith('{"count":')
            ]
            assert sorted((row[0], row[1]) for row in index) == sorted(
                (f["id"], f["path"]) for f in trace["files"]
            )
        for i, data in originals.items():
            assert [i, 0, len(data), "original", 2] in evidence["ranges"]
        result["access"] = evidence
        return dict(result, state="draft")
    finally:
        fixture.doCleanups()


def controls():
    data = report.record((report.ROOT / "walkthrough.html").read_text())
    for i, case in enumerate(data["cases"][:2], 1):
        observed = capture(dict(id=f"A{i}", goal=case["prompt"], files=case["files"]))
        original = rows(data["rows"][f"A{i}"]["trace"], "send")[0]
        assert observed["first"] == original["payload"]
