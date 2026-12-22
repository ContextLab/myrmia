"""Offline replay against the two closed operator archives."""

import base64
from io import BytesIO
import json
import os
from pathlib import Path
import sys
from zipfile import ZipFile

from playwright.sync_api import sync_playwright
from benchmarks.ordinary_report import collect, public_record, load


def downloads(page, expected):
    buttons = page.locator("[data-file]").all()
    assert len(buttons) == len(expected)
    for b, (name, data) in zip(buttons, expected, strict=True):
        b.focus()
        page.wait_for_timeout(160)
        with page.expect_download() as save:
            page.keyboard.press("Enter")
        assert save.value.suggested_filename == name
        raw = save.value.path().read_bytes()
        if name.endswith(".zip"):
            with ZipFile(BytesIO(raw)) as z:
                assert {path: z.read(path) for path in z.namelist()} == data
        else:
            assert raw == base64.b64decode(data["data"])
        save.value.delete()


def inspect(page, folder, bundle):
    cells = bundle["cells"]
    guide = (folder / "index.html").as_uri()
    page.goto(guide)
    links = set()
    targets = set()
    for key, c in cells.items():
        page.select_option("#example", key)
        page.wait_for_function(
            "(k)=>document.querySelector('h1').textContent===k", arg=c["ordinary"]["title"]
        )
        assert page.text_content(".request") == c["entry"]["prompt"]
        commands = c["ordinary"]["commands"]
        assert list(map(json.loads, page.locator(".args").all_text_contents())) == [
            cmd["args"] for cmd in commands
        ]
        assert page.locator(".script").all_text_contents() == [
            cmd["script"] for cmd in commands if "script" in cmd
        ]
        event_number = 0
        trace = c["trace"]
        for n in range(len(c["calls"]) + 2):
            page.wait_for_function(
                "n=>document.querySelector('main select').value===String(n)", arg=n
            )
            page.evaluate("document.querySelectorAll('details').forEach(d=>d.open=true)")
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), (key, n)
            targets.add(f"index.html#{key}/walk/{n}")
            for href in page.locator("a[href]").evaluate_all(
                "as=>as.map(a=>a.getAttribute('href'))"
            ):
                before, anchor = href.split("#")
                assert anchor.startswith(key + "/")
                if "/step/" in anchor:
                    assert int(anchor.split("/")[-1]) == event_number
                    event_number += 1
                if "/call/" in anchor:
                    assert int(anchor.split("/")[-1]) == n - 1
                if any(part in anchor for part in ("/input/", "/output/")):
                    assert before == f"evidence.html?{key}={n}"
                links.add((before.split("?")[0] or "index.html") + "#" + anchor)
            if 0 < n <= len(c["calls"]):
                call = c["calls"][n - 1]
                assert call["receipt"]["model"] in page.text_content(".model")
                assert page.locator(".message").all_text_contents() == [
                    m["content"] for m in call["sent"]["payload"]["messages"]
                ]
                assert page.text_content(".reply") == call["receipt"]["content"]
                assert page.locator(".range").count() == len(call["ranges"])
                assert "No shared note written" in page.text_content("main")
                assert "shared notes" in page.text_content(".tools")
                assert ("outline" in page.text_content(".tools")) == bool(trace["files"])
                for f in trace["files"]:
                    source = base64.b64decode(c["inputs"][f["id"]]["data"]).decode()
                    matches = (
                        page.locator(".item")
                        .filter(has_text=f["path"])
                        .locator(".range")
                        .all_text_contents()
                    )
                    assert matches == [
                        f"Message {2 if n == 1 else 1} · original [0, {len(source.encode())})"
                    ]
                    assert json.dumps(source) in page.locator(".message").last.text_content()
                if n == 2 and len(c["calls"]) == 2:
                    assert "pending decision" in page.text_content("main")
                if n == 1:
                    assert json.loads(page.text_content(".proposal")) == json.loads(
                        call["receipt"]["content"]
                    )
                    for name, selector in [("draft", ".normalized"), ("assignment", ".assignment")]:
                        [fields] = [
                            e["data"]["fields"] for e in trace["events"] if e["kind"] == name
                        ]
                        assert json.loads(page.text_content(selector)) == fields
                    assert "Compare proposal" in page.text_content("main")
                if n == 3:
                    assert (
                        "NO VERDICT" in page.text_content("main")
                        and page.locator(".draft").count() == 1
                    )
            if n == len(c["calls"]) + 1:
                assert page.text_content(".outcome") == c["outcome"]["text"]
                if not c["calls"]:
                    assert "no allocation" in page.text_content("main")
            page.locator("#next").focus()
            page.keyboard.press("Enter")
        assert event_number == len(c["events"])
        page.wait_for_selector(".request")
        page.go_back()
        page.wait_for_selector(".outcome")
        page.go_forward()
        page.wait_for_selector(".request")
        page.reload()
        assert page.text_content(".request") == c["entry"]["prompt"]
        page.get_by_text("Full evidence", exact=True).focus()
        page.keyboard.press("Enter")
        page.wait_for_url("**/evidence.html#" + key + "/request")
        page.locator("#guide[href]").focus()
        page.keyboard.press("Enter")
        page.wait_for_url(guide + "#" + key + "/walk/0")
    page.goto((folder / "evidence.html").as_uri())
    page.wait_for_selector("#guide[href]")
    total = 0
    for key, c in cells.items():
        t = c["trace"]
        routes = dict(request=[], result=[], tasks=[], timeline=[], calls=[])
        routes["objects"] = [
            ("request.txt", c["request"]),
            (
                key + "-inputs.zip",
                {f["path"]: base64.b64decode(c["inputs"][f["id"]]["data"]) for f in t["files"]},
            ),
        ]
        routes["record"] = [
            (name.split("/")[-1], b) for name, b in c["ordinary"]["recovery"].items()
        ]
        for i, f in enumerate(t["files"]):
            routes["input/" + str(i)] = [(f["path"], c["inputs"][i])]
        for i, (name, data) in enumerate(c["outputs"].items()):
            routes["output/" + str(i)] = [(name.split("/")[-1], data)]
        for kind, items in [("step", c["events"]), ("call", c["calls"])]:
            for i in range(len(items)):
                routes[f"{kind}/{i}"] = []
        for route, expected in routes.items():
            full = key + "/" + route
            targets.add("evidence.html#" + full)
            state = page.evaluate(
                """route=>{
                show('#'+route);
                document.querySelectorAll('details').forEach(d=>d.open=true);
                const q=s=>[...document.querySelectorAll(s)].map(e=>e.textContent);
                return {links:[...document.links].map(a=>a.getAttribute('href')),event:q('.event'),messages:q('.sent'),
                 reply:q('.reply'),stdout:q('.stdout'),stderr:q('.stderr'),fits:document.documentElement.scrollWidth<=innerWidth}
            }""",
                full,
            )
            assert state["fits"], full
            dest = 0
            if route.startswith("call/"):
                dest = int(route[5:]) + 1
            elif route == "result":
                dest = len(c["calls"]) + 1
            elif route.startswith("step/"):
                dest = sum(
                    e["raw"].get("kind") == "send" for e in c["events"][: int(route[5:]) + 1]
                )
            assert f"index.html#{key}/walk/{dest}" in state["links"]
            for href in state["links"]:
                links.add(("evidence.html" if href.startswith("#") else "") + href)
            if route.startswith("step/"):
                assert json.loads(state["event"][0]) == c["events"][int(route[5:])]["raw"]
            if route.startswith("call/"):
                call = c["calls"][int(route[5:])]
                assert state["messages"] == [
                    m["content"] for m in call["sent"]["payload"]["messages"]
                ]
                assert state["reply"] == [call["receipt"]["content"]]
            if route == "request":
                for stream in ["stdout", "stderr"]:
                    assert state[stream] == [cmd[stream] for cmd in c["ordinary"]["commands"]]
                assert not page.locator("aside").first.is_visible()
                page.locator("#notes").focus()
                page.keyboard.press("Space")
                assert page.locator("aside").first.is_visible()
                page.keyboard.press("Space")
            downloads(page, expected)
            total += len(expected)
    assert not links - targets, links - targets
    print(len(targets), "views", len(links), "link targets", total, "downloads", flush=True)


def main(folder, directory):
    assert __debug__
    data = collect(directory)
    assert load(folder / "transcripts.json") == public_record(data)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ["CHROMIUM"])
        for width in (390, 1280):
            page = browser.new_page(offline=True, viewport=dict(width=width, height=875))
            page.set_default_timeout(5000)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on(
                "request", lambda r: errors.append(r.url[:50]) if r.url.startswith("http") else None
            )
            inspect(page, folder, data)
            assert not errors, errors
            page.close()
        browser.close()


if __name__ == "__main__":
    main(*(Path(arg).resolve() for arg in sys.argv[1:]))
