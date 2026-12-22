"""Exercise a standalone board handoff and real CLI processes on a loopback fixture."""

from contextlib import closing, contextmanager
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright, expect

from myrmia import Client
from tests.browser_runtime import chromium
from tests.decision_browser import service
from tests.test_delivery_choice import draft, receipt, tool


def command(root, *args, ok=True):
    result = subprocess.run(
        [sys.executable, "-m", "myrmia", "--state-dir", root, *args],
        text=True,
        capture_output=True,
        timeout=30,
    )
    assert result.returncode == (0 if ok else 1), result
    return result.stdout if ok else result.stderr


@contextmanager
def board(root):
    code = """from myrmia import Client
import sys
with Client(sys.argv[1]) as client, client.board() as url:
    print(url, flush=True)
    sys.stdin.readline()
"""
    with subprocess.Popen(
        [sys.executable, "-c", code, root], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    ) as child:
        try:
            yield child.stdout.readline().strip()
        finally:
            child.communicate("\n", timeout=12)
            assert not child.returncode


def inspect(browser, root, width, sid, files=None):
    with board(root) as url:
        page = browser.new_page(viewport={"width": width, "height": 820})
        page.set_default_timeout(6000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url + "/#board")
        page.locator('[data-action="history"]').first.press("Enter")
        page.locator('[data-action="submissions"]').press("Enter")
        panel = page.locator("#draft-trace")
        expect(panel).to_contain_text("Caller delivery choice" if files else "Which new text files")
        expect(panel.locator("textarea")).to_have_count(0)
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        with page.expect_download() as download:
            panel.get_by_text("Download private trace", exact=True).press("Enter")
        trace = json.loads(download.value.path().read_bytes())
        assert trace["id"] == sid and bool(trace["pending"]) == (not files)
        if files:
            panel.locator("summary").filter(has_text="Current publication").press("Enter")
            publication = trace["result_manifest"]["publication"]
            for path, member in zip(publication["files"], publication["manifest"], strict=True):
                with page.expect_download() as dl:
                    panel.get_by_role("link", name=path, exact=True).press("Enter")
                raw = dl.value.path().read_bytes()
                assert raw == files[member["path"]].encode()
                assert dl.value.suggested_filename == Path(member["path"]).name
                assert hashlib.sha256(raw).hexdigest() == member["sha256"]
            assert [m["path"] for m in publication["manifest"]] == list(files)
        assert not errors, errors
        page.close()
        return trace


def check(browser, width):
    files = {"work/first note.md": "One appointment", "home/first note.md": "Two appointments"}
    replies = iter(
        [
            draft(),
            receipt(tools=[tool(str(i), n, v) for i, (n, v) in enumerate(files.items())]),
            receipt("Done"),
            receipt("PASS " + json.dumps(files)),
        ]
    )
    with TemporaryDirectory() as root, service(None, scripted=replies) as (endpoint, sends):
        with Client(root) as client:
            worker = client.add_worker("mock", endpoint=endpoint)
        error = command(
            root,
            "ask",
            "Write " + " and ".join(files) + ".",
            "--worker",
            worker,
            "--sole-model",
            "--queue",
            "--confirm-delivery",
            ok=False,
        )
        with Client(root) as client:
            sid = client.submissions()[0]["id"]
        pending = inspect(browser, root, width, sid)
        q = pending["pending"][0]["id"]
        assert q in error and sid in error and not sends
        rid = command(root, "respond", sid, q, json.dumps(list(files)), "--delivery").strip()
        command(root, "wait", rid)
        result = inspect(browser, root, width, sid, files)
        assert result["run_id"] == rid and result["run"]["status"] == "completed"
        assert len(sends) == 4 and not result["balance"]["discrepancies"]
        assert [e for e in pending["events"] if e["kind"] == "limits"] == [
            e for e in result["events"] if e["kind"] == "limits"
        ]
        with Client(root) as client:
            assert [p.read_bytes() for p in client.run(rid).artifacts()] == [
                s.encode() for s in files.values()
            ]
        print(width, "handoff, trace and both files passed")


if __name__ == "__main__":
    with sync_playwright() as engine, closing(chromium(engine)) as browser:
        for width in (390, 1280):
            check(browser, width)
