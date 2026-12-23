"""Drive every recorded reading with network access disabled."""

import json
from contextlib import closing

from playwright.sync_api import sync_playwright

from benchmarks.interpretation.report import PAGE, render, study
from tests.browser_runtime import chromium


def check(browser, width, data):
    page = browser.new_page(offline=True, viewport={"width": width, "height": 810})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda req: None if req.url.startswith("file:") else errors.append(req.url))
    page.set_default_timeout(4000)
    page.goto(PAGE.resolve().as_uri())
    loc = page.locator
    record = data["record"]
    order = list(record["replies"])

    def arrive(id, pos):
        loc(f'article[data-position="{id}/{pos}"]').wait_for()
        assert not errors, errors
        assert loc("#step").input_value() == str(pos)
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), (width, id, pos)

    for i, case in enumerate(data["cases"]["requests"]):
        id = f"{i + 1:02}"
        if i:
            loc("#example").select_option(id)
        arrive(id, 0)
        assert loc(".goal").text_content() == case["goal"]
        assert loc(".file").all_text_contents() == list(data["cases"]["files"].values())
        assert not loc(".reply").count()
        for j, call in enumerate(order[2 * i : 2 * i + 2], 1):
            target = call + (" · Prose reading" if call.endswith("A") else " · Structured reading")
            next_button = loc("nav .primary")
            assert target in next_button.text_content()
            next_button.press("Enter")
            arrive(id, j)
            assert loc("h1").text_content() == target
            body = record["freeze"]["calls"][call]
            result = record["replies"][call]
            if i == 0 and j == 1:
                loc(".transcript summary").press("Space")
                loc(".jump button").nth(2).click()
                assert loc("h2:focus").inner_text() == "What changed"
            assert loc(".transcript").evaluate("d=>d.open")
            assert loc(".message").all_text_contents() == [m["content"] for m in body["messages"]]
            assert json.loads(loc(".trace pre").first.text_content()) == body
            assert json.loads(loc(".reply pre.prompt").text_content()) == result
            assert loc(".transcript .source").all_text_contents() == [
                "Study instructions",
                "Original request with input inventory",
            ]
            if "withheld" in result:
                assert not loc(".answer").count()
                assert "Reply withheld in full" in loc(".reply").inner_text()
                for label in (
                    "HTTP 200",
                    "Service finish",
                    "original response digest",
                    "postflight check or completion seal",
                ):
                    assert label in loc(".reply").inner_text(), label
                assert "full reading time unavailable" in loc("article").inner_text()
            else:
                assert loc(".answer").text_content() == result["reply"]
            assert result["model"] in loc(".identity").inner_text()
            assert "No node" in loc(".identity").inner_text()
            assert all(
                k in loc("article").inner_text()
                for k in (
                    "Shared storage",
                    "Other nodes",
                    "Records",
                    "Artifacts",
                    "Workspace",
                    "Names and sizes only",
                )
            )
            assert "Reviewer 1" not in loc("article").text_content()
            assert not loc("a[download]").count()
        if i >= 16:
            assert "No send recorded" in loc("article").inner_text()
            assert "Not attempted" in loc("nav .primary").text_content()
            loc("nav .primary").click()
            arrive(id, 1)
            assert "It recorded no call or reply" in loc("article").inner_text()
        else:
            assert "Recorded outcome" in loc("nav .primary").text_content()
            loc("nav .primary").click()
            arrive(id, 3)
            assert "No comparison score" in loc("article").inner_text()
        assert "20 with no recorded send" in loc("article").inner_text()
        if i == 0:
            page.go_back()
            arrive(id, 2)
            page.go_forward()
            arrive(id, 3)
    assert not errors, errors
    print(width, len(order), "calls, including one withheld reply")
    page.close()


if __name__ == "__main__":
    data = study()
    assert PAGE.read_text() == render(data)
    with sync_playwright() as api, closing(chromium(api)) as browser:
        for width in (390, 1280):
            check(browser, width, data)
