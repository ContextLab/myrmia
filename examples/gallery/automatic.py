"""Run an unchanged gallery brief through Client.ask and check every saved revision."""

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path

from myrmia import Client, LM_STUDIO, PromptError, __version__

from . import check
from .briefs import BRIEFS


@contextmanager
def _browser():
    """Check the optional browser dependency before spending any model calls."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise SystemExit(
            "Install myrmia[browser] and run python -m playwright install chromium."
        ) from exc

    with sync_playwright() as driver:
        browser = driver.chromium.launch(
            executable_path=os.getenv("CHROMIUM") or None, chromium_sandbox=True
        )
        try:
            yield browser
        finally:
            browser.close()


def _write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _record(run, folder):
    """Use immutable versions and attempt IDs, including pages with no verdict."""
    events = run.events()
    _write(folder / "trace.json", events)
    reviews = {
        event["detail"]["attempt"]: event["detail"]
        for event in events
        if event["type"] in ("check", "test_requested")
    }
    versions = []
    for event in events:
        if event["type"] != "page_saved":
            continue
        saved = event["detail"]
        source = run.file(saved["files"][0]).read_bytes()
        digest = hashlib.sha256(source).hexdigest()
        if digest != saved["sha256"]:
            raise ValueError("Saved page no longer matches its recorded SHA-256")
        review = reviews.get(saved["attempt"], {})
        if review.get("sha256", digest) != digest:
            raise ValueError("Review belongs to different page bytes")
        version = f"v{len(versions)}"
        (folder / f"{version}.html").write_bytes(source)
        versions.append(
            dict(
                version=version,
                sha256=digest,
                attempt=saved["attempt"],
                verdict={True: "PASS", False: "FAIL", None: "INCOMPLETE"}[review.get("passed")],
                evidence=review.get("evidence"),
            )
        )
    return versions


def benchmark(name, folder, model, browser):
    """Keep the independent test suite completely outside the run's feedback loop."""
    folder.mkdir(parents=True, exist_ok=False)
    page_data = None
    if name == "atlas":
        data = Path(__file__).parents[1] / "data" / "ridgecrest.json"
        page_data = {"eventsData": json.loads(data.read_text(encoding="utf-8"))}

    with Client(folder / "state", max_workers=1) as client:
        worker = client.add_worker(model, endpoint=LM_STUDIO)
        try:
            client.ask(BRIEFS[name], worker=worker, deadline="20m", page_data=page_data)
        except PromptError as exc:
            run = client.run(exc.run_id)
        else:
            (row,) = client.runs()
            run = client.run(row["id"])
        state = run.snapshot()
        row = state["run"]
        root = next(task for task in state["tasks"] if task["id"] == row["root_task_id"])
        manifest = dict(
            task=name,
            prompt=BRIEFS[name],
            model=model,
            myrmia=__version__,
            run_id=run.id,
            status=run.status,
            error=row["error"],
            calls=row["calls_made"],
            max_calls=row["max_calls"],
            deadline="20m",
            page_plan=json.loads(root["page_plan"] or "null"),
            versions=_record(run, folder),
        )

    # Save the entire generation record first, even if a page crashes Chromium.
    def save():
        _write(folder / "manifest.json", manifest)

    save()
    print(f"{run.id} · {manifest['status']} · {manifest['calls']} calls · {folder}", flush=True)
    for item in manifest["versions"]:
        version = item["version"]
        source = (folder / f"{version}.html").read_bytes()
        try:
            report = check.evaluate(browser, name, source, folder / f"{version}.png")
        except Exception as exc:
            # A broken page must not prevent a later repair from being tested.
            reason = (str(exc) or type(exc).__name__).splitlines()[0][:300]
            item["check_error"] = reason
            save()
            print(f"{version} · independent test incomplete · {reason}", flush=True)
            continue
        if report["sha256"] != item["sha256"] or report["task"] != name:
            raise ValueError("Independent checks do not match the saved version")
        _write(folder / f"{version}.checks.json", report)
        passed = sum(ok for _, ok in report["checks"])
        total = len(report["checks"])
        item["independent"] = dict(suite=report["suite"], passed=passed, total=total)
        save()
        print(f"{version} · reviewer {item['verdict']} · independent {passed}/{total}", flush=True)
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=BRIEFS)
    parser.add_argument("folder", type=Path, help="New output directory")
    parser.add_argument("--model", required=True, help="Chat model ID served by local LM Studio")
    args = parser.parse_args(argv)
    if args.folder.exists():
        parser.error("Choose a new output directory to preserve previous results")
    with _browser() as browser:
        result = benchmark(args.name, args.folder, args.model, browser)
    if (
        result["status"] != "completed"
        or not result["versions"]
        or any("check_error" in v for v in result["versions"])
    ):
        return 1
    last = result["versions"][-1]
    score = last["independent"]
    return 0 if last["verdict"] == "PASS" and score["passed"] == score["total"] > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
