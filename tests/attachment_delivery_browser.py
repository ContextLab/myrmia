"""Offline keyboard navigation and byte checks for the second operator cohort."""

from contextlib import closing

from playwright.sync_api import sync_playwright

from benchmarks.field_return.delivery import PAGE, replay
from tests.browser_runtime import chromium
from tests.field_return_browser import check

if __name__ == "__main__":
    data = replay()
    with sync_playwright() as api, closing(chromium(api)) as browser:
        for width in (390, 1280):
            check(browser, width, data, PAGE)
