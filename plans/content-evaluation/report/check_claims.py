"""Compare the rendered walkthrough to the physical bodies and the sealed sources."""

import csv
import json
from pathlib import Path

from playwright.sync_api import expect

from check_recording import feedback_check, run
from claims import server, segment, RECORDING
from claim_locations import run as find_locations
from hashlib import sha256
from study import bodies, read, rows


def verify(page, url, folder, screenshot, questions, **_):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(10000)
    page.goto(url)
    expect(page.locator("#items a")).to_have_count(12)
    real = sha256((folder / "study/physical.jsonl").read_bytes()).hexdigest() == RECORDING
    mismatches = {}
    if real:
        lib = Path(__file__).resolve().parents[1]
        for left, right in [("claim-votes.csv", "votes.csv"), ("claim-counts.json", "counts.json")]:
            assert (lib / left).read_bytes() == (folder / right).read_bytes()
        with (lib / "claim-locations.csv").open() as f:
            saved = list(csv.DictReader(f))
        assert len(saved) == 47
        for r, record in zip(saved, find_locations(folder), strict=True):
            assert r == {k: str(v) for k, v in record.items()}
            if r["named"] != r["original"]:
                mismatches.setdefault(record["call"], []).append(record)
        assert len(mismatches) == 11
        assert sum(map(len, mismatches.values())) == 23
    if screenshot:
        page.screenshot(path=screenshot)
    done = read(folder / "study/done.json")
    originals = {}
    for path in sorted((folder / "cases").glob("*.json")):
        tag = path.stem
        if tag[1] not in "123":
            continue
        originals[tag] = read(path)
    assert len(originals) == 12
    numbers = set()
    attempts = {}
    seen = 0
    calls = (e for e in rows(folder / "study/events.jsonl") if "reply" in e and "number" in e)
    ranges = {}
    changes = {}
    last = None
    for e in rows(folder / "study/events.jsonl"):
        if "reply" in e:
            last = e.get("number")
            if last:
                changes[last] = []
                method = e["run"]
        elif last and e["run"] == method:
            changes[last].append(e)
        if e["action"] == "ranges":
            ranges[e["run"], e["path"]] = e["ranges"]
    for e, (n, raw, result) in zip(calls, bodies(folder / "study"), strict=True):
        assert e["number"] == n
        req, reply = json.loads(raw), json.loads(result)
        tag, m = e["run"].split("-")
        attempts[tag, m, e["action"]] = n
        page.goto(url + f"/#call/{n}")
        step = page.locator(f'[data-run="call-{n}"]')
        step.wait_for()
        assert step.locator("#response").text_content() == reply["message"]["content"]
        if n in mismatches:
            body = step.locator("#commentary").text_content()
            for row in mismatches[n]:
                assert f"excerpt {row['excerpt']} from entry {row['original']}" in body
                assert (
                    json.loads(reply["message"]["content"])["quotes"][row["index"] - 1]["quote"]
                    in body
                )
        if real and n in (394, 409, 445, 447, 448, 450):
            expect(step.locator("#oz-path a")).to_have_count(5)
        assert (
            step.locator("details", has=page.locator("summary", has_text="Exact prompt"))
            .locator("pre")
            .text_content()
            == req["messages"][0]["content"]
        )
        assert step.locator("b").first.text_content() == reply["model"]
        for title, text in (
            ("Complete request and settings", raw),
            ("Complete provider response", result),
        ):
            assert (
                step.locator("details", has=page.locator("summary", has_text=title))
                .locator("pre")
                .text_content()
                == text.decode()
            )
        key = "answer" if e["action"] in ("work", "alternate", "checklist") else e["path"]
        shown = [segment(originals[tag], r) for r in ranges.get((e["run"], key), [])]
        assert step.locator("#excerpts pre").all_text_contents() == shown
        events = changes[n]
        raw_events = step.locator(
            "details", has=page.locator("summary", has_text="All records between")
        ).locator("pre")
        assert json.loads(raw_events.text_content()) == events
        quotes = [
            quote
            for row in events
            if row["action"] == "finding" and row["result"]
            for quote in row["result"]["evidence"]
        ]
        assert step.locator(".quote mark").all_text_contents() == [q["quote"] for q in quotes]
        assert step.locator(".quote").all_text_contents() == [
            q["before"] + q["quote"] + q["after"] for q in quotes
        ]
        for item in events:
            if item["action"] == "delivery":
                expect(step.locator("aside").first).to_contain_text(
                    "kept the first draft" if item["fallback"] else "chose the completed rewrite"
                )
            if item["action"] == "pack":
                expect(step.locator("aside").first).to_contain_text(item["path"] + " · located")
        stored = [a["text"] for a in events if a["action"] == "result"]
        assert (
            step.locator("details", has=page.locator("summary", has_text="Answer actually stored"))
            .locator("pre")
            .all_text_contents()
            == stored
        )
        expect(step.locator("aside").first).to_contain_text(
            "appended one answer" if stored else "No answer was added"
        )
        seen += len(shown)
        if e.get("error") and reply["done_reason"] == "length":
            expect(step.locator("aside").first).to_contain_text("cut off")
        numbers.add(n)
    assert len(numbers) == done["count"]
    page.set_viewport_size(dict(width=360, height=812))
    for tag, c in originals.items():
        page.goto(url + "/#case/" + tag)
        page.wait_for_selector(f'[data-case="{tag}"] #original')
        texts = [c["request"]] + [r[2] for r in c["sources"]]
        assert page.locator("#original pre").all_text_contents() == texts
        assert page.evaluate("document.body.scrollWidth<=innerWidth")
        page.locator("a", has_text="Start Myrmia").click()
        page.wait_for_selector("[data-run]")
        page.click("#start")
        expect(page.locator("#original pre").first).to_be_visible()
        assert page.locator("#original pre").all_text_contents() == texts
        assert page.evaluate("document.body.scrollWidth<=innerWidth")
        page.goto(url + "/#compare/" + tag)
        expect(page.locator("#answers details")).to_have_count(6)
        for m in "BAGRUV":
            assert page.locator(f'[data-answer="{m}"] pre').text_content() == (
                done["results"][tag + "-" + m] or "No finished reply."
            )
            if done["results"][tag + "-" + m]:
                if m in "GR":
                    trial = attempts.get((tag, m, "compose"))
                    source = (
                        trial
                        if trial
                        and any(
                            row["action"] == "delivery" and not row["fallback"]
                            for row in changes[trial]
                        )
                        else attempts[tag, "G", "work"]
                    )
                elif m in "BA":
                    source = attempts[tag, "G", "alternate" if m == "A" else "work"]
                else:
                    source = attempts[tag, m, "work"]
                expect(page.locator(f'[data-answer="{m}"] .links a').first).to_have_attribute(
                    "href", f"#call/{source}"
                )
        assert page.evaluate("document.body.scrollWidth<=innerWidth")
    page.goto(url + "/#summary")
    page.wait_for_selector("#items a")
    assert page.evaluate("document.body.scrollWidth<=innerWidth")
    # Render detached cards for a failed first draft. Neither checking
    # branch has a separate delivery event or any further calls.
    links = page.evaluate("""() => {
      const shared = data.calls.filter(c=>c.method==='G'&&c.action==='work').slice(0,1).map(c=>c.number);
      if(!shared.length) shared.push(1);
      return ['G','R'].map(method=>{
        const fixture={calls:{G:shared,R:[]},delivery:{},answers:{},grades:{[method]:[]},shared};
        const div=document.createElement('div');
        div.innerHTML=grades(fixture,method);
        return div.querySelector('a').getAttribute('href')==='#call/'+shared[0];
      });
    }""")
    assert links == [True, True]
    feedback_check(page, url, questions, 1, 512, "ClaimNavigator")
    assert not errors, errors
    print(
        len(numbers), "calls,", seen, "ranges, 12 originals, 72 answer slots, notes and questions"
    )


if __name__ == "__main__":
    run(server, handoff=False, verify_recording=verify)
