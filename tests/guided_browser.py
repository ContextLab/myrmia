"""Offline Chromium check of the five-example introduction at two widths."""

import json
from contextlib import closing

from playwright.sync_api import sync_playwright

from benchmarks.guided import PAGE, build
from tests.browser_runtime import chromium


def check(browser, width):
    page = browser.new_page(viewport={"width": width, "height": 810}, offline=True)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on(
        "request",
        lambda r: errors.append(r.url) if not r.url.startswith(("file:", "blob:")) else None,
    )
    page.set_default_timeout(3500)
    url = PAGE.as_uri()
    page.goto(url)
    loc = page.locator

    def arrive(pattern):
        page.wait_for_url(pattern)
        loc(f'article[data-position="{pattern.split("#")[1]}"]').wait_for()

    assert loc("#example").input_value() == "r2A"
    loc("nav .primary").press("Enter")
    arrive("**#r2A/1")
    loc(".transcript summary").press("Space")
    loc("nav .primary").click()
    arrive("**#r2A/2")
    assert loc(".transcript[open]").count() == 1
    page.go_back()
    arrive("**#r2A/1")
    loc("#step").select_option("3")
    arrive("**#r2A/3")
    loc("nav button").first.click()
    arrive("**#r2A/2")
    count = downloads = 0
    for key, row in build().items():
        if loc("#example").input_value() == key:
            loc("#step").select_option("0")
        else:
            loc("#example").select_option(key)
        arrive("**#" + key + "/0")
        assert loc(".goal").text_content() == row["prompt"]
        if key == "r7B":
            assert "Repeat" not in loc("#step").text_content()
        assert loc(".file").all_text_contents() == list(row["attachments"].values())
        for n, s in enumerate(row["steps"], 1):
            loc("nav .primary").click()
            arrive(f"**#{key}/{n}")
            assert loc("#step").input_value() == str(n)
            assert s["reply"]["model"] in loc(".model").first.text_content()
            assert (s["send"]["role"].get("task") or "Before task assignment") in loc(
                ".model"
            ).last.text_content()
            if not loc(".transcript[open]").count():
                loc(".transcript summary").click()
            p = s["send"]["payload"]
            assert loc(".message").all_text_contents() == [
                m["content"] or "" for m in p["messages"]
            ]
            assert loc(".answer").all_text_contents() == (
                [s["reply"]["content"]] if s["reply"]["content"] else []
            )
            assert loc(".arguments").all_text_contents() == [
                t["function"]["arguments"] for t in s["reply"]["tools"] or []
            ]
            inputs = loc(".cols > section").first.inner_text()
            if key == "theater" and n == 3:
                assert inputs.count("earlier write request") == 2
                assert loc(".prior-write").all_text_contents() == list(row["files"].values())
            if key == "r7B":
                assert "never reached" not in loc("footer").inner_text()
                assert "Repeat" not in loc("nav").inner_text()
            if key == "e3A" and n == 3:
                assert (
                    "Staff child · running · writer dispatched"
                    in loc(".effect").nth(1).inner_text()
                )
            for name in [
                *row["attachments"],
                *s.get("drafts", {}),
                *[t["function"]["name"] for t in p.get("tools", [])],
            ]:
                assert name in inputs
            assert loc(".effect > b").all_text_contents() == [
                "Shared storage",
                "Other nodes",
                "Files and records",
                "Other activity",
            ]
            changes = loc(".right section").last.inner_text()
            for e in s["events"]:
                if e["kind"] == "note":
                    assert e["data"]["note"] in changes
                if e["kind"] == "workspace":
                    result = e["data"]["result"]
                    assert (
                        result.get("error") or result.get("text") or "shared this note"
                    ) in changes
                if e["kind"] == "tool_result":
                    assert e["data"]["write"]["path"] in changes
            for e in s["run"]:
                if e["type"] == "task_status" and e["task_id"] != s["send"]["role"].get("task"):
                    assert json.loads(e["detail"])["status"] in changes
                if e["type"] == "check":
                    assert json.loads(e["detail"])["verdict"] in changes
                if e["type"] == "artifact_version":
                    assert "staged" in changes
                if e["type"] == "artifact_published":
                    assert "published" in changes
                if e["type"] == "blocked":
                    assert "blocked" in changes
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert loc("nav .primary").bounding_box()["y"] < 810
            count += 1
        loc("nav .primary").click()
        arrive(f"**#{key}/{len(row['steps']) + 1}")
        assert loc(".file").all_text_contents() == list(row["files"].values())
        assert loc("a[download]").count() == len(row["files"])
        for name, body in row["files"].items():
            with page.expect_download() as pending:
                loc(f'a[download="{name}"]').click()
            assert (
                pending.value.suggested_filename == name
                and pending.value.path().read_bytes() == body.encode()
            )
            downloads += 1
        if key.startswith("r2"):
            assert "Both writers" not in loc("article").inner_text()
            loc("article summary").click()
            assert "Both writers" in loc("article").inner_text()
        if not row["files"]:
            assert "No file was available" in loc("article").inner_text()
    assert not errors, errors
    print(width, count, "calls", downloads, "downloads")
    page.close()


if __name__ == "__main__":
    with sync_playwright() as api, closing(chromium(api)) as browser:
        for width in (390, 1280):
            check(browser, width)
