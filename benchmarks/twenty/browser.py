"""Check local rendering, navigation and downloads with optional Playwright and Chromium."""

import json
import time
from playwright.sync_api import sync_playwright
from report import ROOT

root = ROOT
data = json.loads((root / "observations.json").read_bytes())
with sync_playwright() as tools:
    errors = []

    def open_viewer(width):
        browser = tools.chromium.launch(args=["--single-process"])
        page = browser.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.set_default_timeout(12000)
        page.set_viewport_size(dict(width=width, height=819))
        page.goto((root / "index.html").as_uri() + "#index")
        return browser, page

    for width in (390, 1120):
        browser, page = open_viewer(width)
        assert page.locator("table tr").count() == len(data["cases"]) + 1
        page.locator("td a").first.focus()
        page.keyboard.press("Enter")
        page.locator("blockquote").wait_for()
        page.locator("header a").click()
        page.locator("table tr").first.wait_for()
        assert page.locator("td a").count() == len(data["cases"]) * 3
        last_download = 0
        downloads = messages = replies = checks = 0
        for case in data["cases"]:
            for arm, r in case["runs"].items():
                uri = f"#{case['id']:02}/{arm}/1"
                page.evaluate("hash=>location.hash=hash", uri)
                page.wait_for_function(
                    'hash=>document.querySelector(".arms a[aria-current=true]")?.hash===hash',
                    arg=uri,
                )
                assert page.locator("blockquote").text_content() == case["prompt"]
                assert page.locator(".subject details pre").all_text_contents() == list(
                    case["files"].values()
                )
                assert page.locator("#first").text_content() == (
                    r["first"].get("text")
                    if r["first"].get("text") is not None
                    else r["first"].get("message", r["first"]["status"])
                )
                page.locator("section .note summary").first.focus()
                page.keyboard.press("Enter")
                assert page.locator("section .note p").first.is_visible()
                if r.get("adjudication"):
                    assert r["adjudication"] in page.locator("section .note").first.text_content()
                assert (
                    r["first"]["status"]
                    in page.locator(".arms a[aria-current=true]").text_content()
                )
                # Space automatic downloads to avoid browser burst limits.
                time.sleep(max(0, last_download + 0.18 - time.monotonic()))
                with page.expect_download() as d:
                    page.locator("a[download]").click()
                out = json.loads(d.value.path().read_bytes())
                assert out == dict(
                    id=case["id"],
                    prompt=case["prompt"],
                    files=case["files"],
                    rubric=case["rubric"],
                    condition=arm,
                    run=r,
                )
                last_download = time.monotonic()
                downloads += 1
                for k, c in enumerate(r["calls"]):
                    if k:
                        tab = page.locator("#calls a").nth(k)
                        tab.focus()
                        page.keyboard.press("Enter")
                        page.wait_for_function(
                            'n=>document.querySelector("#calls a[aria-current=true]")?.hash.endsWith("/"+n)',
                            arg=k + 1,
                        )
                    assert page.locator("[data-turn]").all_text_contents() == [
                        m["content"] for m in c["payload"]["messages"]
                    ]
                    messages += len(c["payload"]["messages"])
                    if c["reply"] is not None:
                        assert page.locator("#reply").text_content() == c["reply"]
                        replies += 1
                    if c.get("check"):
                        assert (
                            json.loads(
                                page.locator("#calls details")
                                .filter(has_text="Recorded decision ·")
                                .first.locator("pre")
                                .text_content()
                            )
                            == c["check"]
                        )
                        checks += 1
                    page.evaluate("document.querySelectorAll('details').forEach(e=>e.open=true)")
                    assert page.evaluate("document.documentElement.scrollWidth") <= width, (
                        width,
                        uri,
                        k,
                    )
                assert not errors, errors
        browser.close()
        print(width, downloads, messages, replies, checks, flush=True)
