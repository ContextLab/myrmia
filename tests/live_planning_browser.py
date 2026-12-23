"""Verify all closed calls and status-only assignments in the private study."""

from contextlib import closing

from playwright.sync_api import sync_playwright

from benchmarks.long_papers.live_reader import PAGE, observations, render
from tests.browser_runtime import chromium
from tests.paper_followup_browser import check

if __name__ == "__main__":
    records = observations()
    assert PAGE.read_bytes() == render(records).encode()
    with sync_playwright() as engine, closing(chromium(engine)) as browser:
        for width in (390, 1280):
            check(browser, width, records, live=True)
