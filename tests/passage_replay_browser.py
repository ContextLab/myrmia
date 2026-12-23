"""Check historical sends, the offline comparison, and next-step navigation."""

import json
from contextlib import closing

from playwright.sync_api import sync_playwright

from benchmarks.field_return import report
from benchmarks.long_papers import format_reader, passage_replay
from tests.browser_runtime import chromium
from tests.paper_followup_browser import check


def compare(browser, width, albums):
    with closing(browser.new_page(offline=True, viewport={"width": width, "height": 820})) as page:
        page.set_default_timeout(4000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        for key, calls in albums.items():
            for number, row in calls.items():
                page.goto(passage_replay.PAGE.as_uri() + f"#{key}/{number}")
                section = page.locator(f'article[data-position="{key}/{number}"] .replay')
                section.locator("summary").first.click()
                assert section.locator(".added-labels").text_content() == row["text"]
                assert "simulated service returned the saved reply" in section.inner_text()
                section.locator("summary").last.click()
                assert json.loads(section.locator("pre").last.text_content()) == row["request"]
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
        page.goto(passage_replay.PAGE.as_uri() + "#5-A/12")
        page.locator('article[data-position="5-A/12"]').wait_for()
        assert not page.locator(".replay").count()
        assert not errors, errors


if __name__ == "__main__":
    records = format_reader.records()
    html = passage_replay.PAGE.read_text()
    assert report.record(html) == records
    panels = json.loads(html.rsplit("const comparisons = ", 1)[1].split(";\n", 1)[0])
    assert passage_replay.render(records, panels) == html
    with sync_playwright() as engine, closing(chromium(engine)) as browser:
        for width in (390, 1280):
            compare(browser, width, panels)
            check(browser, width, records, live=True, trial_page=passage_replay.PAGE)
