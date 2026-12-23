"""Check each step, exact messages, tool calls and retrieved files against the replay."""

from contextlib import closing
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

from benchmarks import assignment_report, permission_report, route_report
from tests.browser_runtime import chromium


def check(browser, width, report=assignment_report):
    data = report.record()
    paired = "comparison" in data
    page = browser.new_page(
        viewport=dict(width=width, height=840), offline=True, accept_downloads=True
    )
    page.set_default_timeout(3000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "request",
        lambda r: errors.append(r.url) if not r.url.startswith(("file:", "blob:")) else None,
    )
    url = report.PAGE.resolve().as_uri()
    count = downloads = 0
    page.goto(url)
    key0 = data["freeze"]["order"][0] if paired else "theater"
    assert page.locator("#cases").input_value() == key0
    assert (
        page.locator(".walk-goal").text_content()
        == data["records"][key0]["trace"]["request"]["goal"]
    )
    page.goto(url + "#" + key0 + "/1")
    assert not errors, errors
    assert page.locator("#cases").input_value() == key0
    page.get_by_role("button", name="Back").last.click()
    page.wait_for_url("**#" + key0 + "/0")
    if paired:
        page.get_by_role("button", name="Compare").click()
        page.wait_for_url("**#" + key0[:-1] + "B/0")
    for key, d in data["records"].items():
        tr = d["trace"]
        case = next(c for c in data["cases"] if c["id"] == (key[:-1] if paired else key))
        steps = report.rows(tr, "send")
        replies = {r["call"]: r for r in report.rows(tr, "receive")}
        page.locator("#cases").select_option(key)
        for i in range(len(steps) + 2):
            page.wait_for_function(
                "n=>document.querySelector('#steps').selectedIndex===n && document.querySelector('#cases').value===location.hash.slice(1).split('/')[0]",
                arg=i,
            )
            assert not errors, errors
            count += 1
            assert page.locator("#cases").input_value() == key
            if i < len(steps):
                assert steps[i]["payload"]["model"] in page.locator(".walk-following").inner_text()
            if i == 0:
                assert page.locator(".walk-goal").text_content() == tr["request"]["goal"]
                if paired:
                    assert page.locator(".walk-original").all_text_contents() == list(
                        case.get("files", {}).values()
                    )
            elif i <= len(steps):
                assert page.locator(".walk-shortcuts button").all_text_contents() == [
                    "Exact prompt",
                    "Model response",
                    "What changed",
                    "What happened next",
                ]
                if key == "e3A" and i == 2:
                    assert page.locator("#title").inner_text().startswith("Child task")
                if key in ("w4A", "w4B") and i == 2 and report is route_report:
                    assert (
                        "saves your reply as closure.txt" in page.locator(".walk-save").inner_text()
                    )
                if paired and tr["files"]:
                    found = data["excerpts"][key][i - 1]
                    visible = page.locator(".walk-visible").inner_text()
                    for fid, start, end, view, msg in found["ranges"]:
                        label = {"literal original": "literal text", "original": "sample"}[view]
                        assert f"{label} · bytes [{start}, {end}) · message {msg}" in visible
                s = steps[i - 1]
                r = replies[s["call"]]
                assert (
                    r["model"] == s["payload"]["model"]
                    and r["model"] in page.locator("article").inner_text()
                )
                if key == "pickup" and i == 1:
                    assert (
                        "incompatible with the requested text route"
                        in page.locator(".walk-discarded").inner_text()
                    )
                if key == "cafe" and i == 2:
                    assert "Drafts · closure.txt" in page.locator(".walk-row").last.inner_text()
                if key == "theater" and i == 2:
                    writes = [json.loads(t["function"]["arguments"]) for t in r["tools"]]
                    assert page.locator(".walk-write:visible").all_text_contents() == [
                        w["content"] for w in writes
                    ]
                if key == "theater" and i == 4:
                    bodies = page.locator(".walk-body")
                    assert bodies.count() == 2
                    for j, (path, content) in enumerate(d["files"].items()):
                        entry = bodies.nth(j).locator("..")
                        assert path in entry.locator("summary").inner_text()
                        entry.locator("summary").click()
                        assert bodies.nth(j).inner_text() == content
                if key in {"theater", "garden"} and i == 1:
                    assert "Direct work" in page.locator(".walk-assignment").inner_text()
                    assert ("not included" in page.locator(".walk-context").inner_text()) == (
                        key == "garden"
                    )
                    assert "No child tasks recorded" in page.locator("article").inner_text()
                if key == "garden" and i in (3, 4):
                    storage = page.locator(".walk-row").first.inner_text()
                    assert ("Note shared" in storage) == (i == 3)
                    assert ("Operation failed" in storage) == (i == 4)
                    assert "no call ID" in storage
                page.get_by_role("button", name="Exact prompt").click()
                assert page.locator("details[open] .walk-message").all_text_contents() == [
                    m["content"] for m in s["payload"]["messages"] if m.get("content") is not None
                ]
                page.get_by_role("button", name="Model response").click()
                assert page.locator(".walk-reply").all_text_contents() == (
                    [r["content"]] if r.get("content") is not None else []
                )
                if r.get("tools") is not None:
                    assert json.loads(page.locator(".walk-tools").text_content()) == r["tools"]
                page.get_by_role("button", name="What changed").click()
                body = page.locator("article").inner_text()
                for field in (
                    "Shared storage",
                    "Other nodes",
                    "Artifacts and records",
                    "Submission files" if tr["files"] else "No attachments.",
                ):
                    assert field in body, (key, i, field)
                assert (
                    not page.locator("details[open]")
                    .filter(has=page.get_by_text("Outcomes across the whole attempt"))
                    .count()
                )
                for label in ("Published at snapshot", "Check · PASS"):
                    if label in body:
                        assert body.index("Outcomes across the whole attempt") < body.index(label)
                for e in report.rows(tr, "tool_result"):
                    if e["call"] == s["call"] and e.get("write"):
                        w = e["write"]
                        assert f"Write receipt · {w['path']} · {w['size']} bytes" in body
                start = next(
                    j
                    for j, e in enumerate(tr["events"])
                    if e["kind"] == "send" and e["data"]["call"] == s["call"]
                )
                for e in tr["events"][start + 1 :]:
                    if e["kind"] == "send":
                        break
                    if e["kind"] == "workspace":
                        status = (
                            "Note shared"
                            if e["data"]["result"].get("shared")
                            else "Operation failed"
                        )
                        if "notes" in e["data"]["result"]:
                            status = "Notes returned · " + str(len(e["data"]["result"]["notes"]))
                        assert status in body, (key, i, status)
                page.get_by_role("button", name="What happened next").click()
                assert (
                    "No further sends recorded in this snapshot."
                    if i == len(steps)
                    else f"Recorded call {i + 1} of {len(steps)}"
                ) in body
            else:
                if paired:
                    assert page.locator(".walk-effective").is_visible()
                    if report is permission_report:
                        assert sorted(
                            page.locator(".walk-draft-body").all_text_contents()
                        ) == sorted(d["drafts"].values())
                        calls = [step["call"] for step in steps]
                        for number, ref in enumerate(d["drafts"]):
                            link = data["scores"][key]["links"][ref]
                            targets = link["writers"] + link["reviews"]
                            detail = page.locator(".walk-draft-body").nth(number).locator("..")
                            for j, target in enumerate(targets):
                                index = calls.index(target) + 1
                                detail.locator("summary").first.click()
                                button = detail.locator(".walk-open-call").nth(j)
                                assert button.inner_text().endswith(f"step {index + 1}")
                                button.click()
                                page.wait_for_url(f"**#{key}/{index}")
                                page.wait_for_function(
                                    "i=>document.querySelector('#steps').selectedIndex===i",
                                    arg=index,
                                )
                                page.locator("#steps").select_option(str(i))
                                page.wait_for_url(f"**#{key}/{i}")
                                page.wait_for_function(
                                    "i=>document.querySelector('#steps').selectedIndex===i", arg=i
                                )
                        for item in report.rows(tr, "withheld"):
                            assert item["reason"] in page.locator(".walk-withheld").inner_text()
                    if key in ("w4A", "w4B") and report is route_report:
                        assert str(len(tr["results"])) in page.locator(".walk-staged").inner_text()
                        assert "No publication" in page.locator("article").inner_text()
                    for f in report.rows(tr, "requested_files")[-1:]:
                        assert (
                            ", ".join(f["filenames"])
                            in page.locator(".walk-effective").inner_text()
                        )
                assert page.locator(".walk-result").all_text_contents() == list(d["files"].values())
                for path, text in d["files"].items():
                    with page.expect_download() as saved:
                        page.get_by_role("button", name="Download " + path, exact=True).click()
                    assert saved.value.suggested_filename == Path(path).name
                    assert Path(saved.value.path()).read_bytes() == text.encode()
                    downloads += 1
                assert all(
                    v["reason"] in page.locator("article").inner_text()
                    for v in data["scores"][key]["votes"]
                )
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), (key, i)
            if i <= len(steps):
                page.locator("nav .primary").last.press("Enter")
    with page.expect_download() as saved:
        page.locator("#save").click()
    assert saved.value.suggested_filename == report.PAGE.parent.name + ".json"
    assert json.loads(Path(saved.value.path()).read_bytes()) == data
    assert not errors, errors
    page.close()
    print(width, count, downloads, "and full record")


if __name__ == "__main__":
    with sync_playwright() as p, closing(chromium(p)) as browser:
        for w in (390, 1280):
            check(browser, w)
            check(browser, w, route_report)
            check(browser, w, permission_report)
