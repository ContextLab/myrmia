"""Exercise the saved delivery walkthrough offline with Playwright and Chromium."""

from contextlib import closing
import json
from hashlib import sha256
from playwright.sync_api import sync_playwright
from tests.browser_runtime import chromium
from benchmarks.paired_recovery import ROOT, record, verify


def check_call(page, row, j, sends, blocks, receipt):
    trace = row["trace"]
    event = sends[j]
    send = event["data"]
    role = send["role"]
    facts = dict(
        page.locator("article .fact").evaluate_all(
            "xs=>xs.map(x=>[x.firstChild.textContent,x.lastChild.textContent])"
        )
    )
    assert facts["Requested model"] == send["payload"]["model"]
    assert facts["Reported model"] == receipt["data"]["model"] + " · match"
    assert facts["Route"] == ("After caller decision" if row["pause"] else "Ordinary submission")
    assert role["kind"] in facts["Node"]
    assert blocks["Visible reply"] == receipt["data"]["content"]
    assert page.locator("details.primary[open] pre").text_content() == blocks["Visible reply"]
    assert json.loads(blocks["Dispatch and budget"]) == {
        k: v for k, v in send.items() if k != "payload"
    }
    task = next((t for t in trace["tasks"] if t["id"] == role.get("task")), None)
    goal = task["goal"] if task else trace["request"]["goal"]
    assert facts["Assignment in prompt"] == goal
    messages = send["payload"]["messages"]
    assert any(goal in m["content"] for m in messages if m["role"] != "assistant")
    if len(messages) == 3:
        assert facts["New feedback"] == messages[-1]["content"]
        if "error" in facts["New feedback"]:
            assert "no file tools" in facts["Tool instructions"]
    if row["inputs"]:
        assert "list, read, find and outline" in facts["Tool instructions"]
        for f in row["inputs"]:
            assert f["path"] + " · full text in prompt" in facts["Files"]
            assert any(
                f["body"] in m["content"] or json.dumps(f["body"])[1:-1] in m["content"]
                for m in messages
                if m["role"] != "assistant"
            )
    else:
        assert facts["Files"] == "No attached files."
    assert not send["payload"].get("tools") and facts["Native tools"].startswith("None")
    assert "shared notes" in facts["Tool instructions"]
    assert ("clarification" in facts["Tool instructions"]) == (role["kind"] == "solve")
    if row["code"] in ("MC1", "FC1") and task:
        assert facts["Planner suggestions"].startswith("Instructions and check appear")
        assert json.loads(blocks["Planner context decision"])["data"]["included"]
    for child in trace["tasks"]:
        if child["parent_id"]:
            label = child["id"].split(":")[-1]
            assert label in facts["Node" if role.get("task") == child["id"] else "Other nodes"]
    if "Related workspace event" in blocks:
        work = json.loads(blocks["Related workspace event"])
        assert work in trace["events"] and work["data"]["command"] == receipt["data"]["content"]
        assert work["data"]["role"]["attempt"] == role["attempt"]
        assert "no call ID" in facts["Shared storage"]
        result = work["data"]["result"]
        assert (result.get("error") or "Notes returned · 0") in facts["Shared storage"]
    else:
        assert "No shared operation linked" in facts["Shared storage"]
        assert "workspace" not in blocks
    version = role.get("attempt", "").removesuffix("-review")
    outcomes = [r for r in trace["results"] if r["version"] == version]
    assert json.loads(blocks.get("Linked result versions", "[]")) == outcomes
    for r in outcomes:
        assert all(path in facts["Artifacts and records"] for path in r["files"])
    for run_event in trace["run_events"]:
        if run_event["type"] == "check":
            check = json.loads(run_event["detail"])
            if check["attempt"] == version:
                assert check == json.loads(blocks["Linked check"])
                assert "Check · " + check["verdict"] in facts["Artifacts and records"]
    if row["code"] == "MO4":
        assert "part-2 (0 calls in this recording)" in facts["Other nodes"]
    if row["code"] == "FO4" and j in (1, 2):
        assert "Command rejected" in facts["Shared storage"]
        if j == 1:
            assert "Attempt stopped" not in facts
        else:
            failure = json.loads(blocks["Attempt failure record"])
            assert failure in trace["run_events"] and failure["task_id"] == role["task"]
            assert json.loads(failure["detail"])["attempt"] == role["attempt"]
            assert facts["Attempt stopped"] == "Stopped after two failed project operations"
    for r in trace["events"]:
        if r["kind"] == "question" and r["data"].get("call") == send["call"]:
            assert facts["Question recorded"] == r["data"]["question"]
    for label in ("uncommitted", "optional"):
        assert str(send["balance"][label]) + " " + label in facts["Calls at dispatch"]
    next_label = facts["Next recorded call"]
    if j + 1 < len(sends):
        following = sends[j + 1]["data"]["role"]
        verb = {"solve": "Write", "verify": "Check"}[following["kind"]]
        assert next_label == verb + " · " + following["task"].split(":")[-1]
        assert f"Call {j + 2} · {next_label}" in page.locator(".pager .next").first.inner_text()
    else:
        assert next_label == "No later call recorded."


