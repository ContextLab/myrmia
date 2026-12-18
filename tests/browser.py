"""Optional browser smoke test. Run with python -m tests.browser."""

import json
import os
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch

from tests.test_models import reply

from playwright.sync_api import sync_playwright

from myrmia.board import tick_loop, make_server
from myrmia.controller import Controller
from myrmia.demo import REPORT_EXPECTED
from myrmia.feedback import EXPECTED
from myrmia.store import Store


def exercise_canvas(page):
    from myrmia.browser import SNAPSHOT, URL, _file
    import base64

    page.route(URL, lambda route: route.fulfill(content_type="text/html", body="<canvas></canvas>"))
    page.goto(URL)
    before = page.evaluate(SNAPSHOT)["canvases"]
    assert len(before) == 1 and "unavailable" not in before[0]
    page.evaluate("document.querySelector('canvas').getContext('2d').fillRect(1,1,4,4)")
    after = page.evaluate(SNAPSHOT)["canvases"]
    assert before != after
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp, "snapshot.png")
        png.write_bytes(
            base64.b64decode(
                page.evaluate("document.querySelector('canvas').toDataURL().split(',')[1]")
            )
        )
        data = _file(png)
        assert data["valid"] and (data["width"], data["height"]) == (300, 150)
        assert after[0].endswith(data["sha256"][:16])
    page.evaluate("document.querySelector('canvas').getContext('2d').clearRect(0,0,300,150)")
    assert before == page.evaluate(SNAPSHOT)["canvases"]
    page.close()


def exercise(page, url):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(8000)
    page.goto(url)
    page.locator("#connection.live").wait_for()
    page.get_by_role("heading", name="Project board").wait_for()
    assert page.locator(".lane").count() == 3
    page.get_by_text("Watch live demo", exact=False).click()
    page.get_by_role("heading", name="Feedback triage").wait_for()
    page.locator(".running .card").filter(has_text="section 1").first.wait_for()
    page.locator(".feedback-track .running").first.wait_for(timeout=18000)
    page.locator(".feedback-track").get_by_text("Top priority: Fix sync", exact=False).wait_for()
    assert "3. Repair exports: 24 users (20%)" in page.locator(".feedback-track").inner_text()
    assert page.locator(".feedback-track .labels span").count() == 12
    assert page.locator(".feedback-track progress").evaluate_all(
        "(bars) => bars.map((bar) => bar.value)"
    ) == [50, 30, 20]
    assert page.locator(".done .card").count() == 14
    page.get_by_text("One digest shared by 2 tasks", exact=False).wait_for()
    with patch("myrmia.downloads.MAC", False):
        page.reload()
        with page.expect_download() as download:
            page.get_by_text("Download priorities.txt", exact=False).click()
        assert download.value.suggested_filename == "priorities.txt"
        assert download.value.path().read_text() == EXPECTED
    page.locator(".feedback-track a").first.click()
    page.get_by_text("Inputs, dependencies and check history").click()
    page.get_by_text("Shared digest", exact=False).wait_for()
    digest = page.locator(".reading-input .reading-text")
    assert "R1 | 18" in digest.inner_text() and "T6 | 14" in digest.inner_text()
    page.locator(".reading-input a").click()
    page.get_by_text("Merged summary", exact=True).wait_for()
    assert "one record per cohort ID" in page.inner_text(".reading")
    page.locator("#board").click()
    page.locator('[data-action="new"]').click()
    page.locator('[data-action="demo"]').click()
    page.locator(".running .card").filter(has_text="Read milliseconds export").wait_for()
    page.locator(".done .card").filter(has_text="Read milliseconds export").wait_for()
    page.locator(".running .card").filter(has_text="Assemble report").wait_for()
    page.get_by_text("Waiting for timestamp repair").wait_for()
    assert page.locator(".card").count() == 4
    page.get_by_text("Assemble report", exact=True).click()
    page.get_by_role("button", name="Guide").click()
    page.locator("textarea").fill("Keep timestamps in ms.")
    page.get_by_text("Send guidance").click()
    page.get_by_text("Verified artifacts").wait_for(timeout=22000)
    page.get_by_text("Guidance acknowledged").wait_for()
    assert page.locator("tbody tr").count() == 2
    for anchor in page.locator("main a[href^='/api/artifact']").all():
        path = anchor.get_attribute("href")
        result = page.request.get(url + path)
        assert result.ok, path
        if "artifacts%2F" in path:
            assert result.text() == REPORT_EXPECTED
    page.reload()
    page.get_by_text("Verified artifacts").wait_for()
    for width in (390, 768, 1120, 1680):
        page.set_viewport_size({"width": width, "height": 840})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    page.locator("#board").click()
    page.get_by_role("heading", name="Project board").wait_for()
    assert page.locator(".done .card").count() == 18
    page.locator(".current-run").click()
    page.locator("[data-action=replay]").click()
    page.get_by_text("Recorded activity", exact=False).wait_for()
    page.locator("[data-action=pause]").click()
    page.get_by_text("Resume").wait_for()
    page.locator("[data-action=stop-replay]").click()
    page.get_by_text("5 of 8").wait_for()
    page.locator('[data-action="new"]').click()
    page.locator('[data-action="limited"]').click()
    page.locator(".alert").filter(has_text="budget").wait_for()
    latest = page.url
    page.go_back()
    page.locator(".newer").click()
    page.wait_for_url(latest)
    page.locator("[data-action=continue]").click()
    page.check("[name=unlimited]")
    page.check("[name=untimed]")
    page.locator("dialog button[type=submit]").click()
    page.get_by_text("5 · Unlimited", exact=False).first.wait_for(timeout=25000)
    page.locator(".done .card").nth(3).wait_for(timeout=20000)
    page.locator('[data-action="new"]').click()
    page.locator('[data-action="demo"]').click()
    page.get_by_text("Waiting for timestamp repair").wait_for()
    # The parent can be waiting before the repair has even been dispatched.
    # Halting only has an intermediate state while a call is in flight.
    page.locator(".running .card").filter(has_text="Retrying the two-row fixture").wait_for()
    page.locator('[data-action="halt"]').click()
    page.locator("dialog button[type=submit]").click()
    page.locator(".lane .halting").wait_for()
    page.locator(".lane .halting").wait_for(state="hidden", timeout=18000)
    assert page.locator(".lane .card.halted").count() == 2
    assert not errors, errors


