"""Exercise the real offline report on narrow and wide screens."""

from contextlib import closing
from pathlib import Path
from playwright.sync_api import sync_playwright
from benchmarks.work_order import report
from tests.browser_runtime import chromium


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
    page.goto((report.ROOT / "walkthrough.html").resolve().as_uri())
    f = data["record"]["freeze"]
    index = 0
    for row in f["rows"]:
        name = row["case"]["id"]
        page.locator("#cases").select_option(name)
        names = [n for n in f["order"] if n[:-1] == name]
        for j in range(len(names) + 2):
            page.wait_for_function(
                "s=>document.querySelector('article .cap').textContent.toLowerCase().startsWith(s)",
                arg=f"{name}   /   step {j + 1} ",
                timeout=5000,
            )
            assert not errors, errors
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            index += 1
            if j == 0:
                assert page.locator("pre.original").text_content() == row["case"]["goal"]
                assert page.locator("pre.source").all_text_contents() == list(
                    row["case"]["files"].values()
                )
            elif j <= len(names):
                uid = names[j - 1]
                request = f["calls"][uid]
                facts = dict(
                    zip(
                        page.locator("dt").all_text_contents(),
                        page.locator("dd").all_text_contents(),
                        strict=True,
                    )
                )
                assert facts["Model"] == request["model"]
                assert "No scratchpad write" in facts["Shared storage"]
                assert "None spawned" in facts["Other nodes"]
                assert "No delivery" in facts["Artifacts and records"]
                assert page.locator("pre.source").all_text_contents() == list(
                    row["case"]["files"].values()
                )
                cmds = ["note", "notes"]
                if row["case"]["files"]:
                    cmds = ["list", "read", "outline", *cmds]
                assert ", ".join(cmds) in facts["Tools"]
                assert "None executed" in facts["Tools"]
                for cmd in cmds:
                    assert any(
                        'MYRMIA {"' + cmd + '":' in m["content"] for m in request["messages"]
                    )
                if uid.endswith("A"):
                    assert "Paths extracted from prose" in facts
                    if uid == "a03A":
                        assert "Parser found no names" in facts["Paths extracted from prose"]
                elif uid in ("a08B", "b04B", "b07B"):
                    assert "stopped parsing" in facts["File decision"]
                    assert "How extracted" not in facts
                else:
                    assert "Proposed paths" in facts
                page.get_by_role("button", name="Exact prompt").click()
                assert page.locator("details.prompt[open] pre").all_text_contents() == [
                    m["content"] for m in f["calls"][uid]["messages"]
                ]
                page.get_by_role("button", name="Model response").click()
                assert (
                    page.locator("pre.reply").text_content()
                    == data["record"]["replies"][uid]["reply"]
                )
                page.get_by_role("button", name="What changed").click()
                assert page.evaluate("document.activeElement.textContent") == "What changed?"
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            else:
                assert page.locator("h1").text_content() == "What matched the request?"
                if name == "a03":
                    assert "The parser missed" in page.locator("article").inner_text()
                continue
            page.locator("nav").last.locator("button").last.press("Enter")
        page.locator("nav").first.locator("button").first.click()
        page.wait_for_function(
            "k=>document.querySelector('#steps').selectedIndex===k", arg=len(names), timeout=5000
        )
    with page.expect_download() as got:
        page.locator("#save").click()
    assert report.protocol.decode(Path(got.value.path()).read_bytes()) == data
    assert not errors, errors
    page.close()
    print(width, index, "steps and download verified")


if __name__ == "__main__":
    with sync_playwright() as pw, closing(chromium(pw)) as browser:
        for width in (390, 1280):
            check(browser, width)
