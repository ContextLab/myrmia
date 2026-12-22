"""Check the guided UI against original files, both event streams and the evidence viewer."""

import json
import os
import re
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from benchmarks.step_view import render
from tests.test_step_view import stopped_example

from playwright.sync_api import sync_playwright

from benchmarks.fixed_pair import load
from benchmarks.paired_recovery import rows


def inspect(page, report, series):
    index = (report / "index.html").as_uri()
    page.goto(index)
    for case in ("tram", "figure"):
        folder = series / case
        trace = load(folder / "initial/trace.json")
        result = load(folder / "outcome.json")
        sends = rows(trace, "send")
        events = sorted(trace["events"] + trace["run_events"], key=lambda e: e["ts"])
        files = sorted(load(folder / "initial/files.json"))
        sources = {
            f["path"]: (
                folder / "closed/submissions" / trace["id"] / f"{f['id']}.view"
                if "view" in f
                else folder / "input" / f["path"]
            )
            for f in trace["files"]
        }
        tools = {e["command"]: e["result"] for e in rows(trace, "workspace")}
        prefix = "#" + case + "/walk/"
        if case == "figure":
            page.select_option("#example", case)
        page.wait_for_selector(".request")
        assert page.text_content(".request") == (folder / "request.txt").read_bytes().decode()
        seen = []
        outputs = []
        for i in range(len(sends) + 2):
            page.wait_for_function(
                "n=>document.querySelector('main select').value===String(n)", arg=i
            )
            if i:
                assert page.get_attribute("#previous", "href") == prefix + str(i - 1)
            next_step = (i + 1) % (len(sends) + 2)
            assert page.get_attribute("#next", "href") == prefix + str(next_step)
            page.locator("#next").scroll_into_view_if_needed()
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            if page.locator("main button").count():
                page.click("main button")
                assert page.get_attribute("main button", "aria-expanded") == "true"
            state = page.evaluate("""()=>{
                document.querySelectorAll('details').forEach(d=>d.open=true)
                const q=s=>[...document.querySelectorAll(s)].map(e=>e.textContent)
                return {messages:q('.message'), ranges:[...document.querySelectorAll(".range")].map(e=>[e.closest(".item").querySelector("a").textContent,e.textContent]), tools:q('.tool'), rows:q('.row'),
                anchors:[...document.links].map(a=>[a.getAttribute('href'),a.textContent]),
                fits:document.documentElement.scrollWidth<=innerWidth}
            }""")
            assert state["fits"], (case, i)
            for href, text in state["anchors"]:
                if href.startswith(prefix):
                    assert 0 <= int(href.split("/")[-1]) <= len(sends) + 1
                    continue
                if "/input/" in href or "/output/" in href:
                    assert href.startswith(f"evidence.html?{case}={i}#{case}/")
                else:
                    assert href.startswith(f"evidence.html#{case}/")
                route = href.split("/", 1)[1]
                if route.startswith("step/"):
                    j = int(route[5:])
                    assert text.endswith(events[j].get("kind") or events[j]["type"])
                    seen.append(j)
                elif route.startswith("output/"):
                    if text.endswith(" version"):
                        j = int(text.split()[1])
                        assert j < i
                        saved = (
                            (folder / "initial/files" / files[int(route[7:])]).read_bytes().decode()
                        )
                        assert saved == rows(trace, "receive")[j - 1]["content"]
                        continue
                    assert files[int(route[7:])] == text
                    outputs.append(text)
                elif route.startswith("input/"):
                    assert trace["files"][int(route[6:])]["path"] == text
                elif route.startswith("call/"):
                    assert int(route[5:]) == i - 1
                else:
                    assert route in ("result", "before", "request")
            if 0 < i <= len(sends):
                sent = sends[i - 1]
                [receipt] = [r for r in rows(trace, "receive") if r["call"] == sent["call"]]
                assert receipt["model"] == sent["payload"]["model"] and receipt[
                    "model"
                ] in page.inner_text(".model")
                assert sent["role"]["kind"] in page.inner_text(".role")
                assert state["messages"] == [m["content"] for m in sent["payload"]["messages"]]
                for path, label in state["ranges"]:
                    message, start, end = map(int, re.findall(r"\d+", label))
                    source = sources[path].read_bytes()[start:end].decode()
                    assert len(source.encode()) == end - start > 0
                    body = state["messages"][message - 1]
                    if "literal" in label:
                        assert source in body
                    else:
                        assert any(
                            json.dumps(source, ensure_ascii=ascii_only) in body
                            for ascii_only in (True, False)
                        ), (path, label)
                assert page.text_content(".reply") == receipt["content"]
                assert page.locator(".reply").is_visible()
                assert page.locator(".message").first.is_visible()
                assert [json.loads(x) for x in state["tools"]] == (
                    [tools[receipt["content"]]] if receipt["content"] in tools else []
                )
                actions = " ".join(state["rows"])
                for label in (
                    "Shared storage",
                    "Other nodes",
                    "Artifacts & records",
                    "Myrmia’s action",
                    "Call budget",
                ):
                    assert label in actions
                assert f"{i} of 16 used overall" in actions
                assert f"{sent['balance'].get('held', 0)} reserved" in actions
                expected = [0, 1, 1, 2][i - 1] if case == "tram" else int(i == 16)
                assert page.locator(".draft").count() == expected
                if sent["role"]["kind"] == "verify":
                    assert "Current answer" in page.text_content("main")
                if case == "tram" and i == 4:
                    assert "Earlier draft in review history" in page.text_content("main")
                if case == "tram":
                    assert [
                        "Saved a private draft",
                        "recorded FAIL",
                        "Saved a private draft",
                        "NO VERDICT",
                    ][i - 1] in actions
                    assert len(state["ranges"]) == 4
                else:
                    assert len(state["ranges"]) == (0 if i == 1 else 14 + min(13, i - 2))
                    if i == 1:
                        assert "No list operation" in actions
                    if 2 <= i <= 14:
                        assert "Text requestable by ID" in page.text_content("main")
                        assert "Binary contents unavailable" in page.text_content("main")
                        assert "Name available via list" in page.text_content("main")
                    if i == 15:
                        assert "without another request" in page.text_content(".tools")
                    if i == 16:
                        assert "Published response.txt" in actions
            if i == len(sends) + 1:
                assert page.text_content(".outcome") == result.get("message", result.get("text"))
            page.locator("#next").focus()
            page.keyboard.press("Enter")
        page.wait_for_selector(".request")
        assert seen == list(range(len(events))) and sorted(outputs) == files
        page.keyboard.press("ArrowRight")
        page.wait_for_url(index + prefix + "1")
        page.wait_for_selector(".reply")
        page.keyboard.press("ArrowLeft")
        page.wait_for_url(index + prefix + "0")
        page.go_back()
        page.wait_for_url(index + prefix + "1")
        page.wait_for_selector(".reply")
        page.reload()
        assert page.text_content(".reply") == rows(trace, "receive")[0]["content"]
        page.goto(index + f"#{case}/call/0")
        page.wait_for_url("**/evidence.html#" + case + "/call/0")
        page.click("#guide")
        page.wait_for_url(index + prefix + "1")
        page.wait_for_selector(".reply")
        page.select_option("main select", "3")
        page.wait_for_url(index + prefix + "3")
        page.get_by_text("Supplied files in prompt", exact=False).first.click()
        page.locator('a[href*="/input/"]').first.click()
        page.click("#guide")
        page.wait_for_url(index + prefix + "3")
        print(
            case,
            len(sends),
            "calls",
            len(events),
            "events",
            len(outputs),
            "saved paths",
            flush=True,
        )


def main(report, series):
    assert __debug__
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ["CHROMIUM"])
        for width in (390, 1280):
            page = browser.new_page(offline=True, viewport=dict(width=width, height=875))
            page.set_default_timeout(4000)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on(
                "request", lambda r: errors.append(r.url[:50]) if r.url.startswith("http") else None
            )
            inspect(page, report, series)
            with TemporaryDirectory() as tmp:
                for sent in (False, True):
                    fixture = stopped_example(sent)
                    file = Path(tmp) / f"control-{sent}.html"
                    file.write_text(render(dict(control=fixture)))
                    page.goto(file.as_uri())
                    assert page.text_content(".request") == fixture["prompt"]
                    assert not page.locator("b").count()
                    page.click("#next")
                    if sent:
                        assert "No reply" in page.text_content(".reply")
                        page.click("#next")
                    assert page.text_content(".outcome") == fixture["outcome"]["message"]
                    assert not page.locator(".model").count()
            assert not errors, errors
            page.close()
        browser.close()


if __name__ == "__main__":
    main(*(Path(arg).resolve() for arg in sys.argv[1:]))
