"""Verify the standalone diagnostic walkthrough offline at two viewport widths."""

import json
import os

from playwright.sync_api import sync_playwright
from benchmarks.recheck_report import ROOT, guide


def inspect(page, cases):
    page.goto((ROOT / "walkthrough.html").as_uri())
    assert page.locator("#example option").count() == 24
    for key, c in cases.items():
        page.select_option("#example", key)
        for i in range(7):
            page.wait_for_function(
                "([k,i])=>document.querySelector('#example').value===k && document.querySelector('main select').value===String(i) && document.title.startsWith(JSON.parse(document.getElementById('guide').textContent)[k].title)",
                arg=[key, i],
            )
            page.evaluate("document.querySelectorAll('details').forEach(d=>d.open=true)")
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), (key, i)
            assert page.get_attribute(".mate", "href") == f"#{c['mate']}/walk/{i}"
            assert page.locator(".study").is_visible()
            if i == 0:
                assert page.text_content(".request") == c["prompt"]
                assert page.locator(".original").all_text_contents() == list(c["files"].values())
            elif i == 4:
                assert page.text_content(".stop") == c["error"]
            elif i == 6:
                assert page.text_content(".reason") == c["key"]
                text = page.text_content("main")
                assert all(v["why"] in text for v in c["votes"])
                label = {
                    "fix": "Agreed correction",
                    "approve": "Correct approval"
                    if c["grade"]["draft"] == "good"
                    else "Incorrect approval",
                }.get(c["grade"]["status"], "Unresolved")
                assert label in text
            else:
                s = c["steps"][3 if i == 5 else i - 1]
                settings = dict(s["payload"])
                messages = settings.pop("messages")
                assert page.locator(".message").all_text_contents() == [
                    m["content"] for m in messages
                ]
                assert page.locator(".sample").all_text_contents() == [
                    c["files"][f["path"]] for f in s["samples"]
                ]
                assert json.loads(page.text_content(".settings")) == settings
                assert page.text_content(".reply") == s["reply"]
                assert s["payload"]["model"] in page.text_content(".who")
                if i == 5:
                    assert page.text_content(".wire") == s["wire"]
                    assert page.text_content(".instruction") == s["instruction"]
                    assert (
                        messages[0]["content"]
                        == c["steps"][2]["payload"]["messages"][0]["content"] + s["instruction"]
                    )
                    assert c["steps"][2]["tools"] in page.text_content(".prior")
                    assert "None." in page.text_content(".tools")
                else:
                    assert "No model ran" in page.text_content(".who")
                    assert s["tools"] == page.text_content(".tools")
                assert all(
                    x in page.text_content("main")
                    for x in ("Shared storage", "Other nodes", "Artifacts & records")
                )
            page.locator("#next").click()
        page.wait_for_function("()=>document.querySelector('main select').value==='0'")
    page.locator("main select").select_option("5")
    page.wait_for_selector(".wire", state="attached")
    page.locator(".mate").click()
    page.wait_for_function("k=>document.querySelector('#example').value===k", arg=c["mate"])
    page.locator("#previous").click()
    page.wait_for_selector(".stop")
    page.keyboard.press("ArrowRight")
    page.wait_for_selector(".wire", state="attached")


if __name__ == "__main__":
    cases = guide()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ["CHROMIUM"])
        for width in (390, 1280):
            errors = []
            page = browser.new_page(viewport=dict(width=width, height=800), offline=True)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.set_default_timeout(5000)
            inspect(page, cases)
            assert not errors, errors
            page.close()
            print(width, "verified 168 screens")
        browser.close()
