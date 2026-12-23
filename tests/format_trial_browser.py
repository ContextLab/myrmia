"""Compare every new paper step with the sealed captures offline."""

from contextlib import closing

from playwright.sync_api import sync_playwright

from benchmarks.long_papers import format_reader
from tests.browser_runtime import chromium
from tests.paper_followup_browser import check

if __name__ == "__main__":
    records = format_reader.records()
    assert format_reader.PAGE.read_bytes() == format_reader.render(records).encode()
    with sync_playwright() as engine, closing(chromium(engine)) as browser:
        for width in (390, 1280):
            check(browser, width, records, live=True, trial_page=format_reader.PAGE)
