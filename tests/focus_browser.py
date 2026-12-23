"""Follow recorded inputs, responses and effects in offline Chromium."""

from contextlib import closing

from playwright.sync_api import sync_playwright

from benchmarks.guided import PAGE, build
from tests.browser_runtime import chromium


def section(page, case, n, part):
    loc = page.locator
    loc(f'article[data-position="{case}/{n}"][data-part="{part}"]').wait_for()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    assert loc("nav .primary").is_visible()
    if part in ("start", "outcome"):
        return
    card = loc(".flow > section")
    assert card.count() == 1 and card.is_visible()
    assert card.bounding_box()["width"] >= loc(".flow").bounding_box()["width"] - 1
    assert loc(".jump [aria-current]").inner_text().lower().endswith(part)
    assert not loc(".replay").count()
    assert loc(".identity").is_visible()
    assert (
        loc(".flow h2").inner_text()
        == {
            "inputs": "Prompt, files and tools",
            "response": "Model response",
            "changes": "What changed",
        }[part]
    )


def advance(page):
    page.locator("nav .primary").press("Enter")


def check(browser, width):
    page = browser.new_page(offline=True, viewport={"width": width, "height": 810})
    page.set_default_timeout(4000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "request", lambda r: None if r.url.startswith(("file:", "blob:")) else errors.append(r.url)
    )
    url = PAGE.as_uri()
    loc = page.locator
    page.goto(url)
    section(page, "r2A", 0, "start")
    advance(page)
    section(page, "r2A", 1, "inputs")
    page.go_back()
    section(page, "r2A", 0, "start")
    assert page.url == url
    page.goto(url + "#theater/0")
    loc('article[data-position="theater/0"]:not([data-part])').wait_for()
    loc(".reading-mode").click()
    section(page, "theater", 0, "start")
    advance(page)
    section(page, "theater", 1, "inputs")
    if width < 861:
        loc("#step").select_option("2")
    else:
        loc(".rail button").nth(2).click()
    section(page, "theater", 2, "inputs")
    page.get_by_role("button", name="Go to exact prompt").click()
    assert loc(".transcript summary:focus").is_visible()
    assert loc(".transcript").bounding_box()["y"] >= loc(".jump").bounding_box()["height"]
    loc(".jump button").last.click()
    section(page, "theater", 2, "changes")
    page.reload()
    section(page, "theater", 2, "changes")
    loc("nav button").first.click()
    section(page, "theater", 2, "response")
    page.go_back()
    section(page, "theater", 2, "changes")
    page.go_forward()
    section(page, "theater", 2, "response")
    loc(".reading-mode").click()
    loc(".transcript:not([open])").wait_for()
    loc(".transcript summary").click()
    loc(".reading-mode").click()
    section(page, "theater", 2, "inputs")
    loc(".transcript summary").click()
    loc(".reading-mode").click()
    loc(".transcript[open]").wait_for()
    if width < 861:
        loc("#step").select_option("3")
        loc('article[data-position="theater/3"]:not([data-part])').wait_for()
    loc(".reading-mode").click()
    section(page, "theater", 3 if width < 861 else 2, "inputs")
    loc("#example").select_option("e3A")
    section(page, "e3A", 0, "start")
    advance(page)
    section(page, "e3A", 1, "inputs")

    calls = downloads = 0
    for key, row in build().items():
        page.goto(url + f"#{key}/0/start")
        section(page, key, 0, "start")
        assert loc(".goal:visible").text_content() == row["prompt"]
        for n, record in enumerate(row["steps"], 1):
            calls += 1
            payload, reply = record["send"]["payload"], record["reply"]
            advance(page)
            section(page, key, n, "inputs")
            assert reply["model"] in loc(".identity").inner_text()
            assert loc(".message:visible").all_text_contents() == [
                m["content"] or "" for m in payload["messages"]
            ]
            assert loc(".access[open]").bounding_box()["y"] < loc(".transcript").bounding_box()["y"]
            access = loc(".access").inner_text()
            for tool in payload.get("tools", []):
                assert tool["function"]["name"] in access
            assert "Text commands" in access and "Files in prompt" in access
            title = loc("h1").inner_text()
            assert title.endswith(f" · Call {n}")
            assert loc("#meter").inner_text().lower() == f"call {n} of {len(row['steps'])}"
            assert loc("#step option:checked").text_content() == title
            assert loc(".rail [aria-current]").get_attribute("aria-label") == title
            assert loc(".rail [aria-current] span").text_content() == str(n)
            assert loc(".jump button").all_text_contents() == ["Inputs", "Response", "Changes"]
            assert not loc(".handoff").count()
            advance(page)
            section(page, key, n, "response")
            assert loc("h1").inner_text() == title and not loc(".handoff").count()
            assert loc(".answer:visible").all_text_contents() == (
                [reply["content"]] if reply["content"] else []
            )
            assert loc(".arguments:visible").all_text_contents() == [
                tool["function"]["arguments"] for tool in reply["tools"] or []
            ]
            assert loc(".reply-body").evaluate("e => e.scrollHeight <= e.clientHeight + 1")
            advance(page)
            section(page, key, n, "changes")
            assert loc("h1").inner_text() == title
            link = loc(".handoff")
            if n < len(row["steps"]):
                following = row["steps"][n]
                messages = following["send"]["payload"]["messages"]
                tools = sum(m["role"] == "tool" for m in messages)
                text = link.inner_text()
                assert f"Call {n + 1}" in text and following["reply"]["model"] in text
                assert f"{len(messages)} input message" in text
                if tools:
                    assert f"{tools} tool-role message" in text
                else:
                    assert "tool-role" not in text
                if key == "e3A" and n == 3:
                    assert "Guests" in title and "Writer · Staff · Call 4" in text
            else:
                assert "What the user received" in link.inner_text()
            if width == 390:
                link.click()
            else:
                link.press("Enter")
            section(page, key, n + 1, "inputs" if n < len(row["steps"]) else "outcome")
            page.go_back()
            section(page, key, n, "changes")
            effects = loc(".effect:visible").all_inner_texts()
            assert len(effects) >= 5
            page.goto(url + f"#{key}/{n}")
            loc("article:not([data-part]) .reply").wait_for()
            assert loc(".effect:visible").all_inner_texts() == effects
            page.go_back()
            section(page, key, n, "changes")
        advance(page)
        section(page, key, len(row["steps"]) + 1, "outcome")
        assert loc("a[download]").count() == len(row["files"])
        for name, content in row["files"].items():
            with page.expect_download() as download:
                loc(f'a[download="{name}"]').click()
            assert download.value.path().read_bytes() == content.encode()
            downloads += 1
    assert not errors, errors
    print(width, calls, "calls", downloads, "downloads")
    page.close()


if __name__ == "__main__":
    with sync_playwright() as engine, closing(chromium(engine)) as browser:
        for width in (390, 1280):
            check(browser, width)
