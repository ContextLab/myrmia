"""Exercise every recorded step in the standalone reader without network access."""

import json
from contextlib import closing
from hashlib import sha256
from pathlib import Path

from playwright.sync_api import sync_playwright

from benchmarks.field_return.report import PAGE, record, rows, verify_study
from tests.browser_runtime import chromium


def check(browser, width, data):
    page = browser.new_page(offline=True, viewport={"width": width, "height": 810})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on(
        "request",
        lambda req: None if req.url.startswith(("file:", "blob:")) else errors.append(req.url),
    )
    page.set_default_timeout(3000)
    page.goto(PAGE.resolve().as_uri())
    loc = page.locator

    def arrive(key, index):
        assert not errors, errors
        loc(f'article[data-position="{key}/{index}"]').wait_for()
        assert loc("#step").input_value() == str(index)
        assert loc("#example").input_value() == key
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), (
            key,
            index,
            width,
        )

    arrive("A1", 0)
    count = downloads = 0
    for key, row in data["rows"].items():
        loc("#example").select_option(key)
        arrive(key, 0)
        assert loc(".goal").text_content() == row["trace"]["request"]["goal"]
        assert loc(".file").all_text_contents() == list(
            data["cases"][int(key[1]) - 1]["inputs"].values()
        )
        rendered = page.evaluate("key=>JSON.stringify(records.rows[key].trace,null,2)", key)
        downloads_for_width = row["recovery"][str(width)]["trace_downloads"]
        assert set(downloads_for_width.values()) == {sha256(rendered.encode()).hexdigest()}
        if key[1] == "6":
            assert "minutes.txt · requested but missing" in loc("article").inner_text()
        if key == "A5":
            assert len(set(loc("#step option").all_text_contents())) == 9
        if not row["steps"]:
            assert "before calling a model" in loc("article").inner_text()
        for pos in range(1, len(row["steps"]) + 2):
            dest = loc("nav .primary").inner_text()
            loc("nav .primary").press("Enter")
            arrive(key, pos)
            assert loc("h1").inner_text() in dest
            if pos > len(row["steps"]):
                break
            count += 1
            step = row["steps"][pos - 1]
            group = row["trace"]["events"][slice(*step["span"])]
            [send] = rows(group, "send")
            [reply] = rows(group, "receive")
            assert send["role"]["model"] in loc(".model").first.inner_text()
            assert (send["role"].get("task") or "Planner") in loc(".model").nth(1).inner_text()
            assert loc(".message").all_text_contents() == [
                m["content"] for m in send["payload"]["messages"]
            ]
            if key[1] == "5":
                markers = (
                    loc(".effect")
                    .filter(has=page.get_by_text("In source excerpts", exact=True))
                    .inner_text()
                )
                assert "pears" in markers and "Booking RB-482" not in markers
                assert ("14 crates" in markers) == (pos >= (5 if key == "A5" else 3))
            assert loc(".answer").text_content() == reply["content"]
            assert loc("h2").all_text_contents() == [
                "Prompt, files and tools",
                "Model response",
                "What changed",
            ]
            assert loc(".transcript").get_attribute("open") is not None
            events = row["trace"]["events"]
            next_index = step["span"][1]
            stop = events[next_index]["ts"] if next_index < len(events) else float("inf")
            start = next(e["ts"] for e in group if e["kind"] == "receive")
            for event in row["trace"]["run_events"]:
                if start <= event["ts"] < stop:
                    assert (
                        f"#{event['id']} · {event['type'].replace('_', ' ')} ·"
                        in loc(".right").text_content()
                    )
                    if event["type"] in ("receipt", "charge", "dispatch"):
                        assert (
                            event["type"]
                            in loc(".right .effect")
                            .filter(has=page.get_by_text("Records", exact=True))
                            .inner_text()
                            .lower()
                        )
                    if event["type"] == "task_claimed":
                        detail = json.loads(event["detail"])
                        assert f"{detail['from']} → {detail['to']}" in loc(".right").inner_text()
            for label, changes in step["changes"].items():
                assert loc(".right .effect").filter(
                    has=page.get_by_text(label, exact=True)
                ).locator("div").text_content() == (" ".join(changes) or "No recorded change.")
            if width == 390 and pos == 1:
                for button in loc(".jump button").all():
                    button.click()
                    assert loc("h2:focus").inner_text() == button.inner_text()
        assert loc("a[download]").count() == len(row["files"])
        assert loc(".answer").all_text_contents() == [x["text"] for x in row["entry"]["streams"]]
        for name, body in row["files"].items():
            with page.expect_download() as pending:
                loc("a[download]").click()
            assert pending.value.suggested_filename == Path(name).name
            assert pending.value.path().read_bytes() == body.encode()
            downloads += 1
    assert (count, downloads) == (26, 4)
    loc("#example").select_option("A2")
    arrive("A2", 0)
    loc("nav .primary").click()
    arrive("A2", 1)
    loc(".choices button").last.click()
    arrive("A4", 0)
    loc("#step").select_option("2")
    arrive("A4", 2)
    loc(".transcript summary").press("Enter")
    loc("nav button").first.click()
    arrive("A4", 1)
    assert loc(".transcript[open]").count() == 0
    page.go_back()
    arrive("A4", 2)
    assert not errors, errors
    print(width, count, "calls", downloads, "downloads")
    page.close()


if __name__ == "__main__":
    data = record(PAGE.read_text())
    verify_study(data)
    with sync_playwright() as api, closing(chromium(api)) as browser:
        for width in [390, 1280]:
            check(browser, width, data)
