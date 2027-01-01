"""Check every displayed call against the physical log in Chromium."""

import json
from playwright.sync_api import expect
from check_recording import feedback_check, run
from recheck import server
from study import bodies, read


def verify(page, url, folder, screenshot, questions, **_):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(6000)
    page.goto(url)
    expect(page.locator("#items a")).to_have_count(40)
    if screenshot:
        page.screenshot(path=screenshot)
    page.click('#main a[href="#call/1"]')
    count = 0
    for n, raw, answer in bodies(folder / "study"):
        step = page.locator("#recording")
        expect(step).to_have_attribute("data-run", "call-" + str(n))
        prompt = json.loads(raw)["messages"][0]["content"]
        reply = json.loads(answer)
        visible = step.locator("pre").all_text_contents()
        assert visible[:4] == [
            prompt,
            raw.decode(),
            reply["message"]["content"],
            answer.decode(),
        ], n
        refs = json.loads(visible[-1])
        count += len(refs["ranges"])
        if n == 55:
            page.locator("#start").click()
            expect(page.locator("#original pre").first).to_be_visible()
            original = read(folder.parent / "fresh" / "cases/h1.json")
            assert page.locator("#original pre").all_text_contents() == [original["request"]] + [
                s[-1] for s in original["sources"]
            ]
            expect(page.locator("aside.review")).to_contain_text("scraper")
        if n < 499:
            step.locator(f'a[href="#call/{n + 1}"]').first.click()
    assert n == 499
    page.select_option("#jump", "498")
    expect(page.locator("aside.review")).to_contain_text("Inez")
    page.set_viewport_size({"width": 390, "height": 820})
    for path in ("#summary", "#call/161", "#call/498"):
        page.goto(url + "/" + path)
        page.wait_for_selector("#items" if path == "#summary" else f'[data-run="call-{path[6:]}"]')
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    feedback_check(page, url, questions, 55, 512, "verify_reply")
    assert not errors, errors
    print("Verified 499 calls,", count, "ranges, request and sources, mobile and feedback")


if __name__ == "__main__":
    run(server, handoff=False, verify_recording=verify)