def exercise_first_worker(page, url):
    """Adding the first model should return to the full job form."""
    page.set_default_timeout(6000)
    page.goto(url)
    page.locator("[data-action=new]").click()
    page.get_by_text("Add local worker", exact=True).click()
    with patch("myrmia.board.discover_models", return_value=["local-test"]):
        page.locator("dialog [data-action=discover]").click()
        page.select_option("[name=model]", "local-test")
        page.locator("dialog button[type=submit]").click()
        page.get_by_text("Classify with selected local model", exact=True).wait_for()
    assert "local-test" in page.locator("[name=worker] option:checked").inner_text()
    worker = page.input_value("[name=worker]")
    page.get_by_role("button", name="Close", exact=True).click()
    assert page.request.post(url + "/api/enable", data=dict(id=worker, enabled=False)).ok
    page.close()


def exercise_models(page, url):
    """Exercise registration, paid consent, browser evidence and downloads offline."""
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(6000)
    page.goto(url + "/#workers")
    with (
        patch.dict(os.environ, {"OPENROUTER_API_KEY": "dummy-private-key"}),
        patch("myrmia.cloud.MAC", False),
        patch("myrmia.downloads.MAC", False),
        patch("myrmia.browser.check", return_value=(None, "Browser unavailable")),
        patch("myrmia.cloud._get_json", return_value={"data": [{"id": "mock-chat"}]}),
        patch(
            "myrmia.workers.openai_compat._post_json",
            side_effect=[
                reply("OK"),
                reply(
                    json.dumps(
                        dict(
                            title="Suggested",
                            instructions="Write a single HTML page.",
                            check="Test in a browser",
                            minutes=8,
                            max_calls=5,
                            subtasks=[dict(goal="Outline", check="One paragraph")],
                        )
                    )
                ),
                reply('<html><button>Try</button><a download="sample.json">Save</a></html>'),
            ],
        ) as post,
    ):
        machine = dict(
            system="Linux",
            arch="x86_64",
            runtime="running",
            ram=20 * 1024**3,
            disk=500 * 1024**3,
            gpus=[dict(name="GPU", free=47 * 1024**3)] * 4,
            installed=[],
            reused=False,
        )
        with (
            patch("myrmia.servers.host_info", return_value=machine) as remote,
            patch(
                "myrmia.registry.search", return_value=([("example:235b", 142 * 10**9)], 0)
            ) as search,
            patch("myrmia.registry.verify", return_value=142 * 10**9),
            patch("myrmia.servers.ssh_json", return_value=reply("OK")),
        ):
            page.locator("[data-action=server]").first.click()
            endpoint = "ssh://user@lab.example:21434/v1"
            connected = dict(
                runtime="running",
                hardware=machine,
                endpoint=endpoint,
                served=[dict(model="example:1", endpoint=endpoint)],
                cached=[["Hugging Face", "owner/example"]],
            )
            with patch(
                "myrmia.servers.connect", side_effect=[dict(password_required=True), connected]
            ) as login:
                page.fill("[name=endpoint]", "user@lab.example")
                page.click("#ssh-setup")
                page.fill("#ssh-password", "dummy-login")
                page.click("#ssh-connect")
                page.get_by_text("Cached weights · 1").click()
                assert "owner/example" in page.inner_text("#cached")
                assert not page.input_value("#ssh-password")
                assert page.input_value("[name=model]") == "example:1"
                assert login.call_args.args[0]["setup"]
            page.fill("[name=endpoint]", "lab_gpu:21434")
            page.fill("#model-query", "example")
            page.locator("#available option").filter(has_text="4 GPUs").wait_for(state="attached")
            search.assert_called_once_with(False, "example")
            assert page.input_value("#available") == "example:235b"
            page.fill("[name=endpoint]", "other:21434")
            assert page.locator("#available").is_hidden()
            page.fill("#model-query", "example:235b")
            page.locator("#available").wait_for()
            page.once("dialog", lambda d: d.dismiss())
            page.click("#install")
            assert remote.call_count == 2
            page.once("dialog", lambda d: d.accept())
            page.click("#install")
            page.locator("#progress").filter(has_text="Worker test passed").wait_for()
            assert page.input_value("[name=model]") == "example:235b"
            remote.assert_called_with("ssh://other:21434/v1", "example:235b")
            page.keyboard.press("Escape")
        page.locator("[data-action=cloud]").click()
        page.locator("[name=provider]").select_option("openrouter")
        page.locator("[data-action=models]").click()
        page.get_by_text("1 model found", exact=False).wait_for()
        page.fill("#filter-models", "unknown")
        page.get_by_text("No models found", exact=False).wait_for()
        page.fill("#filter-models", "mock")
        page.get_by_text("1 model found", exact=False).wait_for()
        page.locator("#models").select_option("mock-chat")
        assert page.locator("[name=model]").input_value() == "mock-chat"
        send = page.locator("dialog button[type=submit]")
        send.click()
        page.locator(".registry section").filter(has_text="mock-chat").locator(
            "[data-action=test]"
        ).click()
        page.get_by_text("Authorize test").click()
        page.get_by_text("Passed ·", exact=False).wait_for()
        page.locator("#board").click()
        page.locator("[data-action=new]").click()
        page.locator("[name=title]").fill("Interaction")
        page.locator("[name=goal]").fill("Create a web demo")
        assert post.call_count == 1
        page.get_by_role("button", name="Draft run · paid call").click()
        page.locator("#draft-status").filter(has_text="Review the draft").wait_for()
        assert page.locator("[name=title]").input_value() == "Interaction"
        assert page.locator("[name=check]").input_value() == "Test in a browser"
        page.locator("[name=mode]").select_option("exact")
        assert not page.locator("[name=check]").input_value()
        page.locator("[name=mode]").select_option("review")
        assert page.locator("[name=check]").input_value() == "Test in a browser"
        assert page.locator("[name=deadline]").input_value() == "10m"
        assert page.locator("[name=max_calls]").input_value() == "8"
        assert page.locator(".part textarea").first.input_value() == "Outline"
        page.locator("[data-action=remove-part]").click()
        page.locator("[name=instructions]").fill("Create a single HTML page with a Try button")
        send.click()
        assert post.call_count == 2
        page.locator("[name=allow_cloud]").check()
        send.click()
        page.locator(".lane .card.needs_test").wait_for()
        page.locator(".downloads a[download]").wait_for()
        page.locator("#board").click()
        page.get_by_role("heading", name="Project board").wait_for()
        with page.expect_download() as candidate:
            page.locator(".card.needs_test a[download]").click()
        assert candidate.value.suggested_filename == "index.html"
        assert "<button>Try" in candidate.value.path().read_text()
        page.locator(".card.needs_test .open-task").click()
        with page.expect_download() as dl:
            page.get_by_text("Download index.html", exact=False).click()
        assert dl.value.suggested_filename == "index.html"
        assert "<button>Try" in dl.value.path().read_text()
        with (
            tempfile.TemporaryDirectory() as destination,
            patch("myrmia.downloads.MAC", True),
            patch("myrmia.downloads.FOLDER", Path(destination)),
            patch("myrmia.downloads.subprocess.run") as reveal,
        ):
            page.reload()
            page.locator("[data-action=download]").click()
            page.locator("#notice").filter(has_text="Saved to").wait_for()
            saved = Path(destination) / "index.html"
            assert "<button>Try" in saved.read_text()
            page.locator("#board").click()
            page.locator(".needs_test [data-action=reveal]").click()
            page.locator("#notice").filter(has_text="Revealed").wait_for()
            assert reveal.call_args.args[0] == ["/usr/bin/open", "-R", str(saved)]
            page.locator(".needs_test .open-task").click()
        page.locator("[data-action=result]").click()
        page.locator("[name=verdict]").select_option("note")
        page.locator("[name=note]").fill("The page loads.")
        send.click()
        page.get_by_text("Browser test observation").wait_for()
        page.locator("[data-action=result]").click()
        page.locator("[name=verdict]").select_option("pass")
        page.locator("[name=note]").fill("Clicked Save and inspected the result.")
        file = page.locator(".export [type=file]")
        payload = dict(name="9b711151-9a64", mimeType="application/json", buffer=b'{"private":1}')
        file.set_input_files(payload)
        page.get_by_text("Filename mismatch", exact=False).wait_for()
        send.click()
        page.locator(".error").filter(has_text="Expected sample.json").wait_for()
        file.set_input_files(dict(payload, name="sample.json"))
        page.locator(".export [type=checkbox]").check()
        send.click()
        page.get_by_text("Browser-tested artifacts").wait_for()
        assert post.call_count == 3
        assert "Try button" in post.call_args.args[1]["messages"][-1]["content"]
        assert '"private"' not in page.request.get(url + "/api/state").text()
        assert "saved sample.json" in page.request.get(url + "/api/state").text()
        assert "dummy-private-key" not in page.request.get(url + "/api/state").text()
        assert not errors, errors


