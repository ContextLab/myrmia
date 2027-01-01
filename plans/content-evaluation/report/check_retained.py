"""Compare every page with raw requests, original byte sets and locked votes."""

import json
from playwright.sync_api import expect

from check_recording import feedback_check, run
from retained import server
from study import bodies, read, rows


def positions(ranges):
    return {(r["ordinal"], i) for r in ranges for i in range(r["start"], r["end"])}


def verify(page, url, folder, screenshot, questions, **_):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(7000)
    page.goto(url)
    expect(page.locator("#items a")).to_have_count(40)
    if screenshot:
        page.screenshot(path=screenshot)
    page.click('#main a[href="#call/1"]')
    seen = set()
    count = 0
    ranges = 0
    inspected = read(folder / "inspected.json")
    order = read(folder / "order.json")
    votes = read(folder / "locked.json")
    for (n, raw, answer), e in zip(
        bodies(folder / "study"), rows(folder / "study/events.jsonl"), strict=True
    ):
        step = page.locator("#recording")
        expect(step).to_have_attribute("data-run", "call-" + str(n))
        assert step.locator("#prompt").text_content() == json.loads(raw)["messages"][0]["content"]
        assert step.locator("#response").text_content() == json.loads(answer)["message"]["content"]
        details = step.locator("details > pre").all_text_contents()
        assert details[-2:] == [raw.decode(), answer.decode()]
        refs = json.loads(details[1])
        assert refs["ranges"] == e["ranges"]
        ranges += len(refs["ranges"])
        case, m = e["run"].split("-")
        parent = "B" if m in "AD" else "O"
        tag = case + "-" + parent
        writer = read(folder.parent / "reopen/audited" / (tag + ".json"))["writer"]
        expect(step.locator("#earlier")).to_have_attribute(
            "href", f"http://127.0.0.1:47880/#call/{writer}"
        )
        if tag not in seen:
            seen.add(tag)
            page.click("#start")
            expect(page.locator("#original pre").first).to_be_visible()
            src = read(folder.parent / "fresh/cases" / (case + ".json"))
            texts = [s[-1] for s in src["sources"]]
            originals = page.locator("#original pre").all_text_contents()
            for j, (displayed, expected_text) in enumerate(
                zip(originals, [src["request"], *texts], strict=True)
            ):
                assert displayed == expected_text, (
                    tag,
                    j,
                    len(displayed),
                    len(expected_text),
                    displayed[:35],
                    expected_text[:35],
                )
            p = read(folder.parent / "keepclues/first" / (tag + ".json"))
            expected = positions(p["3008"]["ranges"]) - positions(
                p["original"]["ranges"] + p["shared"]
            )
            actual = set()
            additions = step.locator("#extra mark").all_text_contents()
            labels = step.locator("#extra small").all_text_contents()
            for title, text in zip(labels, additions, strict=True):
                i = int(title.split()[1])
                a, b = map(int, title.split()[4].rstrip(",").split("–"))
                assert (texts + [src["request"]])[i - 1].encode()[a:b].decode() == text
                actual.update((i, j) for j in range(a, b))
            assert expected == actual
            count += len(additions)
            if tag in inspected:
                assert inspected[tag]["caveat"] in step.locator("#trace").text_content()
            step.locator("#compare summary").click()
            shown = step.locator("#compare").text_content()
            all_answers = []
            for letter in "BAD" if parent == "B" else "OCE":
                for suffix in "12":
                    k = case + "-" + suffix
                    label = order[k][letter]
                    assert votes[k]["answers"][label]["reason"] in shown
                    if suffix == "1":
                        val = read(folder / "blind" / (k + ".json"))["answers"][label]
                        all_answers.append(val if val is not None else "No finished answer")
            assert step.locator(".answer").all_text_contents() == all_answers
        if n < 100:
            step.locator(f'a[href="#call/{n + 1}"]').first.click()
    assert n == 100 and len(seen) == 40 and count == 101
    page.select_option("#jump", "99")
    expect(page.locator("#recording")).to_have_attribute("data-run", "call-99")
    page.set_viewport_size({"width": 390, "height": 820})
    for path in ("#summary", "#call/46", "#call/92"):
        page.goto(url + "/" + path)
        page.wait_for_selector("#items" if path == "#summary" else f'[data-run="call-{path[6:]}"]')
        if path != "#summary":
            page.click("#compare summary")
            if page.locator("#extra").count():
                page.click("#extra summary")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    feedback_check(page, url, questions, 92, 1024, "def extend")
    assert not errors, errors
    print(
        f"Verified {n} calls, {ranges} ranges, {count} additions, 40 originals, reviews, mobile and feedback"
    )


if __name__ == "__main__":
    run(server, handoff=False, verify_recording=verify)
