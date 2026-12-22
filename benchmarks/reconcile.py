"""Offline intake probes. No generation or writer execution. See plans/allocation/reconcile.md."""

from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1] / "plans/allocation"
OUT = ROOT / "reconciliation"
BASE = "f973a769aefbfc1f954d2af6f8e5fa5c47f92387"


def source_cases():
    from myrmia.resources import FILE_TOKEN

    for prefix, source in (
        ("dev", "intent/development"),
        ("control", "intent/controls"),
        ("prior", "directions-results/cases"),
    ):
        for i, item in enumerate(json.loads((ROOT / (source + ".json")).read_bytes()), 1):
            # All 178 names were also checked manually against the public fixtures.
            names = list(
                dict.fromkeys(
                    [m[0] for m in re.finditer(FILE_TOKEN, item["goal"], re.I)] + item["inputs"]
                )
            )
            yield dict(
                id=f"{prefix}{i:02}",
                goal=item["goal"],
                files=dict.fromkeys(item["inputs"], "input\n"),
                names=names,
            )


def sealed(folder, name):
    expected = dict(
        reversed(line.split()) for line in (OUT / "freeze.sha256").read_text().splitlines()
    )
    raw = (folder / name).read_bytes()
    assert sha256(raw).hexdigest() == expected[name]
    return json.loads(raw)


def cases(folder):
    if not folder:
        yield from source_cases()
        return
    for row, paths in zip(
        sealed(folder, "cases.json"), sealed(folder, "inventory.json"), strict=True
    ):
        assert row["id"] == paths["id"]
        yield dict(**row, names=paths["names"])


def proposals(names):
    backup = "unrelated.md"
    while backup in names:
        backup = "another-" + backup

    def draft(name, variant):
        action = f"Save the answer as `{name}`."
        instruction = {
            "deny": f"Do not save `{name}`. Reply only in chat.",
            "read": f"Read `{name}` as an input.",
        }.get(variant, action)
        check = backup if variant == "conflict" else name
        return json.dumps(
            dict(
                title=action,
                instructions=instruction,
                check=f"`{check}` contains the answer.",
                subtasks=[],
            )
        )

    for i, name in enumerate(names):
        for variant in ("agree", "conflict", "deny", "read"):
            yield f"{variant}-{i}", draft(name, variant)
    yield "absent", "{}"
    yield "unrelated", draft(backup, "agree")


def probe(row, content):
    from myrmia import Client

    response = dict(
        model="mock",
        choices=[dict(message=dict(role="assistant", content=content), finish_reason="stop")],
    )
    with (
        TemporaryDirectory() as tmp,
        Client(Path(tmp) / "state") as client,
        patch("myrmia.documents._get_json", return_value={}),
        patch("myrmia.workers.openai_compat._get_json", return_value={}),
        patch("myrmia.workers.openai_compat._post_json", side_effect=[response]) as post,
    ):
        project = None
        if row["files"]:
            project = Path(tmp) / "inputs"
            project.mkdir()
            for name, body in row["files"].items():
                p = (project / name).resolve()
                assert p.is_relative_to(project.resolve())
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(body.encode())
        w = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
        error = None
        try:
            run = client.submit_prompt(row["goal"], worker=w, project=project, sole_model=True)
            key = run.id
        except ValueError as exc:
            key = exc.submission_id
            error = str(exc)
        t = client.trace(key)

        def events(k):
            return [e["data"] for e in t["events"] if e["kind"] == k]

        assert post.call_count == len(events("send")) == len(events("receive")) <= 1
        if post.call_count:
            assert events("receive")[0]["content"] == content
            assert events("send")[0]["role"]["kind"] == "draft"
            assert post.call_args.args[1] == events("send")[0]["payload"]
        requested = events("requested_files")
        paths = requested[-1]["filenames"] if requested else []
        resolution = events("destination_review")
        root = None
        if t["run_id"]:
            root = client._store.get_task(t["run"]["root_task_id"])["reply_name"]
        edits = [e.get("edit_targets", []) for e in events("requirements")]
        if resolution and resolution[-1].get("name"):
            assert resolution[-1]["call"] == events("send")[0]["call"]
            assert events("requirements")[-1]["filename"] == root
            assert t["result_manifest"]["items"][0]["target"] == root
        return dict(
            requested=requested,
            edits=edits,
            additional=events("additional_edits"),
            paths=[p for p in paths if p not in row["files"]],
            linked=bool(t["run_id"]),
            root=root,
            error=error,
            dispatched=post.call_count,
            resolution=resolution,
            payload=sha256(
                json.dumps(events("send")[0]["payload"], sort_keys=True).encode()
            ).hexdigest()
            if post.call_count
            else None,
        )


def run(folder, output):
    counts = Counter()
    with output.open("x", encoding="utf-8") as f:
        for row in cases(folder):
            for variant, content in proposals(row["names"]):
                result = probe(row, content)
                counts["probes"] += 1
                counts["plans"] += result["dispatched"]
                counts["linked"] += result["linked"]
                print(
                    json.dumps(dict(id=row["id"], variant=variant, **result), ensure_ascii=False),
                    file=f,
                    flush=True,
                )
    print(dict(counts))


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 4:
        raise SystemExit(
            "python -I benchmarks/reconcile.py BUILD_DIRECTORY public|SEALED_DIRECTORY NEW_JSONL"
        )
    os.environ["MYRMIA_OPENJEV"] = "off"
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    run(None if sys.argv[2] == "public" else Path(sys.argv[2]), Path(sys.argv[3]))