def exercise_auto_draft(page, url):
    page.set_default_timeout(6000)
    response = page.request.post(
        url + "/api/workers",
        data=dict(model="qwen-test", endpoint="http://127.0.0.1:1234/v1", tier=1),
    )
    assert response.ok
    first = dict(title="Auto", instructions="Make a timeline", check="Check both events")
    second = dict(first, title="Updated", instructions="Use seconds")
    with patch(
        "myrmia.workers.openai_compat._post_json",
        side_effect=[reply(json.dumps(first)), reply(json.dumps(second))],
    ) as post:
        page.goto(url)
        page.locator("[data-action=new]").click()
        page.get_by_text("Classify with selected local model", exact=True).wait_for()
        page.locator("[name=goal]").fill("Create a timeline")
        page.locator("[name=title]").focus()
        page.locator("#draft-status").filter(has_text="Review the draft").wait_for()
        assert page.locator("[name=title]").input_value() == "Auto"
        page.locator("[name=instructions]").fill("Use milliseconds")
        page.locator("#draft").click()
        page.locator("#draft-status").filter(has_text="Review the draft").wait_for()
        assert page.locator("[name=title]").input_value() == "Updated"
        assert page.locator("[name=instructions]").input_value() == "Use milliseconds"
        assert post.call_count == 2
        page.locator("dialog [data-action=server]").click()
        page.locator("[name=endpoint]").fill("compute:11434")
        page.locator("[name=model]").fill("ssh-example")
        page.locator("dialog button[type=submit]").click()
        page.locator("[name=worker]").wait_for()
        assert "ssh-example" in page.locator("[name=worker] option:checked").inner_text()
        assert page.locator("[data-action=feedback-model]").is_hidden()
        assert page.locator("[name=instructions]").input_value() == "Use milliseconds"
        assert not page.locator("[name=allow_cloud]").is_checked()
        page.keyboard.press("Escape")


