from playwright.sync_api import sync_playwright
import os
import sys
import re
import json
from pathlib import Path

url, where, width = sys.argv[1:]
out = Path(where)
out.mkdir()
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ["CHROMIUM"])
    page = b.new_page(viewport={"width": int(width), "height": 850}, accept_downloads=True)
    page.set_default_timeout(15000)

    def save(name):
        (out / (name + ".txt")).write_text(page.locator("body").inner_text())
        page.screenshot(path=out / (name + ".png"), full_page=True)

    def key(loc, reverse=False):
        loc.wait_for()
        for _ in range(
            20 + page.locator("button, summary, a, input, select, textarea, [tabindex]").count() * 2
        ):
            if loc.evaluate("(el) => el === document.activeElement"):
                break
            page.keyboard.press("Shift+Tab" if reverse else "Tab")
        else:
            raise RuntimeError("Not keyboard reachable: " + loc.inner_text())
        page.keyboard.press("Enter")

    index = []

    def download(loc):
        label = loc.inner_text()
        folder = out / str(len(index))
        folder.mkdir()

        with page.expect_download() as f:
            key(loc)
        name = f.value.suggested_filename
        print("download", name)
        assert name == Path(name).name and not (folder / name).exists()
        f.value.save_as(folder / name)
        import hashlib

        index.append(
            dict(
                label=label,
                folder=folder.name,
                filename=name,
                sha256=hashlib.sha256((folder / name).read_bytes()).hexdigest(),
            )
        )
        (out / "index.json").write_text(json.dumps(index, indent=2))

    try:
        page.goto(url + "/#board")
        runs = page.get_by_role("button", name=re.compile("^Runs( |$)")).first
        runs.wait_for()
        save("initial")
        key(runs)
        key(page.get_by_role("button", name="Inspect submissions and drafts"))
        trace = page.get_by_role("button", name="Download private trace")
        trace.wait_for()
        save("submission")
        download(trace)
        for pub in page.locator("summary:visible").filter(has_text="Current publication ·").all():
            key(pub, True)
            for link in pub.locator("..").get_by_role("link").all():
                print(link.inner_text())
                download(link)
        save("current")
        original = json.loads(Path("captures/first/trace.json").read_text())
        if not original["result_manifest"]["publication"]:
            assert (
                len(index) == 1
                and not page.locator("summary:visible")
                .filter(has_text="Current publication ·")
                .count()
            )
        # Drop one live notifications connection, then allow the browser to reconnect.
        page.route("**/api/stream", lambda route: route.abort("internetdisconnected"), times=1)
        page.goto(url + "/#board")
        page.reload()
        page.get_by_text("Reconnecting…", exact=True).wait_for()
        save("disconnected")
        page.get_by_text("Local controller", exact=True).wait_for()
        save("reconnected")
        if not trace.is_visible():
            key(runs)
            key(page.get_by_role("button", name="Inspect submissions and drafts"))
        trace.wait_for()
        download(trace)
        page.close()
        page = b.new_page(viewport={"width": int(width), "height": 850}, accept_downloads=True)
        page.set_default_timeout(15000)
        page.goto(url + "/#board")
        key(page.get_by_role("button", name=re.compile("^Runs( |$)")).first)
        key(page.get_by_role("button", name="Inspect submissions and drafts"))
        download(page.get_by_role("button", name="Download private trace"))
        save("fresh")
    except Exception:
        save("error")
        print((out / "error.txt").read_text()[:800])
        raise
    finally:
        b.close()
