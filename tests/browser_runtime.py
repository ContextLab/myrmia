"""Optional single-process Chromium for these offline fixtures only."""

import os
from contextlib import contextmanager
from unittest.mock import patch


def single_process():
    return os.getenv("MYRMIA_TEST_SINGLE_PROCESS") == "1"


@contextmanager
def fixture_browser_args(*, isolate_helpers=False):
    """Also cover the board's internal validator when exercising local test HTML."""
    if not single_process():
        yield
        return
    from playwright.sync_api import BrowserType

    launch = BrowserType.launch

    def fixture_launch(self, **options):
        options["args"] = [*options.get("args", []), "--single-process"]
        browser = launch(self, **options)
        if isolate_helpers:
            # Closing a second context in single-process Chromium can kill
            # the original page. Give the plot decoder its own browser.
            def helper_page(**kwargs):
                helper = launch(self, **options)
                try:
                    page = helper.new_page(**kwargs)
                except Exception:
                    helper.close()
                    raise
                page.close = helper.close
                return page

            browser.new_page = helper_page
        return browser

    with patch.object(BrowserType, "launch", fixture_launch):
        yield


class IsolatedPages:
    """Single-process Chromium needs a fresh instance after closing a context."""

    def __init__(self, playwright, **launch):
        self.playwright = playwright
        self.launch = launch
        self.browser = None

    def fresh(self):
        self.close()
        self.browser = self.playwright.chromium.launch(
            executable_path=os.getenv("CHROMIUM"), args=["--single-process"], **self.launch
        )
        return self.browser

    def new_page(self, **options):
        return self.fresh().new_page(**options)

    def new_context(self, **options):
        return self.fresh().new_context(**options)

    def close(self):
        if self.browser is not None:
            self.browser.close()


def chromium(playwright):
    if single_process():
        return IsolatedPages(playwright)
    return playwright.chromium.launch(executable_path=os.getenv("CHROMIUM"))
