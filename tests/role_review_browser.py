"""Verify diagnostic requests, responses, effects and the excluded final receipt."""

import json
from contextlib import closing

from playwright.sync_api import sync_playwright

from benchmarks.long_papers import role_reader as reader
from tests.browser_runtime import chromium


def check(browser, width, records):
    page = browser.new_page(viewport={"width": width, "height": 820}, offline=True)
    page.set_default_timeout(3500)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("request", lambda r: None if r.url.startswith("file:") else errors.append(r.url))
    page.goto(reader.PAGE.as_uri())
    loc = page.locator

    def at(i):
        loc(f'article[data-position="trial/{i}"]').wait_for()
        assert not errors, errors
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")

    at(0)
    assert loc(".goal").text_content() == records["calls"][0]["question"]
    for n, row in enumerate(records["calls"], 1):
        loc("nav .primary").press("Enter")
        at(n)
        record = row["record"]
        assert loc(".goal").text_content() == row["question"]
        assert loc(".draft").text_content() == row["candidate"]
        assert loc(".message").all_text_contents() == [
            m["content"] for m in record["payload"]["messages"]
        ]
        assert row["model"] in loc(".identity").inner_text()
        assert json.loads(loc(".trace pre").first.text_content()) == record["payload"]
        reply = dict(record, model=row["model"])
        del reply["payload"]
        assert json.loads(loc(".reply details pre").text_content()) == reply
        assert loc(".answer").text_content() == record["content"]
        effects = loc(".flow section").last.inner_text()
        assert all(
            label in effects for label in ("Shared storage", "Other nodes", "Artifacts", "Records")
        )
        assert row["stats"]["verdict"] in effects or row["stats"]["tool"] or row["stats"]["flags"]
        if n == 1:
            loc(".choices button").first.click()
            at(2)
            page.go_back()
            at(1)
        assert loc(".rail [aria-current] span").text_content() == str(n)
        assert loc(".snippet").text_content() == row["question"].splitlines()[0]
        if n <= 3:
            loc(".preview-link").click()
            assert (
                page.evaluate("window.getSelection().toString()") == loc(".snippet").text_content()
            )
    loc("nav .primary").press("Enter")
    at(len(records["calls"]) + 1)
    if records["stop"]:
        fault = records["stop"]
        assert fault["case"] in loc("article").inner_text()
        assert "excluded from scoring" in loc("article").inner_text()
        assert json.loads(loc("article details pre").last.text_content()) == fault
    page.close()
    print(width, len(records["calls"]), "verified calls")


if __name__ == "__main__":
    records = reader.data()
    assert reader.PAGE.read_text() == reader.render(records)
    with sync_playwright() as engine, closing(chromium(engine)) as browser:
        for width in (390, 1280):
            check(browser, width, records)
