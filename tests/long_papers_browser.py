"""Check the private replay against a hash-verified copy of the closed observations."""

import json
from contextlib import closing

from playwright.sync_api import sync_playwright

from benchmarks.field_return.report import rows
from benchmarks.long_papers.reader import PAGE, observations, render
from tests.browser_runtime import chromium


def check(browser, width, data):
    page = browser.new_page(viewport={"width": width, "height": 820}, offline=True)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "request", lambda r: None if r.url.startswith(("file:", "blob:")) else errors.append(r.url)
    )
    page.set_default_timeout(3000)
    page.goto(PAGE.as_uri())
    loc = page.locator
    row = data["row"]
    trace = row["trace"]
    assert loc(".goal").text_content() == trace["request"]["goal"]
    assert loc(".file").text_content() == data["source"]["inputs"]["paper.txt"]
    for i, step in enumerate(row["steps"], 1):
        group = trace["events"][slice(*step["span"])]
        [send] = rows(group, "send")
        [reply] = rows(group, "receive")
        nav = loc("nav .primary")
        assert f"Call {i} " in nav.inner_text()
        title = nav.inner_text().split(" · Call ")[0].removeprefix("Next · ")
        expected = [
            "Planner",
            *(["Section reader"] * 5),
            "Section repair",
            "Summary merge",
            "Integrator",
            "Reviewer",
        ][i - 1]
        assert title.startswith(expected)
        nav.press("Enter")
        loc(f'article[data-position="0-A/{i}"]').wait_for()
        assert loc("h1").text_content().startswith(title)
        if i == 10:
            assert loc(".draft").text_content() == rows(trace["events"], "receive")[8]["content"]
            assert "Back to writer · Call 9" in loc(".draft").locator("..").text_content()
        else:
            assert not loc(".draft").count()
        if i == 6:
            assert "Local check failed" in loc("h1").inner_text()
        if i == 7:
            assert "local check" in loc(".source").first.text_content()
        if i in (9, 10):
            commands = (
                loc(".input")
                .filter(has=page.get_by_text("Text commands", exact=True))
                .text_content()
            )
            assert "# MYRMIA" not in commands
            for action in [
                "request permission",
                "request a revised brief",
                "LOOKUP {",
                "ask the user",
            ]:
                assert (action in commands) == (i == 9)
        assert loc(".rail [aria-current] span").text_content() == str(i)
        assert loc("#step option:checked").text_content().startswith(f"Call {i} · ")
        assert loc(".model").first.inner_text().endswith(reply["model"])
        assert str(row["windows"][i - 1]) in loc(".identity").inner_text()
        assert loc(".message").all_text_contents() == [
            m["content"] for m in send["payload"]["messages"]
        ]
        assert loc(".reply .answer").text_content() == reply["content"]
        assert json.loads(loc(".reply details pre").text_content()) == reply
        assert f"{send['timeout_s']:.3f} seconds at send" in loc(".flow").inner_text()
        assert "read notes" in loc(".flow").inner_text().lower()
        assert "Operations executed" in loc(".flow").inner_text()
        assert loc("a[download]").count() == 0
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert not errors, errors
        info = row["flow"][i - 1]
        if s := info["passage"]:
            assert (
                loc(".passage").text_content()
                == data["source"]["inputs"][s["file"]].encode()[s["start"] : s["end"]].decode()
            )
        assert loc(".linked-summary").all_text_contents() == [
            row["drafts"][child["path"]] for child in info["children"] if child["message"]
        ]
        assert loc(".ranked").all_text_contents() == [part["text"] for part in info["ranked"]]
        for label, lines in step["changes"].items():
            for line in lines:
                assert line.split(" · bytes ")[0] in loc(".flow").text_content(), (i, label)
        assert json.loads(loc(".flow section").last.locator("details pre").last.text_content()) == [
            e for e in trace["run_events"] if e["id"] in step["controller"]
        ]
    assert "Caller outcome" in loc("nav .primary").inner_text()
    loc("nav .primary").press("Enter")
    loc('article[data-position="0-A/11"]').wait_for()
    assert trace["run"]["error"] in loc("article").text_content()
    assert "PromptError" in loc("article").text_content()
    assert not loc("a[download]").count()
    assert loc("article").text_content().count("Never started") == 16
    page.goto(PAGE.as_uri() + "#0-A/9")
    loc('article[data-position="0-A/9"]').wait_for()
    loc(".linked-summary").first.locator("..").locator("summary").click()
    page.get_by_role("button", name="Back to call 8").click()
    loc('article[data-position="0-A/8"]').wait_for()
    assert not errors, errors
    page.close()
    print(width, "10 calls and caller error verified")


if __name__ == "__main__":
    data = observations()
    assert PAGE.read_text() == render(data)
    with sync_playwright() as api, closing(chromium(api)) as browser:
        for width in (390, 1280):
            check(browser, width, data)
