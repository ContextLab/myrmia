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


def selection(browser, root, width, result):
    command(root, "ask", "Read the absent text.", "--input", "nonexistent-file.txt", ok=False)
    with Client(root) as client:
        sid = client.submissions()[0]["id"]
        stopped = client.trace(sid)
        assert stopped["status"] == "stopped"
    with board(root) as url:

        def open_history(page):
            page.set_default_timeout(3500)
            page.goto(url + "/#board")
            page.locator('[data-action="history"]').first.press("Enter")
            page.locator('[data-action="submissions"]').press("Enter")
            select = page.locator('select[name="submission"]')
            info = page.locator("#submission-info")
            panel = page.locator("#draft-trace")
            summary = panel.locator("summary").first
            return select, info, panel, summary

        page = browser.new_page(viewport={"width": width, "height": 820})
        select, info, panel, summary = open_history(page)

        def choose(key, trace):
            select.press("Space")
            expect(select.locator("option:checked")).to_be_focused()
            page.keyboard.press("ArrowDown" if key == "End" else "ArrowUp")
            page.keyboard.press("Enter")
            expect(select).to_have_value(trace["id"])
            expect(info).to_contain_text(trace["id"])
            expect(info).to_contain_text(trace["run_id"] or "No linked run")

        def capture(trace):
            expect(panel.locator("h4").first).to_contain_text(trace["id"])
            with page.expect_download() as event:
                panel.get_by_text("Download private trace", exact=True).press("Enter")
            assert json.loads(event.value.path().read_bytes()) == trace

        capture(stopped)
        assert select.evaluate("""el=>{
            const style=getComputedStyle(el),c=document.createElement("canvas").getContext("2d");
            c.font=style.font;
            const available=el.clientWidth-parseFloat(style.paddingLeft)-parseFloat(style.paddingRight)-32;
            return [...Array.from(el.options,x=>x.text), "99 · ffffff · awaiting_delivery"]
              .every(label=>c.measureText(label).width <= available)
        }""")
        summary.press("Enter")
        choose("End", result)
        expect(panel.locator("section")).to_be_empty()
        summary.press("Enter")
        capture(result)
        assert info.evaluate("el=>el.scrollWidth<=el.clientWidth")
        # Hold A until the request for B and a second request for A have completed.
        pending = []
        for error in (False, True):
            page.route("**/api/submission", lambda route: pending.append(route), times=1)
            with page.expect_request("**/api/submission"):
                choose("Home", stopped)
            expect(panel.locator("section")).to_be_empty()
            choose("End", result)
            capture(result)
            choose("Home", stopped)
            capture(stopped)
            stale = pending.pop()
            with page.expect_response("**/api/submission"):
                if error:
                    stale.fulfill(status=500, json={"error": "superseded"})
                else:
                    stale.fulfill(json=result)
            capture(stopped)
            choose("End", result)
            capture(result)
        page.route(
            "**/api/submission",
            lambda route: route.fulfill(status=500, json={"error": "unavailable"}),
            times=1,
        )
        choose("Home", stopped)
        expect(panel).to_contain_text("unavailable")
        expect(panel.get_by_text("Download private trace")).to_have_count(0)
        assert page.evaluate("document.documentElement.scrollWidth") <= width

        # UI-only response timing fixture. No real decision is submitted.
        def show_question(route):
            trace = {result["id"]: result, stopped["id"]: stopped}[
                route.request.post_data_json["key"]
            ]
            prompt = dict(
                id="fixture", task="sample", version=1, question="Which date?", scope="Schedule"
            )
            route.fulfill(json=dict(trace, pending=[prompt]))

        page.route("**/api/submission", show_question)
        page.route("**/api/respond", lambda route: pending.append(route))
        choose("End", result)
        panel.locator("textarea").fill("Friday")
        with page.expect_request("**/api/respond"):
            panel.get_by_text("Answer within remaining limits", exact=True).press("Enter")
        choose("Home", stopped)
        expect(panel.locator("h4").first).to_contain_text(stopped["id"])
        panel.locator("textarea").fill("Saturday")
        with page.expect_response("**/api/respond"):
            pending.pop().fulfill(json={})
        page.wait_for_load_state("networkidle")
        expect(panel.locator("textarea")).to_have_value("Saturday")
        # Reloading the same submission also supersedes its previous fetch.
        summary.press("Enter")
        page.route("**/api/submission", lambda route: pending.append(route), times=1)
        with page.expect_request("**/api/submission"):
            summary.press("Enter")
        summary.press("Enter")
        with page.expect_response("**/api/submission"):
            summary.press("Enter")
        panel.locator("textarea").fill("Monday")
        with page.expect_response("**/api/submission"):
            pending.pop().fulfill(status=500, json={"error": "obsolete"})
        page.wait_for_load_state("networkidle")
        expect(panel.locator("textarea")).to_have_value("Monday")
        # The controller can link a paused submission while the dialog is open.
        page.close()

        def earlier_listing(route):
            values = route.fetch().json()
            row = next(v for v in values if v["id"] == result["id"])
            row.update(status="awaiting_delivery", run_id=None)
            route.fulfill(json=values)

        page = browser.new_page(viewport={"width": width, "height": 820})
        page.route("**/api/submissions", earlier_listing)
        select, info, panel, summary = open_history(page)
        expect(panel.locator("h4").first).to_contain_text(stopped["id"])
        expect(select).to_contain_text("awaiting_delivery")
        choose("End", result)
        capture(result)
        expect(info).to_contain_text(result["run_id"])
        expect(select.locator("option:checked")).to_contain_text("linked")
        page.close()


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
        selection(browser, root, width, result)
        print(width, "handoff, trace and both files passed")


if __name__ == "__main__":
    with sync_playwright() as engine, closing(chromium(engine)) as browser:
        for width in (390, 1280):
            check(browser, width)
