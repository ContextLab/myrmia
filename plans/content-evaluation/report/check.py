"""Check the real local recordings with Chromium. Only the notes test uses a stub."""

import argparse
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright
from tests.browser_runtime import chromium

import study


def recordings(root):
    for row in study.rows(root / "study/physical.jsonl"):
        if row["event"] == "send":
            sent = b64decode(row["info"]["data"])
        elif row["event"] == "receive":
            yield sent, b64decode(row["value"]["data"])


def check(root, base, page, questions, screenshot):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(6000)
    page.goto(base)
    expect(page.locator("#items > a")).to_have_count(52)
    if screenshot:
        page.screenshot(path=screenshot)
    for name, size in [("Gain", 4), ("Loss", 10), ("Whole only", 11), ("all", 52)]:
        page.select_option("#filter", value=name)
        expect(page.locator("#items > a")).to_have_count(size)
    calls = json.load(urlopen(base + "/runs"))
    original = study.read(root / "cases.json")
    page.click('a[href="#call/1"]')
    for num, (item, (sent, received)) in enumerate(zip(calls, recordings(root), strict=True), 1):
        if num > 1:
            page.click(f'#recording a[href="#call/{num}"]')
        first = item["uses"][0]
        target = f"call-{num}-at-{first['case']}-{first['arm']}"
        expect(page.locator("#recording")).to_have_attribute("data-run", target)
        message = json.loads(sent)["messages"][0]["content"]
        returned = json.loads(received)["message"]["content"]
        actual = page.evaluate("""() => {
            const read = sel => document.querySelector(sel).textContent;
            const exact = Array.from(document.querySelectorAll('#recording details')).filter(x=>/^(Exact user|Request body|Response body)/.test(x.querySelector('summary').textContent));
            return [read('.panel details pre'),read('#recording > pre'), ...exact.map(x=>x.querySelector('pre').textContent), ...exact.slice(1).map(x=>x.querySelector('small').textContent)]
        }""")
        assert actual == [
            original[first["case"] - 1]["text"],
            returned,
            message,
            sent.decode(),
            received.decode(),
            *["SHA-256 " + sha256(body).hexdigest() for body in (sent, received)],
        ], num
        assert page.locator("#error").text_content() == ""
    assert num == 204
    page.set_viewport_size(dict(width=375, height=750))
    for i, c in enumerate(original, 1):
        page.goto(f"{base}/#case/{i}/choices")
        expect(page.locator(".question")).to_have_text(c["question"])
        page.wait_for_selector(f'[data-run$="-at-{i}-choices"]', state="attached")
        assert page.locator("ol li").all_text_contents() == c["options"]
        assert page.locator(".grid a").count() == 4
        assert page.evaluate("document.body.scrollWidth<=innerWidth"), i
        if i == 7:
            page.get_by_text("Compare excerpts", exact=False).click()
            assert page.locator("ins").count() and page.locator("mark").count()
            page.get_by_text("How two reviewers", exact=False).click()
            expect(page.get_by_text("Reader 1 · C")).to_be_visible()
    page.goto(f"{base}/#case/42/none")
    page.wait_for_selector('[data-run="call-83-at-42-none"]')
    page.click("#here")
    page.fill("textarea", "Some <i>feedback</i>")
    page.click("button[name=note]")
    expect(page.locator("#threads")).to_contain_text("Some <i>feedback</i>")
    assert not questions
    page.fill("textarea", "Which evidence could the writer see?")
    page.click("button[name=question]")
    expect(page.locator("#threads")).to_contain_text("Only a test.")
    assert len(questions) == 1 and "Which evidence" in questions[0]
    assert "call-83-at-42-none" == json.load(urlopen(base + "/feedback"))[0]["run"]
    page.click("#close")
    page.goto(base + "/#summary")
    page.reload()
    page.wait_for_selector("#items")
    page.click("#notes")
    page.locator("#threads a").first.click()
    page.wait_for_selector('[data-run="call-83-at-42-none"]')
    assert page.url.endswith("#case/42/none")
    assert not errors, errors


def main(root, screenshot):
    questions = []

    def fake(prompt, limit, window):
        questions.append(prompt)
        return dict(text="Only a test.", finish="stop")

    with TemporaryDirectory() as temp, sync_playwright() as play:
        server = study.server(root, 0, Path(temp), fake)
        Thread(target=server.serve_forever, daemon=True).start()
        browser = chromium(play)
        try:
            check(
                root,
                f"http://127.0.0.1:{server.server_port}",
                browser.new_page(),
                questions,
                screenshot,
            )
        finally:
            browser.close()
            server.shutdown()
            server.server_close()
    print(
        "Verified 204 requests and replies, 52 questions, shared calls, one note and one simulated explanation."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--screenshot", type=Path)
    args = parser.parse_args()
    main(args.folder, args.screenshot)
