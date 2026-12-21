"""Verify every live walkthrough on desktop and mobile against the raw capture."""

from pathlib import Path
import json
from playwright.sync_api import sync_playwright


def read(p):
    return json.loads(p.read_bytes())


def main(root):
    directory = root / "report"
    with sync_playwright() as play:
        for width in [380, 1120]:
            browser = play.chromium.launch(args=["--single-process"])
            page = browser.new_page(viewport={"width": width, "height": 800})
            page.set_default_timeout(15000)
            page.goto((directory / "index.html").as_uri())
            paths = page.locator("td a").evaluate_all("links=>links.map(a=>a.href)")
            assert len(paths) == len(list(directory.glob("??-*.html"))) > 0
            assert {Path(url).stem for url in paths} == {
                f.parent.name
                for folder in ("baseline", "paired")
                for f in (root / folder).glob("??-*/first.json")
            }
            count = 0
            for url in paths:
                page.goto(url)
                name = Path(url).stem
                p = root / ("baseline" if name.endswith("-base") else "paired") / name
                trace = read(p / "trace.json")
                first = read(p / "first.json")
                ask = read(p / "ask.json")
                assert page.locator("blockquote").text_content() == ask["prompt"]
                assert page.locator("#files pre").all_text_contents() == list(
                    ask.get("files", {}).values()
                )
                with page.expect_download() as download:
                    page.locator("#save").click()
                record = read(download.value.path())
                assert (
                    record["trace"] == trace
                    and record["request"] == ask
                    and record["first"] == first
                )
                for i, body in enumerate(ask.get("files", {}).values()):
                    # Chromium throttles bursts of ten downloads per second.
                    if i and i % 5 == 0:
                        page.wait_for_timeout(1100)
                    with page.expect_download() as copy:
                        page.locator("#files a").nth(i).click()
                    assert copy.value.path().read_bytes() == body.encode()
                sends = [e["data"] for e in trace["events"] if e["kind"] == "send"]
                for i, call in enumerate(sends):
                    page.locator("nav a").nth(i + 1).press("Enter")
                    page.locator("nav a[aria-current]").filter(has_text=f"{i + 1} · ").wait_for()
                    messages = call["payload"]["messages"]
                    expected = [m["content"] for m in messages]
                    assert page.locator("article > pre").all_text_contents()[:-1] == expected
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                    receipt = next(
                        e
                        for e in trace["events"]
                        if e["kind"] in {"receive", "transport_error", "not_sent"}
                        and e["data"].get("call") == call["call"]
                    )
                    body = page.locator("article > pre").last.text_content()
                    if receipt["data"].get("content") is not None:
                        assert body == receipt["data"]["content"]
                    else:
                        assert json.loads(body) == receipt["data"]
                    timing = (
                        page.locator("article details")
                        .filter(has=page.locator("summary", has_text="Timing and tokens"))
                        .locator("pre")
                    )
                    assert json.loads(timing.text_content()) == read(p / "usage.json")["calls"][i]
                    count += 1
                page.get_by_role("link", name="Outcome").click()
                page.locator("nav a[aria-current]").filter(has_text="Outcome").wait_for()
                page.locator("article > pre").first.wait_for()
                assert page.locator("article > pre").first.text_content() == first.get(
                    "text", first.get("message")
                )
                assert ("No delivery" in page.locator("#status").text_content()) == (
                    first["status"] == "exception"
                )
                for i, f in enumerate(sorted(p.glob("opened-*"))):
                    with page.expect_download() as copy:
                        page.locator("article a[download]").nth(i).click()
                    assert copy.value.path().read_bytes() == f.read_bytes()
                page.get_by_role("link", name="Full trace").click()
                page.locator("nav a[aria-current]").filter(has_text="Full trace").wait_for()
                assert json.loads(page.locator("article pre").nth(2).text_content()) == trace
            print(width, len(paths), count)
            page.close()
            browser.close()


if __name__ == "__main__":
    main(Path.cwd())
