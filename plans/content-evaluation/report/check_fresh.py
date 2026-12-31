"""Verify every received and sent message, original, answer and feedback route in Chromium."""

import json
import re
from playwright.sync_api import expect
from check_recording import feedback_check, run
from fresh import server
from study import bodies, read


def verify(page, url, folder, screenshot, questions, **_):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(15000)
    page.goto(url)
    expect(page.locator("#items a")).to_have_count(20)
    if screenshot:
        page.screenshot(path=screenshot)
    page.locator("#items a").first.click()
    done = read(folder / "study/done.json")
    previous = None
    ranges = 0
    for n, request, response in bodies(folder / "study"):
        if n > 1:
            page.locator(f'#recording a[href="#call/{n}"]').first.click()
        record = page.locator("#recording")
        expect(record).to_have_attribute("data-run", f"call-{n}")
        current = page.locator("#original").get_attribute("data-case")
        if current != previous:
            item = read(folder / "cases" / (current + ".json"))
            originals = [entry[2].encode() for entry in item["sources"]] + [
                item["request"].encode()
            ]
            previous = current
        labels = record.locator(".label + pre").evaluate_all(
            "(nodes) => nodes.map(n => [n.previousElementSibling.textContent,n.textContent])"
        )
        for header, excerpt in labels:
            match = re.fullmatch(r"(\d+) · .* · bytes (\d+)–(\d+)", header, re.S)
            if match:
                ordinal, lo, hi = map(int, match.groups())
                assert 1 <= ordinal <= len(originals) and 0 <= lo <= hi < len(
                    originals[ordinal - 1]
                )
                assert originals[ordinal - 1][lo : hi + 1] == excerpt.encode()
                ranges += 1
        visible = record.locator("pre").all_text_contents()
        sent, reply = json.loads(request), json.loads(response)
        if n == 1:
            limit = sent["options"]["num_predict"]
        position = visible.index(request.decode())
        assert visible[position - 1 : position + 3] == [
            sent["messages"][0]["content"],
            request.decode(),
            reply["message"]["content"],
            response.decode(),
        ], n
        expect(record.locator("b").first).to_have_text(reply["model"])
        expect(record).to_contain_text("What changed")
        assert "undefined" not in record.locator("h1").inner_text()
        if record.locator("h1").inner_text().endswith(" answer") and reply["done_reason"] == "stop":
            text = reply["message"]["content"]
            if text.strip():
                expect(record).to_contain_text(f"Myrmia saved {len(text.strip().encode()):,} bytes")
                if text != text.strip():
                    expect(record).to_contain_text("removed outer whitespace")
        if reply["done_reason"] == "length":
            expect(record).to_contain_text("cut off")
    assert n == done["count"] and ranges > 0
    page.set_viewport_size(dict(width=360, height=780))
    for path in sorted((folder / "cases").glob("*.json")):
        c = read(path)
        tag = c["id"]
        page.goto(url + "/#case/" + tag)
        expect(page.locator("#original")).to_have_attribute("data-case", tag)
        assert page.locator("#original pre").all_text_contents() == [
            c["request"],
            *[s[2] for s in c["sources"]],
        ]
        page.click("#reviews")
        for m in "UVWBO":
            entry = page.locator("#answers details").filter(
                has=page.locator("summary").filter(has_text=f"· {m} ·")
            )
            expect(entry).to_have_count(1)
            reply = done["results"][tag + "-" + m]
            if reply is None:
                expect(entry).to_contain_text("No completed answer.")
            else:
                assert entry.locator("pre").all_text_contents() == [reply]
        assert page.evaluate("document.body.scrollWidth<=innerWidth")
    feedback_check(page, url, questions, 1, limit, "ContentNavigator")
    assert all(
        field in questions[0]
        for field in ("following_records", "next_call", "content_reader._call")
    )
    assert not errors, errors
    print(
        f"Verified {n} calls, {ranges} byte ranges, 20 originals, 100 answers, mobile layout and feedback."
    )


if __name__ == "__main__":
    run(server, handoff=False, verify_recording=verify)
