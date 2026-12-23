"""Offline Chromium check of every guided recording at two widths."""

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
    page.goto(url + "#r2A/0")
    loc = page.locator

    def arrive(pattern):
        page.wait_for_url(pattern)
        loc(f'article[data-position="{pattern.split("#")[1]}"]').wait_for()

    assert loc("#example").input_value() == "r2A"
    loc("nav .primary").press("Enter")
    arrive("**#r2A/1")
    assert loc(".snippet").text_content() in loc(".message").last.text_content()
    loc(".transcript summary").press("Space")
    loc("nav .primary").click()
    arrive("**#r2A/2")
    assert loc(".transcript[open]").count() == 1
    page.go_back()
    arrive("**#r2A/1")
    page.go_forward()
    arrive("**#r2A/2")
    page.go_back()
    arrive("**#r2A/1")
    if width < 861:
        loc("#step").select_option("3")
    else:
        loc(".rail button").nth(3).press("Enter")
    arrive("**#r2A/3")
    loc("nav button").first.click()
    arrive("**#r2A/2")
    count = downloads = 0
    page.goto(url + "#theater/2")
    arrive("**#theater/2")
    page.reload()
    arrive("**#theater/2")
    loc(".transcript summary").press("Enter")
    loc(".access[open]").wait_for()
    loc(".transcript summary").press("Enter")
    loc(".access:not([open])").wait_for()
    assert "Confirmed writes" in loc(".result-line").inner_text()
    if width >= 1000:
        for selector in (".identity", ".snippet", ".reply-body", ".result-line"):
            bounds = loc(selector).bounding_box()
            assert bounds["y"] + bounds["height"] < loc("nav").bounding_box()["y"]
    loc(".reply-toggle").click()
    assert loc(".reply-body.expanded .arguments").count() == 2
    assert 0 <= loc(".reply h2:focus").bounding_box()["y"] < 400
    loc(".reply-toggle").click()
    assert not loc(".reply-body.expanded").count()
    page.goto(url + "#writer-r1A/5")
    arrive("**#writer-r1A/5")
    assert "Review feedback" in loc(".snippet").inner_text()
    loc(".preview-link").press("Enter")
    assert page.evaluate("getSelection().toString()") == loc(".snippet").text_content()
    assert "Reviser" in loc(".model").last.inner_text()
    assert "four times" in loc(".feedback").text_content()
    assert "with review feedback" in loc(".transcript").text_content()
    assert "four times" not in loc(".draft").text_content()
    assert loc(".draft").text_content().count("blue") == 4
    assert loc(".answer").text_content().count("blue") == 2
    if width < 720:
        for i, label in enumerate(["Prompt, files and tools", "Model response", "What changed"]):
            loc(".jump button").nth(i).click()
            assert loc("h2:focus").inner_text() == label
            assert 0 <= loc("h2:focus").bounding_box()["y"] < 790
    page.goto(url + "#writer-h6A/2")
    arrive("**#writer-h6A/2")
    assert "Malformed decision" in loc(".flow").inner_text()
    assert "No question was saved" in loc(".flow").inner_text()
    loc("nav .primary").click()
    arrive("**#writer-h6A/3")
    loc("button", has_text="Same request").click()
    arrive("**#writer-h6B/0")
    for key, row in build().items():
        if loc("#example").input_value() == key:
            if width < 861:
                loc("#step").select_option("0")
            else:
                loc(".rail button").first.click()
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
            if key == "writer-r1A" and n == 7:
                for number in (4, 6):
                    item = loc(".rail button").nth(number)
                    assert item.get_attribute("aria-label") == f"Call {number} · Check the draft"
            assert s["reply"]["model"] in loc(".model").first.text_content()
            assert (s["send"]["role"].get("task") or "Before task assignment") in loc(
                ".model"
            ).last.text_content()
            assert loc(".rail [aria-current]").inner_text().endswith(loc("h1").inner_text())
            assert loc(".flow h2").all_text_contents() == [
                "Prompt, files and tools",
                "Model response",
                "What changed",
            ]
            assert loc(".input > b").all_text_contents()[:4] == [
                "Prompt",
                "Files in prompt",
                "Function tools",
                "Text commands",
            ]
            assert loc(".snippet").text_content() in loc(".message").last.text_content()
            assert row["setting"] in loc(".route").first.text_content()
            assert loc(".peek").count() == 1
            if s.get("setting"):
                assert s["setting"] in loc(".route").first.inner_text()
            if not loc(".transcript[open]").count():
                loc(".transcript summary").click()
            p = s["send"]["payload"]
            assert loc(".message").all_text_contents() == [
                m["content"] or "" for m in p["messages"]
            ]
            assert loc(".draft").all_text_contents() == list(s.get("drafts", {}).values())
            assert loc(".sequence strong").all_text_contents() == [
                f"{j} {m['role']}" for j, m in enumerate(p["messages"], 1)
            ]
            if key == "theater" and n == 3:
                assert "2 assistant · 2 earlier tool requests" in loc(".sequence").inner_text()
            assert len(loc(".transcript .source").all_text_contents()) == len(p["messages"])
            if key == "writer-r11A" and n == 5:
                assert loc(".shared-note").text_content() == "finding"
            if key in {"writer-r10B", "writer-r11B"} and s["send"]["role"]["kind"] == "solve":
                assert "Original instructions used" in loc(".flow").first.inner_text()
            assert not loc("article").get_by_text("Independent assessment after the run").count()
            assert loc(".question").all_text_contents() == (
                [s["question"]["question"]] if s.get("question") else []
            )
            assert loc(".answer").all_text_contents() == (
                [s["reply"]["content"]] if s["reply"]["content"] else []
            )
            assert loc(".arguments").all_text_contents() == [
                t["function"]["arguments"] for t in s["reply"]["tools"] or []
            ]
            inputs = loc(".flow > section").first.inner_text()
            if key == "theater" and n in (2, 3):
                assert "request permission" in inputs and "request a revised brief" in inputs
            if key == "theater" and n == 3:
                assert inputs.count("earlier write request") == 2
                assert loc(".prior-write").all_text_contents() == list(row["files"].values())
            if key == "r7B" and n == 3:
                assert "Extra data" in loc(".snippet").text_content()
            if key == "r7B":
                assert "never reached" not in loc("footer").inner_text()
                assert "Repeat" not in loc("nav .primary").inner_text()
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
            assert [x for x in loc(".effect > b").all_text_contents() if x != "This node"] == [
                "Shared storage",
                "Other nodes",
                "Artifacts",
                "Records",
                "Other activity",
            ]
            changes = loc(".flow section").last.inner_text()
            for e in s["events"]:
                if e["kind"] == "note":
                    assert e["data"]["note"] in changes
                if e["kind"] == "workspace":
                    result = e["data"]["result"]
                    assert (
                        result.get("error")
                        or result.get("text")
                        or ("found 0" if "notes" in result else "shared this note")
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
                    assert ("staff child only" in changes) == (key == "e3A")
                if e["type"] == "blocked":
                    assert "blocked" in changes
                if e["type"] == "release" and key.startswith("writer-"):
                    assert "released the reserved review" in changes
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert loc("nav .primary").bounding_box()["y"] < 810
            count += 1
        loc("nav .primary").click()
        arrive(f"**#{key}/{len(row['steps']) + 1}")
        assert loc(".run-error").all_text_contents() == ([row["error"]] if row["error"] else [])
        assert loc(".file").all_text_contents() == list(row["files"].values())
        assert loc("a[download]").count() == len(row["files"])
        assert loc(".question").all_text_contents() == [q["question"] for q in row["questions"]]
        assert row["assessment"]
        assert "study criteria" not in loc("article").inner_text()
        loc("article summary").first.click()
        expected = "Met" if row["assessment"]["passed"] else "Missed"
        assert expected + " the study criteria" in loc("article").inner_text()
        for vote in row["assessment"]["votes"]:
            assert vote["reason"] in loc("article").inner_text()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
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
            page.get_by_text("Compare the two outcomes", exact=True).click()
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