def exercise_agent(page, url):
    page.set_default_timeout(10000)
    page.goto(url)
    page.locator("[data-action=new]").click()
    page.locator("[name=title]").fill("Browser QA")
    page.locator("[name=goal]").fill("Create a single HTML page")
    page.locator("[name=instructions]").fill("Export features:\n- Name the file\n- Preserve data")
    page.locator("[name=check]").fill("1. Click Save\n2. Reopen sample.json")
    page.locator("[name=max_calls]").fill("4")
    html = """<html><a id="save" download="sample.json" href="data:application/json,%7B%22ok%22%3A1%7D">Save</a></html>"""
    with patch(
        "myrmia.workers.openai_compat._post_json",
        side_effect=[
            reply(html),
            reply('{"actions":[["inspect","#save"],["click","#save"]]}'),
            reply('{"actions":[["viewport",390,740],["inspect","body"]]}'),
            reply(
                '{"verdict":"PASS","evidence":"Step 2 saved sample.json and the parsed file contains ok=1."}'
            ),
        ],
    ) as post:
        page.locator("dialog [type=submit]").click()
        page.locator(".instructions summary").click()
        assert page.locator(".instructions li").count() == 2
        assert (
            page.locator(".instructions li").first.evaluate(
                "e=>getComputedStyle(e,'::before').content"
            )
            == "none"
        )
        page.locator(".card.done .open-task").click()
        page.get_by_text("Browser-tested artifacts").wait_for()
        page.get_by_text("Reopened sample.json").first.wait_for()
        assert page.locator(".check .prose ol li").count() == 2
        assert (
            page.locator(".check .prose ol").evaluate("e=>getComputedStyle(e).listStyleType")
            == "decimal"
        )
        assert post.call_count == 4
        prompt = post.call_args.args[1]["messages"][-1]["content"]
        history = json.loads(prompt.splitlines()[-1])
        assert history["downloads"][0]["name"] == "sample.json"
        assert history["downloads"][0]["valid"]
        assert history["trace"][-1]["width"] == 390
        assert "sample.json" in page.locator(".activity").inner_text()
        assert "4 calls" in page.locator(".under").inner_text()