def check(browser, width):
    data = record()
    verify(data)
    page = browser.new_page(
        viewport={"width": width, "height": 880}, accept_downloads=True, offline=True
    )
    page.set_default_timeout(4000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    url = (ROOT / "walkthrough.html").as_uri()
    page.goto(url + "#FO4/0")
    assert page.locator("article pre").first.bounding_box()["y"] < 880
    page.locator(".location button").press("Enter")
    assert page.evaluate("document.activeElement.id") == "pick"
    page.goto(url)
    assert not page.locator("#comment").is_checked() and not page.locator("aside").count()
    page.locator(".pager .next").first.press("Enter")
    page.wait_for_url("**#MO1/1")
    page.wait_for_function("document.activeElement === document.querySelector('article')")
    page.locator(".pager a").first.press("Enter")
    page.wait_for_url("**#MO1/0")
    page.locator("#passes button").nth(1).press("Enter")
    page.wait_for_url("**#FO1/0")
    page.locator("#comment").press("Space")
    page.locator("article aside").wait_for()
    count = downloads = 0
    for key, r in data["rows"].items():
        events = r["trace"]["events"]
        sends = [e for e in events if e["kind"] == "send"]
        for i, note in enumerate(r["notes"]):
            page.goto(f"{url}#{key}/{i}")
            page.wait_for_function(
                "target=>document.querySelector('#steps a[aria-current]')?.hash===target",
                arg=f"#{key}/{i}",
            )
            page.get_by_text(note, exact=True).wait_for()
            assert not errors, errors
            assert page.evaluate("document.documentElement.scrollWidth") <= width, (key, i)
            assert page.locator("#steps a[aria-current]").count() == 1
            assert page.locator("article aside div").text_content() == note
            expected_hashes = [f"#{key}/{n}" for n in (i - 1, i + 1) if 0 <= n < len(r["notes"])]
            assert (
                page.locator(".pager a").evaluate_all("xs=>xs.map(x=>x.hash)")
                == expected_hashes * 2
            )
            if not i and not sends:
                assert "No model call recorded" in page.locator("article").inner_text()
            if i == 1 and r["pause"]:
                assert (
                    r["pause"]["pending"][0]["question"]
                    in page.locator(".fact span").all_text_contents()
                )
            if i == 2 and r["pause"]:
                answer = next(e["data"]["answer"] for e in events if e["kind"] == "response")
                assert page.locator("details.primary pre").text_content() == answer
            if not i:
                assert (
                    page.locator("article pre").first.text_content()
                    == r["trace"]["request"]["goal"]
                )
            j = i - (3 if r["pause"] else 1)
            if 0 <= j < len(sends):
                blocks = dict(
                    page.locator("article details").evaluate_all(
                        "xs=>xs.map(x=>[x.querySelector('summary').textContent,x.querySelector('pre').textContent])"
                    )
                )
                s = sends[j]["data"]
                assert json.loads(blocks["Full payload and tool settings"]) == s["payload"]
                receipt = next(
                    e for e in events if e["kind"] == "receive" and e["data"]["call"] == s["call"]
                )
                assert json.loads(blocks["Receipt"]) == receipt
                check_call(page, r, j, sends, blocks, receipt)
                for n, message in enumerate(s["payload"]["messages"], 1):
                    visible = blocks[f"{n} · {message['role']}"]
                    if len(message) > 2:
                        assert json.loads(visible) == message
                    else:
                        assert visible == message["content"]
                if j == len(sends) - 1 and key[2] == "2":
                    verdict = json.loads(blocks["Controller · check"])["detail"]["verdict"]
                    assert verdict == ("PASS" if key[1] == "O" else "NO VERDICT")
                    assert (
                        "Controller · blocked"
                        if key[1] == "C"
                        else "Controller · artifact_published"
                    ) in blocks
            links = page.locator("a.download").all()
            if i == 0:
                expected = r["inputs"]
            elif i == 1 and r["pause"]:
                expected = [r["pause"]]
            elif i == len(r["notes"]) - 2:
                expected = r["files"]
            elif i == len(r["notes"]) - 1:
                expected = [r["trace"]]
            else:
                expected = []
            for link, f in zip(links, expected, strict=True):
                page.wait_for_timeout(175)  # Stay below the browser download rate limit.
                with page.expect_download() as event:
                    link.press("Enter")
                raw = event.value.path().read_bytes()
                if "body" in f:
                    assert (
                        raw == f["body"].encode()
                        and event.value.suggested_filename == f["path"].split("/")[-1]
                    )
                else:
                    assert json.loads(raw) == f
                    if f is r["trace"]:
                        assert all(
                            sha256(raw).hexdigest() == v["trace_download"]
                            for v in r["recovery"]["visits"]
                        )
                downloads += 1
            count += 1
    assert not errors, errors
    print(width, count, "steps", downloads, "downloads", flush=True)
    page.close()


if __name__ == "__main__":
    with sync_playwright() as engine, closing(chromium(engine)) as browser:
        for w in (390, 1280):
            check(browser, w)
