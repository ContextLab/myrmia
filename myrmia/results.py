"""Read the recorded output contract and publications without opening working files."""

from contextlib import contextmanager
from pathlib import Path
import json

from .artifacts import result_path


@contextmanager
def snapshot(store):
    """Keep the same SQLite read snapshot across the run, contract and publication reads."""
    with store._lock:
        if store._conn.in_transaction:
            yield
        else:
            with store._conn:
                store._conn.execute("BEGIN")
                yield


def versions(run, rows, run_root=None):
    """Preserve the trace view. Only one root event can represent a current delivery."""
    history = []
    latest = None
    for row in rows:
        kind = row["type"]
        if kind not in ("artifact_version", "artifact_published"):
            continue
        data = json.loads(row["detail"])
        item = dict(
            current=False,
            task=row["task_id"],
            version=data.get("attempt"),
            files=data.get("files", []),
            event=kind,
            fulfillment="partial",
        )
        if "manifest" in data:
            from .file_sets import checked_files

            item.update(manifest=data["manifest"], complete=data["complete"])
            if kind == "artifact_published":
                try:
                    checked_files(
                        run_root, data, [v["path"] for v in data["manifest"]], published=True
                    )
                    item.update(intact=True)
                except (OSError, RuntimeError, ValueError):
                    item.update(intact=False)
        if kind == "artifact_published" and item["task"] == run["root_task_id"]:
            latest = item
        history.append(item)
    if latest and latest.get("intact", True) and run["status"] == "completed":
        latest.update(current=True, fulfillment="unassessed")
    return history


def describe(row, run, root, events, history):
    """Report path matches only. Never combine candidate files across attempts."""
    spec = confirmed = None
    additional = []
    for event in events:
        if event["kind"] == "requested_files":
            spec = event["data"]
            if spec.get("confirmed"):
                confirmed = spec["filenames"] or ["response.txt"]
        elif event["kind"] == "requirements":
            prior = spec
            spec = event["data"]
            if prior and "filenames" in prior:
                spec = dict(
                    spec,
                    filenames=prior["filenames"],
                    answer_only=prior.get("answer_only", False),
                    outputs=list(dict.fromkeys([*prior["outputs"], *spec.get("outputs", [])])),
                )
        elif event["kind"] == "additional_edits":
            additional.extend(event["data"]["paths"])
    published = next((item for item in history if item["current"]), None)
    if published and confirmed:
        from .allocation import grouped

        direct = None if grouped(confirmed) else confirmed[0]
        if (
            not root
            or root["reply_name"] != direct
            or [m["path"] for m in published.get("manifest", [])] != confirmed
        ):
            published.update(current=False, intact=False, fulfillment="partial")
            published = None
    candidates = [
        item
        for item in history
        if item["event"] == "artifact_version" and root and item["task"] == root["id"]
    ]
    paths = {result_path(p).as_posix(): p for p in published["files"]} if published else {}
    matches = {}
    for version in candidates:
        for p in version["files"]:
            matches.setdefault(result_path(p).as_posix(), []).append(version["version"])
    items = []

    def add(description, target=None, source=None):
        if not run:
            status = "not_started"
        elif not target:
            status = "unassessed"
        elif target in paths:
            status = "published"
        elif matches.get(target):
            status = "candidate_only"
        else:
            status = "missing"
        items.append(
            dict(
                description=description,
                source=source,
                target=target,
                status=status,
                path=paths.get(target),
                candidate_versions=matches.get(target, []),
            )
        )

    if spec is not None:
        target = spec.get("filename")
        if not target and root:
            target = (
                json.loads(root["expected"])["name"] if root["expected"] else root["reply_name"]
            )
        edits = list(dict.fromkeys([*spec.get("edit_targets", []), *additional]))
        targets = spec.get("filenames") or ([target] if target else [])
        for name in targets:
            add("Text answer" if spec.get("answer_only") else "Output file", name)
        for name in edits:
            # A rejected preflight can request a separate named file and an
            # in-place edit. No assignment has bound them to the same output.
            explicit = spec.get("filename")
            destination = (
                None
                if (explicit or targets and not spec.get("in_place")) and not root
                else explicit or name
            )
            add("Source edit", destination, name)
        original = (
            [spec["output"]]
            if spec.get("kind_of_request") == "artifact" and spec.get("output")
            else []
        )
        for kind in dict.fromkeys(spec.get("outputs", original)):
            if kind == "named file" and targets or kind == "project change" and edits:
                continue
            add(kind)
        if not items:
            add(spec.get("output", "Request"))
    return dict(
        version=1,
        submission_id=row["id"],
        submission_status=row["status"],
        run_id=row["run_id"],
        run_status=run["status"] if run else None,
        contract_recorded=spec is not None,
        fulfillment="unassessed",
        items=items,
        publication=published,
        candidates=candidates,
    )


def read(store, key):
    """Look up a linked submission by either ID. Exclude prompts, model traffic and scratch."""
    with snapshot(store):
        db = store._conn
        row = db.execute(
            "SELECT id,run_id,status FROM submissions WHERE id=? OR run_id=?", (key, key)
        ).fetchone()
        if not row:
            if db.execute("SELECT 1 FROM runs WHERE id=?", (key,)).fetchone():
                raise ValueError(
                    "This run has no linked submission. Use artifacts to inspect its files."
                )
            raise ValueError("Unknown submission or run")
        events = [
            dict(kind=k, data=json.loads(data))
            for k, data in db.execute(
                "SELECT kind,data FROM submission_events WHERE submission=? AND kind IN ('requirements','additional_edits','requested_files') ORDER BY id",
                (row["id"],),
            )
        ]
        run = root = None
        history = []
        if rid := row["run_id"]:
            run = db.execute("SELECT root_task_id,status FROM runs WHERE id=?", (rid,)).fetchone()
            root = db.execute(
                "SELECT id,expected,reply_name FROM tasks WHERE id=?", (run["root_task_id"],)
            ).fetchone()
            history = versions(
                run,
                db.execute(
                    "SELECT task_id,type,detail FROM events WHERE run_id=? AND type IN ('artifact_version','artifact_published') ORDER BY id",
                    (rid,),
                ),
                Path(store.state_dir, "runs", rid),
            )
            if (
                db.execute(
                    "SELECT 1 FROM submission_events WHERE submission=? AND kind='route_bound'",
                    (row["id"],),
                ).fetchone()
                or sum(e["kind"] == "requirements" for e in events) > 1
            ):
                from . import route_agreement, submission

                session = submission.load(store, row["id"])
                if session.request["options"].get("route_agreement"):
                    route_agreement.check_publication(session, store.get_task(root["id"]), history)
        return describe(row, run, root, events, history)