def exercise_planned_page(page, url):
    page.set_default_timeout(12000)
    page.goto(url)
    page.locator("[data-action=new]").click()
    page.fill("[name=title]", "Distance")
    page.fill("[name=goal]", "Make a distance converter")
    page.fill("[name=check]", "Click Go and see 2000.")
    page.select_option("[name=mode]", "page")
    assert page.input_value("[name=max_calls]") == "16"
    assert page.locator(".subtasks").is_hidden()
    assert page.input_value("[name=check]") == "Click Go and see 2000."
    assert page.locator("#page-info").is_visible()
    page.select_option("[name=mode]", "review")
    page.fill("[name=max_calls]", "4")
    page.set_input_files(
        "[name=files]", {"name": "invoice.csv", "mimeType": "text/csv", "buffer": b"a,b"}
    )
    page.select_option("[name=mode]", "page")
    assert page.input_value("[name=mode]") == "review"
    assert page.locator("#mode-status").is_visible()
    assert page.locator("[name=files]").evaluate("e=>e.files.length") == 1
    page.set_input_files("[name=files]", [])
    page.select_option("[name=mode]", "page")
    assert page.input_value("[name=max_calls]") == "4"
    assert not page.locator("[name=max_calls]").evaluate("e=>e.checkValidity()")
    page.fill("[name=max_calls]", "16")
    plan = dict(
        functions=[dict(signature="convert(km)", contract="Convert km to meters.")],
        checks="Check meters.",
    )
    html = """<html><button onclick="this.textContent=convert(2)">Go</button></html>"""
    with patch(
        "myrmia.workers.openai_compat._post_json",
        side_effect=[
            reply(json.dumps(plan)),
            reply("function convert(km){return km*1000}"),
            reply("PASS"),
            reply(html),
            reply('{"actions":[["click","button"]]}'),
            reply('{"verdict":"PASS","evidence":"Step 1 shows 2000."}'),
        ],
    ) as post:
        page.locator("dialog [type=submit]").click()
        page.locator(".card.done").filter(has_text="convert(km)").wait_for()
        page.locator(".card.done").filter(has_text="Distance").locator(".open-task").click()
        page.get_by_text("Browser-tested artifacts").wait_for()
        page.locator(".activity").get_by_text("Page plan", exact=True).wait_for()
        assert "2000" in post.call_args.args[1]["messages"][-1]["content"]
        assert post.call_count == 6


