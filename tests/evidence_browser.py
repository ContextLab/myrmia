"""Exercise live evidence navigation with a scripted, offline adapter in Chromium."""

import io
import json
from tempfile import TemporaryDirectory
from threading import Event
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from myrmia import Client
from myrmia.delivery import digest
from tests.test_evidence_board import QueryModel, ReportModel


class Hold(QueryModel):
    release = Event()

    def reply(self, q):
        if q["role"] == "continue":
            return "I can't help with illegal activities."
        if q["role"] == "search":
            assert self.release.wait(45)
        if q["role"] == "answer" and "Ownership?" in q["question"]:
            return "Mira owns the **photograph**. <img src=x> | A"
        return super().reply(q)


def exercise(page, address, reader):
    issues = []
    page.on("pageerror", lambda exc: issues.append(str(exc)))
    page.set_default_timeout(10000)
    page.goto(address.rstrip("/") + "/static/complete.html")
    page.locator("#method").select_option("report")
    page.locator("[name=assurance]").select_option("closure-compiled")
    expect(page.locator("#proof-scope")).to_contain_text("compiled checker")
    page.locator("[name=assurance]").select_option("replay")
    page.locator("textarea").fill("Where was the owner born? <img src=x>")
    page.locator("[name=context]").fill("1024")
    files = [
        b"Mira owns the photograph.\r\n",
        b"Mira was born in Helsinki.",
        b"<script>evil()</script>",
        b"Other notes.",
        b"",
    ]
    page.locator("[type=file]").set_input_files(
        [dict(name="notes.txt", mimeType="text/plain", buffer=b) for b in files]
    )
    page.get_by_text("Preview reading").click()
    expect(page.locator("#status")).to_have_text("Preview")
    expect(page.locator("#resources")).to_contain_text("Estimated calls")
    expect(page.locator("#publication")).to_be_hidden()
    rid = parse_qs(urlsplit(page.url).query)["id"][0]
    page.locator("#start").click()
    expect(page.locator("#live-evidence")).to_contain_text("waiting")
    expect(page.locator("#plan")).to_contain_text("Scripted model")
    expect(page.locator("#scratch-work")).to_contain_text("1 waiting for replies")
    expect(page.locator("#tree-work")).to_contain_text("nodes complete")
    expect(page.locator("#work")).to_contain_text("1 of 1 slots active")
    page.locator('#live-evidence [data-kind="questions"]').click()
    expect(page.locator("#turns")).to_contain_text("Waiting for a reply")
    page.locator('#indexes [data-kind="messages"]').click()
    expect(page.locator("#turns")).to_contain_text("FIND born")
    expect(page.locator("#turns")).to_contain_text("The biography gives a birthplace.")
    page.reload()
    expect(page.locator("#turns")).to_contain_text("The biography gives a birthplace.")
    page.locator('#indexes [data-kind="questions"]').click()
    expect(page.locator("#turns")).to_contain_text("Waiting for a reply")
    export = address.rstrip("/") + "/api/complete/export?id=" + rid + "&kind="
    assert page.request.get(export + "markdown").status == 400
    Hold.release.set()
    expect(page.locator("#status")).to_have_text("Complete")
    expect(page.locator("#turns")).to_contain_text("Reopened every source")
    page.locator('#indexes [data-kind="requests"]').click()
    expect(page.locator("#turns .note-warning").first).to_contain_text("safety or legality")
    expect(page.locator("#turns")).to_contain_text(
        "Final reply · I can't help with illegal activities."
    )
    expect(page.locator("#answer strong")).to_have_text("photograph")
    expect(page.locator("main img,main script")).to_have_count(0)
    expect(page.locator("#answer")).to_contain_text("<img src=x>")
    decision = page.locator('#answer [data-kind="decision"]').first
    decision.focus()
    page.keyboard.press("Enter")
    expect(page.locator("#page-name")).to_contain_text("Decision #")
    expect(page.locator("#turns")).to_contain_text("SUPPORTED")
    page.locator("#turns button").filter(has_text="Support check").click()
    expect(page.locator("#turns")).to_contain_text("Exact prompt")
    page.locator('#turns [data-kind="source"]').first.click()
    expect(page.locator("#source-text")).to_be_visible()
    before = page.locator("#source-text").text_content()
    page.set_viewport_size(dict(width=320, height=720))
    page.reload()
    expect(page.locator("#source-text")).to_be_visible()
    assert page.locator("#source-text").text_content() == before
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    page.locator('#turns [data-kind="call"]').first.click()
    expect(page.locator("#turns")).to_contain_text("Used by")
    page.locator('#indexes [data-kind="calls"]').click()
    expect(page.locator('#turns [data-kind="call"]')).to_have_count(16)
    page.get_by_role("button", name="Next page", exact=True).click()
    expect(page.locator("#turns")).to_contain_text("Call #17")
    page.get_by_role("button", name="Previous page", exact=True).click()
    expect(page.locator("#turns")).to_contain_text("Call #1 ·")
    with page.expect_download() as download:
        page.locator("#download").click()
    assert download.value.suggested_filename == "report.md"
    report = download.value.path().read_bytes()
    assert b"Mira owns the **photograph**." in report
    with page.expect_download() as download:
        page.locator("#manifest").click()
    manifest = json.loads(download.value.path().read_bytes())
    assert manifest["sha256"] == digest(report)
    assert len(manifest["assertions"]) == 2
    with reader.connection(rid) as db:
        db.execute("DELETE FROM ev_results WHERE id=1")
    page.reload()
    expect(page.locator("#error")).to_be_visible()
    expect(page.locator("#publication")).to_be_hidden()
    for kind in ("manifest", "markdown"):
        assert page.request.get(export + kind).status == 400
    reader.native_factory = ReportModel
    report_id = reader.stage(
        [("part.txt", io.BytesIO(f"Event {i} begins.".encode())) for i in range(6)],
        worker="native",
        context=1024,
        operation="evidence",
        format="report",
        goal="Summarize each event.",
        sections=6,
    )["id"]
    reader.start(report_id)
    assert reader.wait(report_id)["status"] == "complete"
    page.goto(address.rstrip("/") + "/static/complete.html?id=" + report_id)
    expect(page.locator("#answer article")).to_have_count(4)
    page.get_by_role("button", name="Next assertions").click()
    expect(page.locator("#answer article")).to_have_count(2)
    page.reload()
    expect(page.locator("#answer")).to_contain_text("This is section 6.")
    page.locator("#answer article").last.locator("summary").click()
    page.locator("#answer article").last.locator("details button").last.click()
    expect(page.locator("#turns")).to_contain_text("section_check")
    page.get_by_role("button", name="Return to assertion #6").click()
    expect(page.locator("#answer article")).to_have_count(1)
    with page.expect_download() as download:
        page.locator("#download").click()
    contents = download.value.path().read_bytes()
    assert b"This is section 1." in contents and b"This is section 6." in contents
    assert not issues, issues


if __name__ == "__main__":
    from tests.browser_runtime import chromium

    with TemporaryDirectory() as tmp, Client(tmp) as client, client.board() as url:
        client.complete_reader.native_factory = Hold
        with sync_playwright() as pw:
            browser = chromium(pw)
            try:
                exercise(browser.new_page(), url, client.complete_reader)
            finally:
                Hold.release.set()
                browser.close()
