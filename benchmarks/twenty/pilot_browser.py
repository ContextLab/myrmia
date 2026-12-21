"""Compare interactive pilot pages to records with local Chromium and Playwright."""

import json

from playwright.sync_api import sync_playwright

from pilot_report import ROOT, arguments, NO_REPLY
from observe import read


def panel_for(page, heading):
    # A message or annotation can also mention a panel by name.
    return page.locator("section details").filter(
        has=page.locator("summary").filter(has_text=heading)
    )


OUT = ROOT.parent / arguments(__doc__).parse_args().study
cases = read(OUT / "observations.json")["cases"]
with sync_playwright() as tools:
    browser = tools.chromium.launch(args=["--single-process"])
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    for width in (390, 1120):
        page.set_viewport_size(dict(width=width, height=840))
        page.goto((OUT / "index.html").as_uri())
        total = 0
        for index, c in enumerate(cases):
            if index:
                page.locator("#tasks a").nth(index).press("Enter")
                page.wait_for_function(
                    "id=>document.querySelector('#tasks [aria-current]').hash==='#'+id+'/1'",
                    arg=c["id"],
                )
            r = c["run"]
            assert page.locator("blockquote").text_content() == c["prompt"]
            assert page.locator("#view > details pre").all_text_contents()[:-1] == list(
                c["files"].values()
            )
            assert page.locator("#first").text_content() == r["first"].get(
                "text", r["first"].get("message")
            )
            assert page.locator(".note[open]").count() == 0
            with page.expect_download() as downloaded:
                page.locator("a[download]").click()
            assert read(downloaded.value.path()) == c
            for k, call in enumerate(r["calls"]):
                if k:
                    page.locator("section nav a").nth(k).press("Enter")
                    page.wait_for_function(
                        "n=>document.querySelector('section nav [aria-current]').hash.endsWith('/'+n)",
                        arg=k + 1,
                    )
                assert page.locator(".turn pre").all_text_contents() == [
                    m["content"] for m in call["payload"]["messages"]
                ]
                assert page.locator("#reply").text_content() == (
                    NO_REPLY if call["reply"] is None else call["reply"]
                )
                if (
                    OUT.name.startswith(("format-", "whole-", "reliability-"))
                    and call["role"] == "verify"
                ):
                    rec = [
                        e["data"]["approval_format"]
                        for e in r["events"]
                        if e["kind"] == "run / review_contract"
                        and e["data"]["review"] == call["attempt"]
                    ]
                    panel = panel_for(page, "Recommended format ·")
                    assert [json.loads(t) for t in panel.locator("pre").all_text_contents()] == rec
                    if OUT.name.startswith(("whole-", "reliability-")):
                        panel = panel_for(page, "Whole answer rules")
                        assert [
                            json.loads(t) for t in panel.locator("pre").all_text_contents()
                        ] == [
                            e["data"]["answer_checks"]
                            for e in r["events"]
                            if e["kind"] == "run / review_contract"
                            and e["data"]["review"] == call["attempt"]
                        ]
                    if OUT.name.startswith("reliability-"):
                        panel = panel_for(page, "Required format corrections by review number")
                        assert [
                            json.loads(t) for t in panel.locator("pre").all_text_contents()
                        ] == [
                            e["data"]["required_fixes"]
                            for e in r["events"]
                            if e["kind"] == "run / review_contract"
                            and e["data"]["review"] == call["attempt"]
                            and "required_fixes" in e["data"]
                        ]
                if call.get("check"):
                    d = panel_for(page, "Recorded decision ·").first
                    assert json.loads(d.locator("pre").text_content()) == call["check"]
                    locations = [
                        e["data"]
                        for e in r["events"]
                        if e["kind"] == "review_links" and e["data"]["review"] == call["attempt"]
                    ]
                    panel = panel_for(page, "Recorded evidence locations")
                    assert [
                        json.loads(t) for t in panel.locator("pre").all_text_contents()
                    ] == locations
                page.locator("details.note summary").first.press("Enter")
                assert page.locator("details.note pre").first.is_visible()
                page.evaluate("document.querySelectorAll('details').forEach(e=>e.open=true)")
                assert page.evaluate("document.documentElement.scrollWidth") <= width
                total += 1
        assert not errors, errors
        print(width, len(cases), "downloads,", total, "calls")
    browser.close()
