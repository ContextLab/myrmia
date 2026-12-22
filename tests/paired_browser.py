"""Exercise the saved delivery walkthrough offline with Playwright and Chromium."""

from contextlib import closing
import json
from hashlib import sha256
from playwright.sync_api import sync_playwright
from tests.browser_runtime import chromium
from benchmarks.paired_recovery import ROOT, record, verify


def check(browser, width):
    data = record()
    verify(data)
    page = browser.new_page(
        viewport={"width": width, "height": 880}, accept_downloads=True, offline=True
    )
    page.set_default_timeout(4000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    url = (ROOT / "walkthrough.html").as_uri()
    page.goto(url)
    page.locator("#passes button").nth(1).press("Enter")
    page.wait_for_url("**#FO1/0")
    page.locator("#comment").press("Space")
    page.locator("article aside").wait_for()
    count = downloads = 0
    for key, r in data["rows"].items():
        events = r["trace"]["events"]
        sends = [e for e in events if e["kind"] == "send"]
        for i, note in enumerate(r["notes"]):
            page.goto(f"{url}#{key}/{i}")
            page.wait_for_function(
                "target=>document.querySelector('#steps a[aria-current]')?.hash===target",
                arg=f"#{key}/{i}",
            )
            page.get_by_text(note, exact=True).wait_for()
            assert not errors, errors
            assert page.evaluate("document.documentElement.scrollWidth") <= width, (key, i)
            assert page.locator("#steps a[aria-current]").count() == 1
            assert page.locator("article aside div").text_content() == note
            if not i:
                assert (
                    page.locator("article pre").first.text_content()
                    == r["trace"]["request"]["goal"]
                )
            j = i - (3 if r["pause"] else 1)
            if 0 <= j < len(sends):
                blocks = dict(
                    page.locator("article details").evaluate_all(
                        "xs=>xs.map(x=>[x.querySelector('summary').textContent,x.querySelector('pre').textContent])"
                    )
                )
                s = sends[j]["data"]
                assert json.loads(blocks["Full payload and tool settings"]) == s["payload"]
                receipt = next(
                    e for e in events if e["kind"] == "receive" and e["data"]["call"] == s["call"]
                )
                assert json.loads(blocks["Receipt"]) == receipt
                for n, message in enumerate(s["payload"]["messages"], 1):
                    visible = blocks[f"{n} · {message['role']}"]
                    if len(message) > 2:
                        assert json.loads(visible) == message
                    else:
                        assert visible == message["content"]
                if j == len(sends) - 1 and key[2] == "2":
                    verdict = json.loads(blocks["Controller · check"])["detail"]["verdict"]
                    assert verdict == ("PASS" if key[1] == "O" else "NO VERDICT")
                    assert (
                        "Controller · blocked"
                        if key[1] == "C"
                        else "Controller · artifact_published"
                    ) in blocks
            links = page.locator("a.download").all()
            if i == 0:
                expected = r["inputs"]
            elif i == 1 and r["pause"]:
                expected = [r["pause"]]
            elif i == len(r["notes"]) - 2:
                expected = r["files"]
            elif i == len(r["notes"]) - 1:
                expected = [r["trace"]]
            else:
                expected = []
            for link, f in zip(links, expected, strict=True):
                page.wait_for_timeout(175)  # Stay below the browser download rate limit.
                with page.expect_download() as event:
                    link.press("Enter")
                raw = event.value.path().read_bytes()
                if "body" in f:
                    assert (
                        raw == f["body"].encode()
                        and event.value.suggested_filename == f["path"].split("/")[-1]
                    )
                else:
                    assert json.loads(raw) == f
                    if f is r["trace"]:
                        assert all(
                            sha256(raw).hexdigest() == v["trace_download"]
                            for v in r["recovery"]["visits"]
                        )
                downloads += 1
            count += 1
    assert not errors, errors
    print(width, count, "steps", downloads, "downloads", flush=True)
    page.close()


if __name__ == "__main__":
    with sync_playwright() as engine, closing(chromium(engine)) as browser:
        for w in (390, 1280):
            check(browser, w)
