"""Exercise the private fixed report against its original recordings, entirely offline."""

import json
import os
from pathlib import Path
import sys
from zipfile import ZipFile

from playwright.sync_api import sync_playwright

from benchmarks.fixed_pair import ORDER, load, ROOT
from benchmarks.paired_recovery import rows


def inspect(page, report, series, stage):
    page.goto((report / "evidence.html").as_uri())
    assert (
        page.locator(".prompt").text_content()
        == (series / "tram/request.txt").read_bytes().decode()
    )
    assert not page.locator("aside").first.is_visible()
    page.keyboard.press("Tab")
    for _ in range(12):
        if page.locator("#notes").evaluate("e=>e===document.activeElement"):
            break
        page.keyboard.press("Tab")
    else:
        raise AssertionError("Could not reach notes")
    page.keyboard.press("Space")
    assert page.locator("aside").first.is_visible()
    page.keyboard.press("Space")
    page.locator("a[href='#tram/step/0']").first.focus()
    page.keyboard.press("Enter")
    page.wait_for_url("**#tram/step/0")
    page.locator("a[href='#tram/step/1']").first.focus()
    page.keyboard.press("Enter")
    page.wait_for_url("**#tram/step/1")
    page.go_back()
    page.wait_for_url("**#tram/step/0")
    page.reload()
    assert "limits" == page.locator("h1").inner_text()
    count = 0

    def downloads(paths):
        nonlocal count
        buttons = page.locator("[data-file]").all()
        assert len(buttons) == len(paths), (len(buttons), paths)
        for but, path in zip(buttons, paths, strict=True):
            # Pace multiple separate downloads as a person would.
            page.wait_for_timeout(160)
            with page.expect_download(timeout=5000) as d:
                but.focus()
                page.keyboard.press("Enter")
            if path.is_dir():
                with ZipFile(d.value.path()) as z:
                    files = {
                        f.relative_to(path).as_posix(): f.read_bytes()
                        for f in path.rglob("*")
                        if f.is_file()
                    }
                    assert sorted(z.namelist()) == sorted(files)
                    assert all(z.read(name) == raw for name, raw in files.items())
            else:
                assert d.value.path().read_bytes() == path.read_bytes(), path
            assert d.value.suggested_filename == but.get_attribute("data-file")
            d.value.delete()
            count += 1

    links = set()
    pages = set()

    def visit(route):
        pages.add(route)
        state = page.evaluate(
            """route=>{
            show('#'+route)
            document.querySelectorAll('details').forEach(d=>d.open=true)
            const q=s=>[...document.querySelectorAll(s)].map(e=>e.textContent)
            const byTitle=prefix=>[...document.querySelectorAll("details")].filter(d=>d.querySelector("summary").textContent.startsWith(prefix)).flatMap(d=>[...d.querySelectorAll("a")].map(a=>a.hash))
            return {earlier:byTitle("Earlier replies present"),later:byTitle("Later payloads containing"),reads:byTitle("Earlier workspace reads"),consumers:byTitle("Subsequent messages containing"),links:[...document.links].map(a=>a.getAttribute('href')),
             width:document.documentElement.scrollWidth, expected:innerWidth,
             prompt:q('.prompt'),messages:q('.sent'),caller:q('.caller'),receipt:q('.reply'),
             version:q('.version'),tools:q('.tool'),before:q('.old-event'),raw:q('pre.event')}
        }""",
            route,
        )
        assert state["width"] <= state["expected"], (route, state["width"])
        assert state["links"][:2] == ["#" + case + "/request", "#" + case + "/result"]
        links.update(state["links"])
        return state

    for case in ORDER:
        folder = series / case
        t = load(folder / "initial/trace.json")
        out = load(folder / "outcome.json")
        expected = [out.get("text", out.get("message"))]

        def view(name):
            return visit(case + "/" + name)

        front = view("request")
        assert front["prompt"] == [(folder / "request.txt").read_bytes().decode()]
        assert front["caller"] == view("result")["caller"] == expected
        view("request")
        downloads([folder / "request.txt", folder / "initial/trace.json"])
        view("objects")
        downloads([folder / "request.txt", folder / "input"])
        for route in ("timeline", "calls", "tasks", "record"):
            view(route)
        downloads([folder / "initial/trace.json"])
        for n, f in enumerate(t["files"]):
            view(f"input/{n}")
            files = [folder / "input" / f["path"]]
            if "view" in f:
                files.append(folder / "closed/submissions" / t["id"] / f"{n}.view")
            downloads(files)
        for n, path in enumerate(sorted(load(folder / "initial/files.json"))):
            info = view(f"output/{n}")
            target = folder / "initial/files" / path
            assert info["version"] == [target.read_bytes().decode()]
            downloads([target])
        events = sorted(t["events"] + t["run_events"], key=lambda e: e["ts"])
        for n, e in enumerate(events):
            step = view(f"step/{n}")
            [shown] = step["raw"]

            def linked(kind):
                return {
                    int(h.split("/")[-1]) for h in step["links"] if h.startswith(f"#{case}/{kind}/")
                }

            if e.get("type") == "check":
                info = json.loads(e["detail"])
                assert sorted(load(folder / "initial/files.json")).index(info["check"]) in linked(
                    "output"
                )
                assert linked("call") == {
                    j
                    for j, s in enumerate(rows(t, "send"))
                    if s["role"].get("attempt") == info["attempt"] + "-review"
                } | {
                    max(
                        j
                        for j, s in enumerate(rows(t, "send"))
                        if s["role"].get("attempt") == info["attempt"]
                    )
                }
            if e.get("kind") == "allowance":
                i = next(
                    i
                    for i, s in enumerate(rows(t, "send"))
                    if s["call"]
                    == next(v["data"]["call"] for v in events[n + 1 :] if v.get("kind") == "send")
                )
                assert linked("call") == {i}
            assert json.loads(shown) == e, (n, e["id"])
        calls = []
        for n, s in enumerate(rows(t, "send")):
            info = view(f"call/{n}")
            for j, earlier in enumerate(calls):
                if any(earlier["receipt"][0] in content for content in info["messages"]):
                    assert f"#{case}/call/{j}" in info["earlier"]
                    assert f"#{case}/call/{n}" in earlier["later"]
                if earlier["tools"]:
                    assert f"#{case}/call/{j}" in info["reads"]
                    assert f"#{case}/call/{n}" in earlier["consumers"]
                    chunk = json.loads(earlier["tools"][0])["text"]
                    encoded = json.dumps(chunk, ensure_ascii=False)
                    assert any(encoded in message for message in info["messages"])
            calls.append(info)
            if case == "tram" and n in (0, 3):
                assert f"#tram/call/{3 - n}" in info["links"]
            assert info["messages"] == [m["content"] for m in s["payload"]["messages"]]
            [r] = [v for v in rows(t, "receive") if v["call"] == s["call"]]
            assert info["receipt"] == [r["content"]]
            assert list(map(json.loads, info["tools"])) == [
                w["result"] for w in rows(t, "workspace") if w["command"] == r["content"]
            ]
        old = view("before")
        files = [folder / "request.txt"]
        if case == "tram":
            folder0 = stage / "observations/10-tram-client-fixed"
            [base] = folder0.glob("state-run-*.json")
            s = load(base)
            assert list(map(json.loads, old["before"])) == s["events"]
            root = folder0 / "state/runs" / s["run"]["id"]
            files += sorted(
                path
                for path in root.rglob("*")
                if path.is_file()
                and path.relative_to(root).parts[0] in {"checks", "blockers", "versions"}
            )
            files.append(base)
        downloads(files)
        assert (report / (case + ".html")).read_bytes() == (
            ROOT / "plans/stage-1" / (case + ".html")
        ).read_bytes()
    guides = {
        f"{case}/walk/{i}"
        for case in ORDER
        for i in range(2 + len(rows(load(series / case / "settled.json"), "send")))
    }
    for href in links:
        if href.startswith("index.html#"):
            assert href.split("#")[1] in guides, href
        elif href.startswith("#"):
            assert href[1:] in pages, href
        else:
            path, anchor = href.split("#")
            assert 'id="' + anchor + '"' in (report / path).read_text(), href
    print(len(pages), "views", len(links), "targets", count, "downloads", flush=True)


def main(report, series, stage):
    assert __debug__
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ["CHROMIUM"])
        for width in [1280, 390]:
            ctx = browser.new_context(offline=True, viewport=dict(width=width, height=875))
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on(
                "request", lambda r: errors.append(r.url[:60]) if r.url.startswith("http") else None
            )
            inspect(page, report, series, stage)
            assert not errors, errors
            ctx.close()
        browser.close()


if __name__ == "__main__":
    main(*(Path(arg).resolve() for arg in sys.argv[1:]))