def exercise_documents(page, url):
    page.set_default_timeout(12000)
    page.goto(url)
    page.locator("[data-action=new]").click()
    page.fill("[name=title]", "Reading notes")
    page.fill("[name=goal]", "Summarize the guide in report.txt")
    page.fill("[name=check]", "Summarizes the guide")
    page.locator("[name=files]").set_input_files(
        dict(name="guide.md", mimeType="text/plain", buffer=b"Project guide and notes.\n" * 850)
    )

    def respond(url, payload, **kwargs):
        prompt = payload["messages"][-1]["content"]
        if (
            "LOOKUP" in prompt
            and "# Goal" in prompt
            and "Retrieved evidence" not in prompt
            and "acceptance checker" not in prompt
        ):
            return reply('LOOKUP {"kind":"source","node":"doc-000001"}')
        return reply(
            "PASS. Notes covered." if "acceptance checker" in prompt else "**Project** notes."
        )

    with (
        patch("myrmia.documents.context", return_value=4096),
        patch("myrmia.workers.openai_compat._post_json", side_effect=respond),
    ):
        page.once("dialog", lambda d: d.dismiss())
        page.locator("dialog [type=submit]").click()
        page.locator(".error").filter(has_text="Adjust the call limit").wait_for()
        assert "sections" in page.inner_text("#document-note")
        assert page.input_value("[name=max_calls]") == "8"
        page.once("dialog", lambda d: d.accept())
        page.locator("dialog [type=submit]").click()
        page.locator(".document-progress").filter(has_text="Merge 2").wait_for()
        page.get_by_text("Summary ready for the final task").wait_for(timeout=25000)
        page.locator("[data-action=continue]").wait_for()
        assert not page.locator(".alert").count()
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.locator(".doc-result").click()
        page.locator(".source-notes summary").click()
        assert "guide.md" in page.inner_text(".source-notes pre")
        page.locator(".activity").get_by_text("Read source", exact=False).wait_for()
        page.locator(".activity").get_by_role("link", name="guide.md", exact=False).click()
        page.get_by_text("Summary must contain text", exact=False).wait_for()
        assert page.inner_text(".reading-output .reading-text") == "Project notes."
        assert page.inner_text(".reading-output .reading-text strong") == "Project"
        assert "Project guide and notes." in page.inner_text(".reading .passage")
        page.locator(".reading-output a").click()
        page.get_by_text("Merged summary", exact=True).wait_for()
        assert page.locator(".reading-input .reading-text").first.inner_text() == "Project notes."
        assert page.locator(".reading-input .reading-text strong").first.inner_text() == "Project"
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.click("#board")
        page.locator(".document-progress").wait_for()


