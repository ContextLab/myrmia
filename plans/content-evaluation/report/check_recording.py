"""Check the recordings in Chromium, using a throwaway notebook and model stub."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from tests.browser_runtime import chromium
from study import bodies, read


def verify(page, url, folder, screenshot, questions, *, handoff):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(7000)
    page.goto(url)
    expect(page.locator("#items a")).to_have_count(12)
    if screenshot:
        page.screenshot(path=screenshot)
    page.click('a[href="#call/1"]')
    clipped = 0
    for n, request, response in bodies(folder / "study"):
        if n > 1:
            page.locator(f'#recording a[href="#call/{n}"]').first.click()
        record = page.locator("#recording")
        expect(record).to_have_attribute("data-run", f"call-{n}")
        visible = record.locator("pre").all_text_contents()
        src = json.loads(request)["messages"][0]["content"]
        dst = json.loads(response)
        cut = dst["done_reason"] == "length"
        if cut:
            clipped += 1
        pos = visible.index(request.decode())
        assert visible[pos - 1 : pos + 3] == [
            src,
            request.decode(),
            dst["message"]["content"],
            response.decode(),
        ], n
        if cut:
            expect(record).to_contain_text("cut off")
        if handoff:
            expect(record).to_contain_text("discarded" if cut else "saved this answer")
            continue
        if n in (117, 340, 510, 558):
            expect(record.locator("a", has_text="Next change")).to_have_count(0)
        if n == 476:
            expect(record).to_contain_text("too long for the next reading")
        if n == 112:
            expect(record).to_contain_text("without publishing an answer")
    assert (n, clipped) == ((69, 21) if handoff else (666, 138))
    page.set_viewport_size(dict(width=360, height=760))
    cases = (folder.parent / "revision" if handoff else folder) / "cases"
    for path in sorted(cases.glob("*.json")):
        c = read(path)
        page.goto(url + "/#case/" + c["id"])
        expect(page.locator("#original")).to_have_attribute("data-case", c["id"])
        assert page.locator("#original pre").all_text_contents() == [
            c["request"],
            *[s[2] for s in c["sources"]],
        ]
        assert page.evaluate("document.body.scrollWidth<=innerWidth")
        if handoff:
            verify_findings(page, c, folder)
        page.click("#reviews")
        expect(page.locator("#answers details")).to_have_count(9 if handoff else 7)
    number, limit, name = (
        (1, 512, "ContentFindings") if handoff else (112, 1024, "RevisionUnavailable")
    )
    page.goto(url + f"/#call/{number}")
    page.wait_for_selector(f'[data-run="call-{number}"]')
    page.click("#here")
    page.fill("textarea", "What about this <step>?")
    page.click("button[name=note]")
    expect(page.locator("#threads")).to_contain_text("What about this <step>?")
    assert not questions
    page.fill("textarea", "Why did it fail?")
    page.click("button[name=question]")
    expect(page.locator("#threads")).to_contain_text("Simulated reply")
    assert len(questions) == 1 and all(
        x in questions[0] for x in [f'"num_predict": {limit}', "Why did it fail?", name]
    )
    page.click("#close")
    page.goto(url + "/#summary")
    page.reload()
    page.wait_for_selector("#items a")
    page.click("#notes")
    page.locator("#threads a").first.click()
    page.wait_for_selector(f'[data-run="call-{number}"]')
    assert not errors, errors


def run(server, *, handoff):
    cli = argparse.ArgumentParser()
    cli.add_argument("root", type=Path)
    cli.add_argument("--screenshot", type=Path)
    args = cli.parse_args()
    questions = []

    def fake(prompt, *_):
        questions.append(prompt)
        return dict(text="Simulated reply", finish="stop")

    with TemporaryDirectory() as temp, sync_playwright() as play:
        srv = server(args.root, 0, Path(temp), fake)
        Thread(target=srv.serve_forever, daemon=True).start()
        browser = chromium(play)
        try:
            verify(
                browser.new_page(),
                f"http://127.0.0.1:{srv.server_port}",
                args.root,
                args.screenshot,
                questions,
                handoff=handoff,
            )
        finally:
            browser.close()
            srv.shutdown()
            srv.server_close()


def verify_findings(page, c, folder):
    entries = page.locator("#observations details details")
    findings = read(folder / "details" / (c["id"] + ".json"))["items"]
    assert len(findings) == entries.count()
    originals = [s[2].encode() for s in c["sources"]] + [c["request"].encode()]
    expected = [
        [
            f["quote"],
            f["relation"],
            *(originals[r["ordinal"] - 1][r["start"] : r["end"]].decode() for r in f["matches"]),
        ]
        for f in findings
    ]
    for j in range(entries.count()):
        row = entries.nth(j)
        expected.remove(row.locator("pre").all_text_contents())
        assert row.locator("a").get_attribute("href").startswith("http://127.0.0.1:47876/#call/")
    assert not expected
    if c["id"] == "h2":
        match = page.locator("#later mark", has_text="MB_3186.tif")
        expect(match).to_have_count(1)
        match.locator("xpath=ancestor::details").first.locator("summary").first.click()
        match.locator("xpath=ancestor::details").last.locator("summary").first.click()
        expect(match).to_be_visible()
