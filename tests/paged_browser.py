"""Exercise the live paged reading view with a paused worker in Chromium."""

import os
from tempfile import TemporaryDirectory
from threading import Event

from playwright.sync_api import sync_playwright

from myrmia.freight import freight
from myrmia import Client, DocumentOptions, Job


def exercise(page):
    release = Event()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(8000)

    def answer(req):
        if req.meta["section"]:
            release.wait(12)
            return "Part 8 classifies chilled food as class B. West accepts it."
        return "West"

    with TemporaryDirectory() as tmp, Client(tmp, max_workers=1) as client:
        worker = client.scripted("Reader", answer)
        job = Job(
            "Which depot can ship chilled goods?",
            worker,
            "West",
            title="Checking a shipment",
            filename="answer.txt",
            files=freight(),
            max_calls=40,
            documents=DocumentOptions(evidence_fraction=0.6, context=4096, summary_bytes=400),
        )
        run = client.submit(job)
        with client.board() as address:
            try:
                page.goto(address + "/#run/" + run.id)
                page.locator(".trace-strip a").filter(has_text="Extract").first.click()
                page.locator(".trace-detail .trace-source summary").first.click()
                page.wait_for_selector(".trace-source[open] .reading-text")
                selected = page.url
                release.set()
                page.wait_for_selector(".trace-center .done")
                assert page.url == selected
                assert page.locator(".trace-source[open]").count()
                assert "class B" in page.locator(".trace-detail").inner_text()
                page.locator(".trace-side.to a").first.click()
                page.wait_for_selector(".trace-side.from a")
                page.locator(".trace-map .doc-heading span").filter(has_text="Live").wait_for(
                    state="hidden"
                )
                assert run.status == "completed", run.snapshot()["run"]
                page.locator(".trace-strip a").filter(has_text="Revisit").first.click()
                page.wait_for_selector(".trace-detail .trace-source")
                page.wait_for_selector(".trace-comparison a")
                assert "Rereading" in page.locator(".trace-comparison").inner_text()
                assert "Combine" in page.locator(".trace-strip").inner_text()
                assert "Merge" in page.locator(".trace-side.from").inner_text()
                tree = page.locator(".tree-window")
                assert tree.locator(".tree-node").count() == len(run.snapshot()["tasks"])
                assert tree.locator(".branch").count() == len(run.snapshot()["tasks"]) - 1
                assert tree.locator(".tree-cross").count() > 0
                page.locator("[data-action=tree-links]").click()
                assert not tree.locator(".tree-cross").first.is_visible()
                page.locator("[data-action=tree-links]").click()
                width = tree.locator("svg").bounding_box()["width"]
                page.locator("[data-action=tree-in]").click()
                assert tree.locator("svg").bounding_box()["width"] > width
                page.locator("[data-action=tree-fit]").click()
                tree.locator(".tree-node").filter(has_text="Root").click()
                page.wait_for_selector(".trace-side.from .reading-text")
                assert page.locator(".trace-side.from .reading-text").count() == 2
                tree.locator(".tree-source").last.click()
                page.wait_for_selector(".trace-source[open]")
                assert "Glossary" in page.locator(".trace-source[open]").inner_text()
                page.locator(".trace-source[open] summary").first.click()
                tree.locator(".tree-source").last.click()
                page.wait_for_selector(".trace-source[open]")
                page.locator("[data-action=find]").click()
                page.locator("input[name=literal]").fill("Chilled food is class")
                page.locator("dialog button[type=submit]").click()
                page.locator("#exact-results a").first.wait_for()
                assert "1 match" in page.locator("#exact-results").inner_text()
                page.locator("#exact-results a").first.click()
                page.locator(".trace-strip a").filter(has_text="Revisit").first.click()
                page.wait_for_selector(".trace-comparison a")
                if target := os.getenv("TRACE_SCREENSHOT"):
                    page.locator(".trace-map").screenshot(path=target)
                page.set_viewport_size({"width": 375, "height": 812})
                assert page.evaluate("document.body.scrollWidth <= innerWidth")
                page.locator(".trace-center a").click()
                page.wait_for_selector(".reading-context .trace-source")
                page.locator(".trace-source summary").first.click()
                assert "Part 1" in page.locator(".reading-context").inner_text()
                page.set_viewport_size({"width": 1280, "height": 940})
                page.goto(address + "/#board")
                page.locator("main [data-action=new]").first.click()
                page.locator("dialog [data-category=B]").click()
                page.locator(".trace-map [data-category=A]").wait_for()
                page.locator(".trace-strip a").filter(has_text="Answer").click()
                page.get_by_text("West can ship chilled food.", exact=False).first.wait_for(
                    timeout=22000
                )
                page.locator(".trace-bars a").first.click()
                page.wait_for_selector(".trace-source summary")
                page.locator(".trace-map [data-category=A]").click()
                page.locator(".trace-map [data-category=B]").wait_for()
                page.locator(".trace-strip a").filter(has_text="Answer").click()
                page.get_by_text("East can ship chilled food.", exact=False).first.wait_for(
                    timeout=22000
                )
                assert not errors, errors
            finally:
                release.set()


if __name__ == "__main__":
    from tests.browser_runtime import chromium

    with sync_playwright() as pw:
        browser = chromium(pw)
        exercise(browser.new_page())
        browser.close()
