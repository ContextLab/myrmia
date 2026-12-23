"""Check historical sends, the offline comparison, and next-step navigation."""

import json
from contextlib import closing

from playwright.sync_api import sync_playwright

from benchmarks.field_return import report
from benchmarks.long_papers import format_reader, passage_replay
from tests.browser_runtime import chromium
from tests.focus_browser import advance, section
from tests.paper_followup_browser import check


def compare(browser, width, albums):
    with closing(browser.new_page(offline=True, viewport={"width": width, "height": 820})) as page:
        page.set_default_timeout(4000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        for key, calls in albums.items():
            for number, row in calls.items():
                page.goto(passage_replay.PAGE.as_uri() + f"#{key}/{number}")
                comparison = page.locator(f'article[data-position="{key}/{number}"] .replay')
                comparison.locator("summary").first.click()
                assert comparison.locator(".added-labels").text_content() == row["text"]
                assert "simulated service returned the saved reply" in comparison.inner_text()
                comparison.locator("summary").last.click()
                assert json.loads(comparison.locator("pre").last.text_content()) == row["request"]
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
        page.goto(passage_replay.PAGE.as_uri() + "#5-A/12")
        page.locator('article[data-position="5-A/12"]').wait_for()
        assert not page.locator(".replay").count()
        page.goto(passage_replay.PAGE.as_uri() + "#5-A/13/inputs")
        section(page, "5-A", 13, "inputs")
        assert "paper.txt" in page.locator(".access").inner_text()
        assert "Source excerpts · 18" in page.locator(".access").inner_text()
        advance(page)
        section(page, "5-A", 13, "response")
        assert page.locator(".answer:visible").text_content().startswith("```json")
        advance(page)
        section(page, "5-A", 13, "changes")
        assert "rejected this draft" in page.locator(".result-line").inner_text()
        advance(page)
        section(page, "5-A", 14, "inputs")
        assert "Local format feedback" in page.locator(".transcript").inner_text()
        page.locator(".reading-mode").click()
        page.locator(".replay").wait_for()
        page.goto(passage_replay.PAGE.as_uri() + "#5-A/15/inputs")
        page.get_by_role("button", name="Go to writer · call 14").click()
        section(page, "5-A", 14, "inputs")
        page.goto(passage_replay.PAGE.as_uri() + "#5-D/0/start")
        for part in ("inputs", "response", "changes"):
            advance(page)
            section(page, "5-D", 1, part)
            assert "no Myrmia node" in page.locator(".identity").inner_text()
        advance(page)
        section(page, "5-D", 2, "outcome")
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
