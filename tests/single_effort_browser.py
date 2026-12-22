"""Compare every offline screen to the recorded messages and outcomes."""

from contextlib import closing
import json
from playwright.sync_api import sync_playwright, expect

from benchmarks.single_effort_report import ROOT, guide
from tests.browser_runtime import chromium


def inspect(page, cases):
    page.goto((ROOT / "walkthrough.html").as_uri())
    assert page.locator("#example option").count() == len(cases) == 96
    for key, case in cases.items():
        page.select_option("#example", key)
        for n in range(7):
            page.wait_for_function(
                "([t,n])=>document.title.startsWith(t) && document.querySelector('main select').value===String(n)",
                arg=[case["title"], n],
            )
            state = page.evaluate("""() => {
                document.querySelectorAll('details').forEach(d=>d.open=true)
                const text=q=>document.querySelector(q)?.textContent
                const all=q=>Array.from(document.querySelectorAll(q),e=>e.textContent)
                return {
                  width:document.documentElement.scrollWidth,
                  values:all('.message'),samples:all('.sample'),source:all('.original'),
                  goal:text('.request'),stop:text('.stop'),rating:text('.grade'),ref:text('.reference'),
                  main:text('main'),model:text('.model'),reply:text('.reply'),wire:text('.wire'),
                  tools:text('.tools'),settings:text('.settings'),
                  links:Array.from(document.querySelectorAll('.meta a'),a=>a.hash)
                }
            }""")
            assert state["width"] <= page.viewport_size["width"], (key, n)
            assert f"#{case['mate']}/walk/{n}" in state["links"]
            assert all(
                f"#{key[:-1]}{arm}/walk/{n}" in state["links"] for arm in "ABCD" if arm != key[-1]
            )
            if n == 0:
                assert state["goal"] == case["prompt"]
                assert state["source"] == list(case["files"].values())
            elif n == 4:
                assert state["stop"] == case["error"]
            elif n == 6:
                assert page.text_content(".attempted") == ("Yes" if case["attempted"] else "No")
                if case["reason"]:
                    assert page.text_content(".reason") == case["reason"]
                else:
                    assert not page.locator(".reason").count()
                assert state["rating"] == case["grade"] and state["ref"] == case["reference"]
                assert all(v["reason"] in state["main"] for v in case["votes"])
                if case["following"]:
                    assert "#" + case["following"] + "/walk/5" in state["links"]
            else:
                s = case["steps"][3 if n == 5 else n - 1]
                settings = dict(s["payload"])
                assert state["values"] == [m["content"] for m in settings.pop("messages")]
                assert json.loads(state["settings"]) == settings
                assert state["reply"] == s["reply"] and state["tools"] == s["tools"]
                assert state["samples"] == [case["files"][a["path"]] for a in s["samples"]]
                assert all(
                    label in state["main"]
                    for label in ("Shared storage", "Other nodes", "Artifacts and records")
                )
                if n == 5:
                    assert page.text_content(".cached") == str(
                        s["usage"]
                        .get("prompt_tokens_details", {})
                        .get("cached_tokens", "Unavailable")
                    )
                    assert page.text_content(".above") == (
                        "Yes" if s["usage"]["completion_tokens"] > 1024 else "No"
                    )
                    assert state["wire"] == s["wire"] and s["model"] in state["model"]
                    assert str(s["usage"]["completion_tokens"]) + " generated" in state["main"]
                else:
                    assert "No model ran" in state["model"]
                    if n == 1:
                        assert (
                            "received the planner’s instructions and check as suggestions"
                            in state["main"]
                        )
                        assert "used the user request as the check" in state["main"]
                    elif n == 2:
                        assert "Saved one unpublished candidate" in state["main"]
                    else:
                        assert "blocked the root task" in state["main"]
            page.locator("#next").press("Enter")
        expect(page.locator("main select")).to_have_value("0")
    page.locator("main select").select_option("5")
    page.locator(".mate").click()
    expect(page.locator("#example")).to_have_value(case["mate"])
    page.keyboard.press("ArrowLeft")
    expect(page.locator(".stop")).to_be_visible()
    page.keyboard.press("ArrowRight")
    expect(page.locator(".wire")).to_have_count(1)


if __name__ == "__main__":
    cases = guide()
    with sync_playwright() as p, closing(chromium(p)) as browser:
        for width in (390, 1280):
            page = browser.new_page(offline=True, viewport=dict(width=width, height=850))
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.set_default_timeout(6000)
            inspect(page, cases)
            assert not errors, errors
            page.close()
            print(width, "verified 672 screens", flush=True)