def exercise_reading(page, url):
    """Watch the actual paced Python readers and open their source and result."""
    page.set_default_timeout(15000)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    with patch("myrmia.downloads.MAC", False):
        page.set_viewport_size({"width": 360, "height": 800})
        page.goto(url + "/#board")
        page.get_by_role("button", name="Reading Oz", exact=False).click()
        panel = page.get_by_role("region", name="Document processing · Reading Oz")
        panel.locator(".doc-row summary .running").first.wait_for()
        assert page.url.endswith("#board")
        assert "3 files" in panel.inner_text()
        assert panel.locator(".doc-row").count() == 4
        row = panel.locator(".doc-row").first
        assert "Wonderful Wizard of Oz" in row.inner_text()
        assert "Oz reader" in row.inner_text()
        summary = row.locator("summary")
        summary.focus()
        page.keyboard.press("Enter")
        row.locator(".doc-task .done").first.wait_for()
        assert row.get_attribute("open") is not None
        assert summary.evaluate("el => el === document.activeElement")
        assert row.get_by_role("progressbar", name="Wonderful Wizard", exact=False).evaluate(
            "bar => bar.value > 0 && bar.value <= bar.max"
        )
        assert "Bytes 1–" in row.locator(".doc-task").first.inner_text()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        row.locator(".doc-task").first.click()
        page.get_by_text("Summary must contain text", exact=False).wait_for()
        page.get_by_text("Section summary", exact=True).wait_for()
        assert page.locator(".passage mark").count() == 3
        assert "3 mentions of Dorothy" in page.inner_text(".reading-output")
        page.locator(".under a").click()
        panel.get_by_text("Collection summary").click()
        panel.locator(".doc-row[open] .doc-task").first.wait_for()
        panel.get_by_text("Review result and sources", exact=False).wait_for(timeout=35000)
        assert panel.locator("progress").evaluate_all(
            "bars => bars.length > 4 && bars.every(b => b.value === b.max)"
        )
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        with page.expect_download() as result:
            page.get_by_text("Download references.txt", exact=False).click()
        assert result.value.suggested_filename == "references.txt"
        report = result.value.path().read_text()
        assert "The Wonderful Wizard of Oz.txt · 13 mentions" in report
        assert "The Marvelous Land of Oz.txt · 0 mentions" in report
        assert "Ozma of Oz.txt · 5 mentions" in report
        page.click("#board")
        page.locator('[data-task^="reading-"][data-task$=":doc-000005"] .open-task').first.click()
        page.get_by_text("Merged summary", exact=True).wait_for()
        assert "8 + 6 matches − 1 repeated = 13" in page.inner_text(".reading")
        story = page.inner_text(".reading-output .reading-text")
        assert "cyclone lifts the house" in story
        with page.expect_download() as summary_download:
            page.get_by_text("Download summary.txt", exact=False).click()
        assert summary_download.value.suggested_filename == "summary.txt"
        assert story in summary_download.value.path().read_text()
        assert page.locator(".reading-input mark").all_text_contents() == ["2764", "2764"]
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.locator(".reading-input a").last.click()
        page.get_by_text("Section summary", exact=True).wait_for()
        assert page.locator(".passage mark").count() == 6
        page.locator(".reading-output a").click()
        page.get_by_text("Merged summary", exact=True).wait_for()
        assert "13 mentions" in page.inner_text(".reading-output")
        assert not errors, errors
    page.close()


def exercise_large_collection(page, url):
    """Stress the project renderer with a large snapshot without dispatching workers."""
    run = dict(id="large", title="Archive", status="running")
    tasks = []
    for index in range(2400):
        file = f"Book {index // 60}.txt"
        tasks.append(
            dict(
                id=f"large:doc-{index:06d}",
                run_id="large",
                parent_id="large:root",
                worker_id="reader",
                title=f"{file} · section {index % 60 + 1}",
                status=["running", "checking", "blocked", "waiting"][index]
                if index < 4
                else "ready",
                document=json.dumps(dict(file=file, level=0, start=index, end=index + 100)),
            )
        )
    page.route(
        "**/api/projects",
        lambda route: route.fulfill(
            json=dict(runs=[run], tasks=tasks, workers=[dict(id="reader", name="Local reader")])
        ),
    )
    page.set_default_timeout(5000)
    page.goto(url + "/#board")
    page.locator(".boardtitle").get_by_text("2 active", exact=True).wait_for()
    assert page.locator(".lane.running h3 span").inner_text() == "2"
    assert page.locator(".lane.queued h3 span").inner_text() == "2397"
    assert page.locator(".lane.blocked h3 span").inner_text() == "1"
    assert page.locator(".lane.queued .card").count() == 24
    assert page.locator(".doc-row").count() == 24
    assert not page.locator(".doc-task").count()
    page.locator(".doc-row summary").first.click()
    page.locator(".doc-row .more").click()
    assert page.locator(".doc-task").count() == 48
    page.locator(".doc-row summary").first.click()
    page.locator(".doc-task").first.wait_for(state="detached")
    page.locator(".document-progress > .more").click()
    assert page.locator(".doc-row").count() == 40
    page.locator(".lane.queued .more").click()
    assert page.locator(".lane.queued .card").count() == 48
    page.close()


