"""Compare each focused screen with the private recording at phone and desktop widths."""

from contextlib import closing
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

from benchmarks.field_return.report import record
from benchmarks.long_papers import isolated_trial as smoke
from tests.browser_runtime import chromium
from tests.focus_browser import advance, section


def inspect(browser, width, path):
    row = record(path.read_text())["0-A"]
    data = row["data"]
    source = smoke.packet()
    errors = []
    with closing(browser.new_page(offline=True, viewport={"width": width, "height": 810})) as page:
        page.set_default_timeout(4000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on(
            "request",
            lambda r: None if r.url.startswith(("file:", "blob:")) else errors.append(r.url),
        )
        loc = page.locator
        page.goto(path.as_uri())
        section(page, "0-A", 0, "start")
        advance(page)
        section(page, "0-A", 1, "inputs")
        page.go_back()
        section(page, "0-A", 0, "start")
        assert page.url == path.as_uri()
        page.goto(path.as_uri() + "#0-A/0")
        loc('article[data-position="0-A/0"]:not([data-part])').wait_for()
        loc(".reading-mode").click()
        section(page, "0-A", 0, "start")
        assert loc(".goal:visible").text_content() == source.prompt
        assert loc(".file").text_content() == source.text
        assert "Synthetic document request" in loc("article").inner_text()
        assert "QASPER" not in loc("body").inner_text()
        for i, step in enumerate(data["steps"], 1):
            block = data["trace"]["events"][slice(*step["span"])]
            [send] = smoke.report.rows(block, "send")
            [reply] = smoke.report.rows(block, "receive")
            advance(page)
            section(page, "0-A", i, "inputs")
            assert reply["model"] in loc(".identity").inner_text()
            assert loc(".message:visible").all_text_contents() == [
                m["content"] or "" for m in send["payload"]["messages"]
            ]
            assert "paper.txt" in loc(".access").inner_text()
            advance(page)
            section(page, "0-A", i, "response")
            assert loc(".answer:visible").all_text_contents() == (
                [reply["content"]] if reply["content"] else []
            )
            advance(page)
            section(page, "0-A", i, "changes")
            body = loc(".flow").inner_text()
            for title in ("Shared storage", "Node changes", "Artifacts", "Records", "Service"):
                assert title in body
        advance(page)
        section(page, "0-A", data["calls"] + 1, "outcome")
        if data["returned"] is not None:
            with page.expect_download() as saved:
                loc("a[download]").click()
            assert saved.value.path().read_bytes() == data["returned"].encode()
        else:
            assert not loc("a[download]").count() and data["error"] in loc("article").inner_text()
        assert not errors, errors
        print(width, data["calls"], "calls", len(data["delivered"]), "deliveries")


def run(path):
    with sync_playwright() as api, closing(chromium(api)) as browser:
        for width in (390, 1280):
            inspect(browser, width, path)


if __name__ == "__main__":
    if sys.argv[1:] == ["scripted"]:
        from tests.test_isolated_trial import simulated

        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "scripted.html"
            data, wire = simulated(Path(tmp))
            path.write_text(smoke.render(data, smoke.packet()))
            run(path)
    elif not sys.argv[1:]:
        smoke.replay()
        run(smoke.ATTEMPT / "walkthrough.html")
    else:
        raise SystemExit("Choose scripted or omit the argument for the private recording")
