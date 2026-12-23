"""Every unclosed assignment has status only and no inferred model result."""

import json
from contextlib import closing
from playwright.sync_api import sync_playwright

from benchmarks.long_papers import passage_stop as study
from tests.browser_runtime import chromium


def check(browser, cases, width):
    with closing(browser.new_page(offline=True, viewport={"width": width, "height": 820})) as page:
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.set_default_timeout(3000)
        page.goto(study.PAGE.as_uri() + "#0-D/0")
        for key, row in cases.items():
            page.locator("#example").select_option(key)
            article = page.locator(f'article[data-position="{key}/0"]')
            text = article.inner_text()
            assert row["status"] in text
            assert not page.locator(".goal, .primary, .answer, .snippet").count()
            if key == "0-D":
                assert "1 call started" in text and "second model" in text
            else:
                assert "No model call was made" in text
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
        assert not errors, errors
        print(width, len(cases), "status records")


if __name__ == "__main__":
    cases, summary = study.audit()
    assert json.loads((study.PUBLIC / "stop.json").read_bytes()) == summary
    assert study.PAGE.read_text() == study.render(cases)
    with sync_playwright() as engine, closing(chromium(engine)) as browser:
        for width in (390, 1280):
            check(browser, cases, width)
