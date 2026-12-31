"""Match the interactive local edit report to actual requests, votes and replies."""

import json

from playwright.sync_api import expect

from check_recording import feedback_check, run
from edit_view import server
from study import bodies, read, rows


def verify_edits(page, url, folder, screenshot, questions, **_):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(7000)
    page.goto(url)
    expect(page.locator("#items a")).to_have_count(44)
    if screenshot:
        page.screenshot(path=screenshot)
    page.click('a[href="#call/1"]')
    inputs = read(folder / "inputs.json")
    answers = read(folder / "study/done.json")["results"]
    calls = [e for e in rows(folder / "study/events.jsonl") if "number" in e]
    assert len(calls) == 212
    for n, request, response in bodies(folder / "study"):
        if n > 1:
            page.locator(f'#recording a[href="#call/{n}"]').first.click()
        panel = page.locator("#recording")
        expect(panel).to_have_attribute("data-run", f"call-{n}")
        event = calls[n - 1]
        tag, i = event["run"].split("-")
        expect(page.locator("#original")).to_have_attribute("data-case", tag)
        expect(panel).to_contain_text(f"Pass {i} · Call {n}")
        expect(panel).to_contain_text("What changed")
        src = json.loads(request)["messages"][0]["content"]
        dst = json.loads(response)
        reply = dst["message"]["content"]
        expect(panel.locator("b").first).to_have_text(dst["model"])
        assert panel.locator("pre").all_text_contents()[:4] == [
            src,
            request.decode(),
            reply,
            response.decode(),
        ], n
        if event["action"] == "compare":
            pieces = json.loads(src.split("\n[INSERTS]\n")[1].split("\n[END DATA]")[0])
            options = {k: pieces["prefix"] + pieces[k] + pieces["suffix"] for k in "AB"}
            draft = inputs[tag]["draft"]
            result = answers[event["run"]]
            revised = "A" if options["B"] == draft else "B"
            assert set(options.values()) == {draft, result["candidate"]}
            expect(panel).to_contain_text("Option " + revised + " contains the proposed change.")
            vote = json.loads(reply)["choice"]
            expect(panel).to_contain_text(
                "Qwen chose " + vote + "." if vote in ("A", "B") else "no preference"
            )
        if n == 212 or event["run"] != calls[n]["run"]:
            result = answers[event["run"]]
            if result["decision"] == "adopted":
                expect(panel).to_contain_text("Myrmia applied it to a copy.")
            else:
                expect(panel).to_contain_text("Decision · " + result["decision"] + ".")
            if result["edit"]:
                assert result["checked"] in panel.locator("pre").all_text_contents()
    assert n == 212
    page.set_viewport_size(dict(width=360, height=760))
    for tag, saved in inputs.items():
        path = "parity/packets" if tag.startswith("a") else "deeper/blind"
        original = read(folder.parent / path / (tag[1:] + "-1.json"))
        page.goto(url + "/#case/" + tag)
        expect(page.locator("#original")).to_have_attribute("data-case", tag)
        if len(original["request"]) > 2000:
            question = original["request"].splitlines()[-1 if tag == "bb3" else 0]
            for section in ("#original", "#recording"):
                expect(page.locator(section + " .pasted-question")).to_have_text(question)
        assert page.locator("#original pre").all_text_contents() == [
            original["request"],
            *[s[2] for s in original["sources"]],
            saved["prompt"],
            *([saved["draft"]] if saved["draft"] else []),
        ]
        if tag == "ac7":
            expect(page.locator("#recording")).to_have_count(0)
            expect(page.locator("#original")).to_contain_text("no draft")
        assert page.evaluate("document.body.scrollWidth<=innerWidth"), tag
        page.click("#reviews")
        expect(page.locator("#answers details")).to_have_count(7)
        assert page.locator("#answers details").first.locator("p").count() >= 2
    feedback_check(page, url, questions, 1, 384, "def propose")
    assert not errors, errors


if __name__ == "__main__":
    run(server, handoff=False, verify_recording=verify_edits)
