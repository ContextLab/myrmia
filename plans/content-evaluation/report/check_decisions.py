"""Check the walkthrough against both closed recordings with disposable feedback."""

from itertools import groupby
import json
from playwright.sync_api import expect

from check_recording import feedback_check, run
from decisions import server, CASES, METHODS, segment, GUIDES, MATERIAL
from hashlib import sha256
from study import read, rows, bodies


def verify(page, url, folder, screenshot, questions, **_):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(12000)
    page.goto(url)
    expect(page.locator("#items a")).to_have_count(12)
    if screenshot:
        page.screenshot(path=screenshot)
    archives = [folder.parent / "claims", folder]
    traces = []
    for archive in archives:
        raw = {
            n: (request.decode(), response.decode())
            for n, request, response in bodies(archive / "study")
        }
        by = {
            name: list(group)
            for name, group in groupby(rows(archive / "study/events.jsonl"), key=lambda e: e["run"])
        }
        traces.append((raw, by, read(archive / "study/done.json")["results"]))
    published = sha256((folder / "study/physical.jsonl").read_bytes()).hexdigest() == MATERIAL
    count = length = 0
    actual = set()
    replies = {}
    for tag in CASES:
        case = read(folder / "cases" / (tag + ".json"))
        names = [k for k in traces[1][1] if k.startswith(tag + "-")] + [tag + "-" + i for i in "UV"]
        checks = {}
        steps, fallback = {}, {}
        for name in names:
            whole = name[-1] in "UV"
            events = traces[0 if whole else 1][1][name]
            ranges = {e["path"]: e["ranges"] for e in events if e["action"] == "ranges"}
            starts = [i for i, e in enumerate(events) if "reply" in e]
            for i, j in zip(starts, starts[1:] + [len(events)], strict=True):
                count += 1
                e = events[i]
                if e["action"] == "investigate":
                    checks.setdefault(name[-1], {})[e["path"]] = count
                m = name[-1]
                if e["action"] == "work":
                    steps[m] = count
                    if m == "C":
                        steps["B"] = count
                if e["action"] == "alternate" and m == "C":
                    steps["A"] = count
                if e["action"] == "compose" and "error" not in e:
                    steps[m] = count
                which = 0 if whole or "old" in e else 1
                ident = next(e[k] for k in ("number", "shared", "old") if k in e)
                sent, received = traces[which][0][ident]
                reply = json.loads(received)["message"]["content"]
                if which:
                    actual.add(ident)
                page.goto(url + f"/#call/{count}")
                step = page.locator(f'[data-run="call-{count}"]')
                step.wait_for()
                assert step.locator("b").first.text_content() == e["model"]
                assert step.locator("#response").text_content() == reply
                replies[count] = reply.strip()
                if published and count in GUIDES.get(tag, []):
                    expect(step.locator("#guided a")).to_have_count(4)
                label = (
                    "Earlier recording · call"
                    if not which
                    else ("Reused new call" if "shared" in e else "New call")
                )
                expect(step).to_contain_text(f"Step {count} · {label} {ident}")

                def panel(title):
                    return (
                        step.locator("details", has=page.locator("summary", has_text=title))
                        .locator("pre")
                        .text_content()
                    )

                assert panel("Exact prompt") == json.loads(sent)["messages"][0]["content"]
                assert panel("Complete request and settings") == sent
                assert panel("Complete provider response") == received
                assert json.loads(panel("All records between")) == events[i + 1 : j]
                key = "answer" if e["action"] in ("alternate", "checklist", "work") else e["path"]
                if "collected" in ranges and e["action"] == "work":
                    key = "collected"
                shown = [segment(case, r) for r in ranges.get(key, [])]
                assert step.locator("#excerpts pre").all_text_contents() == shown
                after = events[i + 1 : j]
                quotes = [
                    q
                    for a in after
                    if a["action"] == "finding" and a["result"]
                    for q in a["result"]["evidence"]
                ]
                for q in quotes:
                    ref = q["ref"]
                    assert segment(case, ref) == q["quote"]
                    left = ref["start"] - len(q["before"].encode())
                    right = ref["end"] + len(q["after"].encode())
                    assert (
                        segment(case, dict(ref, start=left, end=right))
                        == q["before"] + q["quote"] + q["after"]
                    )
                    assert any(
                        r["ordinal"] == ref["ordinal"]
                        and r["key"] == ref["key"]
                        and r["start"] <= left < right <= r["end"]
                        for r in ranges[key]
                    )
                assert step.locator(".quote mark").all_text_contents() == [
                    q["quote"] for q in quotes
                ]
                assert step.locator(".quote").all_text_contents() == [
                    q["before"] + q["quote"] + q["after"] for q in quotes
                ]
                for a in after:
                    aside = step.locator("aside").first
                    if a["action"] in ("delivery", "collect") and a["fallback"]:
                        fallback[m] = (count, a["fallback"])
                        expect(aside).to_contain_text(
                            "kept the first draft" if a["action"] == "delivery" else "Used fallback"
                        )
                    if a["action"] == "pack":
                        history = all(q["ref"]["kind"] == "response" for q in quotes)
                        included = (
                            "received the earlier replies" if history else "included the quotes"
                        )
                        expect(aside).to_contain_text(included if a["included"] else "did not fit")
                length += len(shown)
                saved = [a["text"] for a in events[i + 1 : j] if a["action"] == "result"]
                assert (
                    step.locator(
                        "details", has=page.locator("summary", has_text="Answer actually stored")
                    )
                    .locator("pre")
                    .all_text_contents()
                    == saved
                )
                expect(step.locator("aside").first).to_contain_text(
                    "appended one answer" if saved else "No answer was added"
                )
        page.set_viewport_size(dict(width=360, height=812))
        page.goto(url + "/#case/" + tag)
        texts = [case["request"]] + [s[2] for s in case["sources"]]
        page.wait_for_selector(f'[data-case="{tag}"] #original')
        assert page.locator("#original pre").all_text_contents() == texts
        assert page.evaluate("document.body.scrollWidth<=innerWidth")
        if published and tag in GUIDES:
            expect(page.locator("#guided a")).to_have_count(5)
        for m, title in [("C", "First check"), ("R", "Restricted check")]:
            jump = page.get_by_role("link", name=title, exact=True)
            if m in checks:
                assert jump.get_attribute("href") == f"#call/{next(iter(checks[m].values()))}"
            else:
                expect(jump).to_have_count(0)
        page.locator("a", has_text="Follow the reading").click()
        page.wait_for_selector("[data-run]")
        page.click("#start")
        expect(page.locator("#original pre").first).to_be_visible()
        assert page.locator("#original pre").all_text_contents() == texts
        assert page.evaluate("document.body.scrollWidth<=innerWidth")
        page.goto(url + "/#compare/" + tag)
        expect(page.locator("#answers details")).to_have_count(8)
        for m in METHODS:
            wanted = traces[0 if m in "UVBA" else 1][2][tag + "-" + m]
            row = page.locator(f'[data-answer="{m}"]')
            assert row.locator("pre").text_content() == (wanted or "No finished reply.")
            links = row.locator("a")
            assert links.first.get_attribute("href") == f"#call/{steps[m]}"
            if m in fallback:
                decision, reason = fallback[m]
                assert links.nth(1).get_attribute("href") == f"#call/{decision}"
                label = {
                    True: "Returned the first draft",
                    "direct overflow": "Sent ordinary excerpts to the writer",
                    "ordinary overflow": "Replayed the ordinary writer",
                }[reason]
                assert row.locator("b").text_content() == label
            if wanted:
                assert replies[steps[m]] == wanted
        page.set_viewport_size(dict(width=1200, height=900))
    assert actual == set(traces[1][0])
    feedback_check(
        page,
        url,
        questions,
        1,
        json.loads(page.request.get(url + "/events?run=call-1").text())[0]["limit"],
        "CollectedNavigator",
    )
    assert not errors
    print(
        count,
        "steps,",
        len(actual),
        "new calls,",
        length,
        "ranges, 12 originals, 96 answer slots, notes and questions",
    )


if __name__ == "__main__":
    run(server, handoff=False, verify_recording=verify)
