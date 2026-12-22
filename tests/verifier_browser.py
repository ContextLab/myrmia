from contextlib import closing
import json
from playwright.sync_api import sync_playwright
from tests.browser_runtime import chromium
from benchmarks.verifier_report import ROOT, record, verify


def check(browser, width):
    data = record()
    verify(data)
    page = browser.new_page(viewport=dict(width=width, height=890), offline=True)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(5000)
    url = (ROOT / "walkthrough.html").as_uri()
    page.goto(url)
    page.locator("#steps a").nth(1).press("Enter")
    page.wait_for_url("**#01-correct/1")
    page.locator("#notes").press("Space")
    seen = 0
    for key, t in data["freeze"]["fixtures"].items():
        case = data["freeze"]["cases"][int(key[:2]) - 1]
        for i in range(8):
            target = f"#{key}/{i}"
            page.goto(url + target)
            page.wait_for_function(
                "h=>document.querySelector('#steps [aria-current]')?.hash===h", arg=target
            )
            assert page.evaluate("document.documentElement.scrollWidth") <= width, (width, key, i)
            assert not errors, errors
            lines = page.locator("article pre").all_text_contents()
            if i == 0:
                assert lines[: 1 + len(case["files"])] == [case["prompt"], *case["files"].values()]
            elif i == 1:
                assert lines == [t["question"], json.dumps(t["selection"])]
            elif i < 4:
                step = t["steps"][i - 2]
                assert lines[:-3] == [m["content"] for m in step["payload"]["messages"]]
                assert json.loads(lines[-3]) == step["payload"]
                assert lines[-2] == step["receipt"]["choices"][0]["message"]["content"]
                assert json.loads(lines[-1]) == step["receipt"]
            elif i < 7:
                name = key + "-" + "ABC"[i - 4]
                obs = data["records"][name]
                assert lines[0] == json.loads(obs["raw"])["choices"][0]["message"]["content"]
                assert lines[1] == json.loads(obs["request"])["messages"][0]["content"]
                assert json.loads(lines[2]) == json.loads(obs["request"])
                assert lines[3:5] == [obs["request"], obs["raw"]]
                assert page.locator("article aside").text_content() == data["notes"][name]
                seen += 1
            else:
                assert lines[:2] == [case[key[3:]], case["correct"]]
    assert seen == 84
    page.locator("#notes").press("Space")
    page.locator("#version").select_option("correct")
    page.wait_for_url("**#14-correct/0")
    assert page.locator("article aside").count() == 0 and not errors
    print(width, 224, "steps", seen, "real replies", flush=True)
    page.close()


if __name__ == "__main__":
    with sync_playwright() as engine, closing(chromium(engine)) as browser:
        for width in (390, 1280):
            check(browser, width)
