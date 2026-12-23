"""Compare the offline planner-action UI with every recorded exchange and download."""

from contextlib import closing
from pathlib import Path
from playwright.sync_api import sync_playwright
from tests.browser_runtime import chromium
from benchmarks.planner_action import report


def check(browser, width):
    data = report.record()
    page = browser.new_page(viewport=dict(width=width, height=860), accept_downloads=True)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on(
        "request",
        lambda r: errors.append(r.url) if not r.url.startswith(("file:", "blob:")) else None,
    )
    page.context.set_offline(True)
    page.goto(report.PAGE.resolve().as_uri())
    f = data["record"]["freeze"]
    count = 0
    for i in range(0, len(f["order"]), 2):
        names = f["order"][i : i + 2]
        key = names[0][:-1]
        page.locator("#cases").select_option(key)
        for j in range(4):
            page.wait_for_function(
                "s=>document.querySelector('article .cap').textContent===s",
                arg=f"{key} / Step {j + 1} of 4",
                timeout=5000,
            )
            assert not errors, errors
            count += 1
            if j == 0:
                task = next((q for q in data["tasks"] if q["id"] == key), None)
                goal = task["goal"] if task else f["calls"][names[0]]["messages"][-1]["content"]
                assert page.locator("pre.original").text_content() == goal
            elif j in (1, 2):
                name = names[j - 1]
                req = f["calls"][name]
                facts = dict(
                    zip(
                        page.locator("dt").all_text_contents(),
                        page.locator("dd").all_text_contents(),
                        strict=True,
                    )
                )
                assert facts["Model"] == req["model"]
                assert "No note" in facts["Shared storage"] and "No worker" in facts["Other nodes"]
                assert "no files" in facts["Artifacts and records"]
                assert page.locator(".source").all_text_contents() == (
                    list(task["files"].values()) if task else []
                )
                page.get_by_role("button", name="Exact prompt").click()
                assert page.locator("details.prompt[open] pre").all_text_contents() == [
                    m["content"] for m in req["messages"]
                ]
                assert page.get_by_text("Requested API schema", exact=True).count() == int(
                    name.endswith("S")
                )
                page.get_by_role("button", name="Model response").click()
                assert (
                    page.locator("pre.reply").text_content()
                    == data["record"]["replies"][name]["reply"]
                )
                page.get_by_role("button", name="What changed").click()
                assert page.evaluate("document.activeElement.textContent") == "What changed?"
            else:
                assert page.locator("h1").text_content() == "What matched the request?"
                if task:
                    assert page.get_by_text("Plan review", exact=True).count() == 2
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            if j < 3:
                page.locator("nav").last.locator("button").last.press("Enter")
        page.locator("nav").first.locator("button").first.click()
        page.wait_for_function(
            "()=>document.querySelector('#steps').selectedIndex===2", timeout=5000
        )
    with page.expect_download() as result:
        page.locator("#save").click()
    assert report.codec.protocol.decode(Path(result.value.path()).read_bytes()) == data
    assert not errors, errors
    page.close()
    print(width, count, "steps and download verified")


if __name__ == "__main__":
    with sync_playwright() as pw, closing(chromium(pw)) as browser:
        for width in (390, 1280):
            check(browser, width)