def exercise_invalid_downloads():
    from myrmia.browser import check

    for html, why in (
        (
            '<button id="save">Save</button><script>let a=document.createElement("a");a.download="items.json";</script>',
            "Missing downloads",
        ),
        ('<a id="save" download="items.json" href="data:,not-json">Save</a>', "Unverified exports"),
        (
            '<a id="save" download="wrong.json" href="data:application/json,%7B%7D">Save</a>',
            "Missing downloads",
        ),
        (
            '<button id="save">Save</button><script src="https://example.invalid/x.js"></script>',
            "blocked resources",
        ),
    ):
        replies = iter(['{"actions":[["click","#save"]]}', '{"verdict":"PASS","evidence":"Saved"}'])
        passed, evidence = check(
            html.encode(),
            "Export items.json",
            lambda *args: next(replies),
            lambda *args: None,
            lambda: False,
        )
        assert passed is None and why in evidence, (why, passed, evidence)


def exercise_routing(page):
    from myrmia import Client, ConfidenceGate, Route, Router

    with tempfile.TemporaryDirectory() as tmp, Client(tmp) as client:
        general = client.add_worker("general")
        router = Router(
            lambda _: ("lookup", 0.15),
            {"lookup": Route(client.add_worker("small"))},
            fallback=Route(general, plan=False),
            gate=ConfidenceGate(0.6),
        )
        with patch(
            "myrmia.workers.openai_compat._post_json", side_effect=[reply("BA"), reply("PASS")]
        ):
            client.ask("Return initials", router=router)
        run = client.runs()[0]
        with client.board() as url:
            page.goto(url + "/#run/" + run["id"])
            page.locator(".open-task").first.click(timeout=5000)
            page.get_by_text("Fallback to " + general, exact=True).wait_for(timeout=5000)
            page.get_by_text("lookup · score 0.150 · below cutoff · One author").wait_for(
                timeout=5000
            )
    page.close()


@patch.dict(os.environ, {"MYRMIA_OPENJEV": "off"})
def main():
    from tests.browser_runtime import chromium, fixture_browser_args

    with fixture_browser_args():
        exercise_invalid_downloads()
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as playwright:
        store = Store(tmp)
        controller = Controller(store)
        server, stop = make_server(controller, port=0)
        thread = threading.Thread(target=server.serve_forever)
        ticker = threading.Thread(target=tick_loop, args=(controller.tick, stop))
        thread.start()
        ticker.start()
        try:
            browser = chromium(playwright)
            exercise_routing(browser.new_page())
            exercise_canvas(browser.new_page())
            exercise(browser.new_page(), f"http://127.0.0.1:{server.server_port}")
            exercise_first_worker(browser.new_page(), f"http://127.0.0.1:{server.server_port}")
            exercise_models(browser.new_page(), f"http://127.0.0.1:{server.server_port}")
            exercise_auto_draft(browser.new_page(), f"http://127.0.0.1:{server.server_port}")
            agent_page = browser.new_page()
            with fixture_browser_args():
                exercise_agent(agent_page, f"http://127.0.0.1:{server.server_port}")
            planned_page = browser.new_page()
            with fixture_browser_args():
                exercise_planned_page(planned_page, f"http://127.0.0.1:{server.server_port}")
            exercise_documents(browser.new_page(), f"http://127.0.0.1:{server.server_port}")
            exercise_reading(browser.new_page(), f"http://127.0.0.1:{server.server_port}")
            exercise_large_collection(browser.new_page(), f"http://127.0.0.1:{server.server_port}")
            browser.close()
        finally:
            stop.set()
            server.shutdown()
            thread.join()
            server.server_close()
            ticker.join()
            controller.close()
            store.close()
    print("Browser walkthrough passed")


if __name__ == "__main__":
    main()
