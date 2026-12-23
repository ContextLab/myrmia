"""Exercise every recorded step in the standalone reader without network access."""

import json
import re
from contextlib import closing
from hashlib import sha256
from pathlib import Path

from playwright.sync_api import sync_playwright

from benchmarks.field_return.report import PAGE, record, rows, verify_study
from tests.browser_runtime import chromium


def check(browser, width, data, source=PAGE):
    page = browser.new_page(offline=True, viewport={"width": width, "height": 810})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on(
        "request",
        lambda req: None if req.url.startswith(("file:", "blob:")) else errors.append(req.url),
    )
    page.set_default_timeout(3000)
    page.goto(source.resolve().as_uri())
    loc = page.locator

    def arrive(key, index):
        assert not errors, errors
        loc(f'article[data-position="{key}/{index}"]').wait_for()
        assert loc("#step").input_value() == str(index)
        assert loc("#example").input_value() == key
        total = len(data["rows"][key]["steps"])
        if 0 < index <= total:
            assert loc(".rail [aria-current] span").text_content() == str(index)
            assert loc("#step option:checked").text_content().startswith(f"Call {index} · ")
            assert loc("#meter").text_content() == f"Call {index} of {total}"
        else:
            assert loc(".rail [aria-current] span").text_content() == "·"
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
            assert len(set(loc("#step option").all_text_contents())) == len(row["steps"]) + 2
        if not row["steps"]:
            assert "before calling a model" in loc("article").inner_text()
        for pos in range(1, len(row["steps"]) + 2):
            dest = loc("nav .primary").inner_text()
            loc("nav .primary").press("Enter")
            arrive(key, pos)
            if pos <= len(row["steps"]):
                assert "Call " + str(pos) in dest
            else:
                assert loc("h1").inner_text() in dest
            assert loc(".rail [aria-current]").inner_text().endswith(loc("h1").inner_text())
            if pos > len(row["steps"]):
                break
            count += 1
            step = row["steps"][pos - 1]
            group = row["trace"]["events"][slice(*step["span"])]
            [send] = rows(group, "send")
            if rows(group, "not_sent"):
                assert "Canceled before dispatch" in loc(".reply").inner_text()
                continue
            [reply] = rows(group, "receive")
            assert send["role"]["model"] in loc(".model").first.inner_text()
            assert (send["role"].get("task") or "Planner") in loc(".model").nth(1).inner_text()
            assert loc(".message").all_text_contents() == [
                m["content"] for m in send["payload"]["messages"]
            ]
            assert not loc(".transcript[open]").count()
            if key == "A5" and pos == 1:
                assert "never ran" not in loc("article").inner_text()
                assert "Ask the user" not in loc(".rail").text_content()
                assert "Read orchard" not in " ".join(loc("#step option").all_text_contents()[2:])
            if key == "A5" and pos == 5 and "flow" not in row:
                assert loc(".sequence").inner_text().count("user · Workspace result") == 3
            if key[1] == "5" and "flow" not in row:
                loc(".trace > summary").click()
                assert "Absent from excerpts" not in loc(".trace").text_content()
                assert "Absent from excerpts" not in loc("article").inner_text()
                loc(".comparison > summary").click()
                markers = (
                    loc(".effect")
                    .filter(has=page.get_by_text("In source excerpts", exact=True))
                    .inner_text()
                )
                assert "pears" in markers and "Booking RB-482" not in markers
                assert ("14 crates" in markers) == (pos >= (5 if key == "A5" else 3))
            if reply.get("withheld"):
                assert "withheld" in loc(".reply").inner_text() and not loc(".answer").count()
            else:
                assert loc(".answer").text_content() == reply["content"]
            assert loc("h2").all_text_contents() == [
                "Prompt, files and tools",
                "Model response",
                "What changed",
            ]
            loc(".transcript summary").press("Space")
            assert loc(".transcript").get_attribute("open") is not None
            assert loc(".message").first.is_visible()
            loc(".transcript summary").press("Space")
            if "flow" in row:
                flow = row["flow"][pos - 1]
                section = flow["passage"]
                if key == "B3" and pos == 13:
                    assert "No spare project calls" in loc(".flow").inner_text()
                    assert "Stopped without a summary" in loc("h1").inner_text()
                if key == "B4" and pos == 3:
                    assert "Share a note" in loc("h1").inner_text()
                if key == "A3" and pos == 2:
                    assert "read notes, share a note, search documents" in loc(".flow").inner_text()
                if flow["node"]:
                    assert not loc(".draft").count()
                if send["role"]["kind"] in ("verify", "repair"):
                    assert flow["candidate"]
                    assert loc(".draft").all_text_contents() == [row["drafts"][flow["candidate"]]]

                if section and section["message"]:
                    original = data["cases"][int(key[1]) - 1]["inputs"][section["file"]]
                    assert (
                        loc(".passage").text_content()
                        == original.encode()[section["start"] : section["end"]].decode()
                    )
                assert loc(".linked-summary").all_text_contents() == [
                    row["drafts"][child["path"]] for child in flow["children"] if child["message"]
                ]
                assert loc(".ranked").all_text_contents() == [
                    excerpt["text"] for excerpt in flow["ranked"]
                ]
                if key == "A3" and pos == 1:
                    assert "0 non-document parts" in loc("article").inner_text()
                    assert "8 readers · 3 merges" in loc("article").inner_text()
                    assert loc("summary").filter(has_text="Allocation record").count() == 2
            elif send["role"]["kind"] in ("verify", "repair"):
                assert loc(".draft").all_text_contents() == list(row["drafts"].values())
            assert loc(".range").all_text_contents() == [
                data["cases"][int(key[1]) - 1]["inputs"][
                    next(f["path"] for f in row["trace"]["files"] if f["id"] == fid)
                ]
                .encode()[a:b]
                .decode()
                for fid, a, b, _, _ in step["ranges"]
            ]
            events = row["trace"]["events"]
            next_index = step["span"][1]
            stop = events[next_index]["ts"] if next_index < len(events) else float("inf")
            start = next(e["ts"] for e in group if e["kind"] == "receive")
            for title, expected in [
                ("Submission events from this send until the next send or end", group),
                (
                    "Run events after this reply until the next send or end",
                    [e for e in row["trace"]["run_events"] if start <= e["ts"] < stop],
                ),
            ]:
                serialized = loc("summary").filter(has_text=title).locator("+ pre").text_content()
                assert json.loads(serialized) == expected
            for event in row["trace"]["run_events"]:
                if start <= event["ts"] < stop:
                    assert (
                        f"#{event['id']} · {event['type'].replace('_', ' ')} ·"
                        in loc(".flow").text_content()
                    )
                    if event["type"] in ("receipt", "charge", "dispatch"):
                        assert (
                            event["type"]
                            in loc(".flow .effect")
                            .filter(has=page.get_by_text("Records", exact=True))
                            .inner_text()
                            .lower()
                        )
                    if event["type"] == "task_claimed":
                        detail = json.loads(event["detail"])
                        assert f"{detail['from']} → {detail['to']}" in loc(".flow").inner_text()
            current = send["role"].get("task", "") + " · "

            def interval(line, row=row, pos=pos):
                if "flow" not in row:
                    return line
                if line.startswith("Local summary check · "):
                    passage = row["flow"][pos - 1]["passage"]
                    if not passage:
                        return line
                    start, end = passage["start"], passage["end"]
                    suffix = f"bytes {start + 1}–{end}"
                    assert line.endswith(suffix)
                    return line.removesuffix(suffix) + f"bytes [{start}, {end})"
                if not line.startswith(("Logged source access · ", "Read ")):
                    return line
                return re.sub(
                    r"bytes (\d+)–(\d+)",
                    lambda match: f"bytes [{match[1]}, {int(match[2]) + 1})",
                    line,
                    count=1,
                )

            changes_by_label = step["changes"].copy()
            for event in group:
                if event["kind"] == "source_read":
                    assert event["ts"] < start
                    access = event["data"]
                    line = f"Logged source access · file {access['file']}, bytes {access['start']}–{access['end'] - 1}."
                    assert (
                        interval(line) + " Recorded before the reply."
                        in loc(".flow section").first.inner_text()
                    )
                    changes_by_label["Records"] = [
                        x for x in changes_by_label["Records"] if x != line
                    ]
                    assert line not in loc(".flow section").last.inner_text()
            nodes = changes_by_label.pop("Nodes")
            changes_by_label["Other nodes"] = [
                line for line in nodes if not line.startswith(current)
            ]
            if any(line.startswith(current) for line in nodes):
                changes_by_label["This node"] = [line for line in nodes if line.startswith(current)]
            for label, changes in changes_by_label.items():
                item = (
                    loc(".flow .effect")
                    .filter(has=page.get_by_text(label, exact=True))
                    .locator("div")
                )
                if changes:
                    changes = [interval(c) for c in changes]
                    assert item.locator("p").all_text_contents() == changes, (
                        key,
                        pos,
                        label,
                        changes,
                    )
                else:
                    assert item.inner_text() == "No recorded change."
            if width == 390 and pos == 1:
                for button, label in zip(
                    loc(".jump button").all(), loc("h2").all_text_contents(), strict=True
                ):
                    button.click()
                    assert loc("h2:focus").inner_text() == label
        assert loc("a[download]").count() == len(row["files"])
        assert loc(".answer").all_text_contents() == [x["text"] for x in row["entry"]["streams"]]
        for name, body in row["files"].items():
            with page.expect_download() as pending:
                loc("a[download]").click()
            assert pending.value.suggested_filename == Path(name).name
            assert pending.value.path().read_bytes() == body.encode()
            downloads += 1
    if source != PAGE:
        assert count == sum(len(row["steps"]) for row in data["rows"].values())
        assert downloads == sum(len(row["files"]) for row in data["rows"].values())
        assert not errors, errors
        print(width, count, "sends", downloads, "downloads")
        page.close()
        return
    assert (count, downloads) == (26, 4)
    loc("#example").select_option("A2")
    arrive("A2", 0)
    loc("nav .primary").click()
    arrive("A2", 1)
    loc(".choices button").last.click()
    arrive("A4", 0)
    if width < 861:
        loc("#step").select_option("2")
    else:
        loc(".rail button").nth(2).press("Enter")
    arrive("A4", 2)
    loc(".transcript summary").press("Enter")
    loc("nav button").first.click()
    arrive("A4", 1)
    assert loc(".transcript[open]").count() == 1
    page.go_back()
    arrive("A4", 2)
    if width == 1280:
        page.set_viewport_size({"width": 1280, "height": 650})
        page.goto(source.resolve().as_uri() + "#A5/8")
        arrive("A5", 8)
        button = loc(".rail [aria-current]").bounding_box()
        assert 0 <= button["y"] < button["y"] + button["height"] <= 650
    assert not errors, errors
    print(width, count, "calls", downloads, "downloads")
    page.close()


if __name__ == "__main__":
    data = record(PAGE.read_text())
    verify_study(data)
    with sync_playwright() as api, closing(chromium(api)) as browser:
        for width in [390, 1280]:
            check(browser, width, data)
