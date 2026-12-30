"""Walk every recorded call and original input. No model calls or real feedback."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from tests.browser_runtime import chromium
from study import bodies, read
from writing import server


def verify(page, url, folder, screenshot, questions):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(5000)
    page.goto(url)
    expect(page.locator("#items a")).to_have_count(32)
    if screenshot:
        page.screenshot(path=screenshot)
    page.click('a[href="#call/1"]')
    clipped = 0
    for n, request, reply in bodies(folder / "study"):
        if n > 1:
            page.click(f'#recording a[href="#call/{n}"]')
        expect(page.locator("#recording")).to_have_attribute("data-run", f"call-{n}")
        prompt = json.loads(request)["messages"][0]["content"]
        response = json.loads(reply)
        record = page.locator("#recording")
        assert record.locator("pre").all_text_contents() == [
            prompt,
            request.decode(),
            response["message"]["content"],
            reply.decode(),
        ], n
        if response["done_reason"] == "length":
            clipped += 1
            expect(record).to_contain_text("cut off")
    assert n == 82 and clipped == 9
    page.set_viewport_size(dict(width=360, height=760))
    for row in read(folder / "inputs.json"):
        tag = row["id"]
        page.goto(url + "/#case/" + tag)
        page.wait_for_selector(f"[href$='relate-{tag}/1/oz/answers']")
        actual = read(folder.parent / "parity" / "cases" / (tag + ".json"))
        sources = [s[-1] for s in actual["sources"]]
        expect(page.locator("#recording h1")).to_have_text("Plan the readings")
        assert page.locator("section.panel").first.locator("pre").all_text_contents() == [
            actual["request"],
            *([row["goal"]] if row["goal"] != actual["request"] else []),
            *sources,
            row["originals"],
        ], tag
        assert page.evaluate("document.body.scrollWidth<=innerWidth"), tag
        assert page.locator("#answers details").count() == (7 if tag in ("h8", "c8", "b3") else 5)
        blind = json.loads((folder / "blind" / (tag + "-1.json")).read_bytes())
        assert json.loads(page.locator("#answers pre").first.text_content()) == blind["reference"]
    page.goto(url + "/#call/29")
    page.wait_for_selector('[data-run="call-29"]')
    page.click("#here")
    page.fill("textarea", "Plan question <b>note</b>")
    page.click("button[name=note]")
    expect(page.locator("#threads")).to_contain_text("Plan question <b>note</b>")
    assert not questions
    page.fill("textarea", "What was sent?")
    page.click("button[name=question]")
    expect(page.locator("#threads")).to_contain_text("Test explanation")
    assert len(questions) == 1 and "What was sent?" in questions[0] and "writer" in questions[0]
    for setting in ('"seed": 7', '"num_predict": 256', '"think": false', '"temperature": 0'):
        assert setting in questions[0], setting
    page.fill("textarea", "Simulate unavailability")
    page.click("button[name=question]")
    expect(page.locator("#threads")).to_contain_text("Local question status")
    expect(page.locator("#threads b", has_text="New Qwen explanation")).to_have_count(1)
    page.click("#close")
    page.goto(url + "/#summary")
    page.reload()
    page.wait_for_selector("#items a")
    page.click("#notes")
    page.locator("#threads a").first.click()
    page.wait_for_selector('[data-run="call-29"]')
    assert not errors, errors


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("root", type=Path)
    cli.add_argument("--screenshot", type=Path)
    args = cli.parse_args()
    questions = []

    def fake(prompt, *args):
        questions.append(prompt)
        if len(questions) > 1:
            raise ValueError("Simulated failure")
        return dict(text="Test explanation", finish="stop")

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
            )
        finally:
            browser.close()
            srv.shutdown()
            srv.server_close()
    print("Verified 82 calls, 9 clips, 32 originals, mobile layout and simulated feedback.")


if __name__ == "__main__":
    main()
