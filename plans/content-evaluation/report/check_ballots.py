"""Validate every choice, position and link in the 82-call recording."""

import csv
import json
from pathlib import Path
from playwright.sync_api import expect

from check_recording import feedback_check, run
from ballots import server
from study import bodies, read, rows


def verify(page, url, folder, screenshot, questions, **_):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(7000)
    page.goto(url)
    expect(page.locator("#items a")).to_have_count(20)
    if screenshot:
        page.screenshot(path=screenshot)
    page.click('#items a[href="#call/1"]')
    done = read(folder / "study/done.json")["results"]
    comments = read(folder / "inspections.json")
    lib = Path(__file__).resolve().parents[1]
    for public, private in [("choice-ballots", "ballots"), ("choice-fields", "field-order")]:
        assert (lib / (public + ".csv")).read_bytes() == (folder / (private + ".csv")).read_bytes()
    with (lib / "choice-ballots.csv").open() as file:
        ballots = list(csv.DictReader(file))

    def decision(v):
        m = v["pick"]
        return f"Picked {v['order'].index(m) + 1} ({m})" if m else "Abstained"

    previous = {}
    seen = set()
    count = 0
    for e in rows(folder.parent / "keepwrite/study/events.jsonl"):
        previous[e["run"]] = e["number"]
    for (n, raw, answer), e in zip(
        bodies(folder / "study"), rows(folder / "study/events.jsonl"), strict=True
    ):
        step = page.locator("#recording")
        expect(step).to_have_attribute("data-run", "call-" + str(n))
        prompt = json.loads(raw)["messages"][0]["content"]
        data = json.loads(prompt.split("\n", 1)[1])
        assert page.locator("#goal").text_content() == data["request"]
        assert page.locator("#prompt").text_content() == prompt
        assert page.locator("#response").text_content() == json.loads(answer)["message"]["content"]
        t = e["run"]
        assert step.locator("#vote").text_content() == decision(ballots[n - 1])
        assert step.locator("#votes a").all_text_contents() == [
            f"Call {v['call']} · {decision(v)}" for v in ballots if v["case"] == t
        ]
        selected = done[t]["method"]
        rule = {"tie": "Tie · kept B", "plurality": "Most votes", "unanimous": "Unanimous"}[
            done[t]["kind"]
        ]
        assert (
            step.locator("#winner").text_content()
            == f"{rule} · Answer {e['order'].index(selected) + 1} ({selected})"
        )
        assert page.locator("#selected").text_content() == done[t]["text"]
        assert page.locator(".option pre").all_text_contents() == list(data["answers"].values())
        assert raw.decode() in step.locator("pre").all_text_contents()
        assert answer.decode() in step.locator("pre").all_text_contents()
        for i, m in enumerate(e["order"]):
            if m in "BO":
                writer = read(folder.parent / f"reopen/audited/{t}-{m}.json")["writer"]
                port = 47880
            else:
                writer = previous[t + "-" + m]
                port = 47882
            expect(step.locator(".writer").nth(i)).to_have_attribute(
                "href", f"http://127.0.0.1:{port}/#call/{writer}"
            )
            count += 1
        if t not in seen:
            seen.add(t)
            page.click("#start")
            expect(page.locator("#original pre").first).to_be_visible()
            src = read(folder.parent / f"fresh/cases/{t}.json")
            assert page.locator("#original pre").all_text_contents() == [src["request"]] + [
                s[-1] for s in src["sources"]
            ]
            if t in comments:
                assert step.locator(".support").all_text_contents() == [
                    f"Part {k[4:]} · Supporting votes · "
                    + (", ".join(f"Call {i}" for i in ns) or "none")
                    for v in comments[t]
                    for k, ns in v["support"].items()
                ]
                links = step.locator("#trace a")
                expected_links = [int(k) for v in comments[t] for k in v["ballots"]]
                assert links.all_text_contents() == [f"Call {i}" for i in expected_links]
                for index, i in enumerate(expected_links):
                    expect(links.nth(index)).to_have_attribute("href", f"#call/{i}")
                for v in comments[t]:
                    for detail in v["ballots"].values():
                        assert detail in step.locator("#trace").text_content()
                    assert v["summary"] in step.locator("#trace").text_content()
        if n < 82:
            step.locator(".links").first.locator(f'a[href="#call/{n + 1}"]').click()
    assert n == 82 and len(seen) == 20 and count == 322
    page.select_option("#jump", "19")
    expect(page.locator("#recording")).to_have_attribute("data-run", "call-19")
    page.set_viewport_size({"width": 390, "height": 820})
    for path in ("#summary", "#call/4", "#call/13"):
        page.goto(url + "/" + path)
        page.wait_for_selector("#items" if path == "#summary" else f'[data-run="call-{path[6:]}"]')
        if path != "#summary":
            page.locator(".option > summary").first.click()
            page.click("#trace summary")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    feedback_check(page, url, questions, 13, 384, "def ballot")
    assert not errors, errors
    print(f"Verified {n} calls, {count} candidates, 20 originals, reviews, mobile and feedback")


if __name__ == "__main__":
    run(server, handoff=False, verify_recording=verify)
