"""Verify the four real route publications in Chromium from a temporary ledger copy."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from benchmarks.freight_replay import clone
from benchmarks.museum_chain import FIXTURE, edge, oracle, tree_audit
from myrmia import Client, ledger
from myrmia.delivery import digest
from tests.browser_runtime import chromium
from tests.formal_browser import download, visible_assertions


def check(page, url, record, screenshots, expected, documents, view):
    rid, case = record["id"], record["case"]
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    address = url.rstrip("/") + "/static/complete.html?id=" + rid
    page.goto(address)
    outcome = None
    positive = case in ("base", "flip")
    if positive:
        expect(page.locator("#status")).to_have_text("Complete")
        warnings = sum(r["flagged"] for k, r in record["preliminary"].items() if k != "plan")
        expect(page.locator("#map [data-warning]")).to_have_count(warnings)
        if warnings:
            expect(page.locator("#map .note-warning")).to_contain_text(
                f"{warnings} of {view['total']} visible nodes"
            )
            if ledger.nonanswer(view["nodes"][0]["summary"]):
                expect(page.locator("#detail .note-warning")).to_be_visible()
                expect(page.locator("#detail .passage").first).to_contain_text(
                    view["nodes"][0]["summary"]
                )
        raw = download(page, "#download", "answer.md")
        manifest = json.loads(download(page, "#manifest", "manifest.json"))
        assert manifest["id"] == rid and digest(raw) == manifest["sha256"]
        assert raw == view["answer"].encode()
        (assertion,) = manifest["assertions"]
        page.locator('#answer [data-kind="decision"]').first.click()
        expect(page.locator("#page-name")).to_have_text(f"Decision #{assertion['decision']}")
        links = page.locator('#turns [data-kind="source"]')
        outcome = raw.decode().splitlines()[0]
        assert outcome == expected[-1]
        assert assertion["body"] == outcome
        units = assertion["sources"]
        spans = [unit["id"] for unit in units]
        visible_assertions(page, [outcome])
    else:
        expect(page.locator("#diagnostic")).to_be_visible()
        expect(page.locator("#publication")).to_be_hidden()
        data = json.loads(download(page, "#save-diagnostic", "diagnostic.json"))
        assert data["id"] == rid and data["diagnostic"] == view["diagnostic"]
        assert "answer" not in data and data["diagnostic"]["code"] == (
            "disputed" if case == "opposed" else "missing_dependency"
        )
        spans = data["diagnostic"]["spans"]
        links = page.locator("#diagnosis a")
    expect(links).to_have_count(record["citations"])
    if screenshots:
        page.screenshot(path=str(screenshots / f"{case}.png"))
    # In a gap there is no record for the last key. In a conflict both
    # originals must appear after the common prefix, in document order.
    originals = [
        (i, name, text)
        for key in expected[:-1] + (expected[-1:] if case == "opposed" else [])
        for i, (name, text) in enumerate(documents, 1)
        if edge(text)[0] == key
    ]
    assert len(originals) == len(spans) == record["citations"]
    for index, (number, name, text) in enumerate(originals):
        if positive:
            unit = units[index]
            assert (unit["file"], unit["name"], unit["start"], unit["end"], unit["hash"]) == (
                number - 1,
                name,
                0,
                len(text.encode()),
                digest(text.encode()),
            )
        links.nth(index).click()
        label = f"Document {number} · {name} · bytes [0, {len(text.encode())})"
        last = index == record["citations"] - 1
        for reload in range(2 if last else 1):
            if reload:
                page.reload()
            expect(page.locator("#page-name")).to_have_text(f"Original passage #{spans[index]}")
            expect(page.locator("#turns")).to_contain_text(label)
            expect(page.locator("#source-text")).to_be_visible()
            query = parse_qs(urlsplit(page.url).query)
            assert query["id"] == [rid] and query["page"] == ["source"]
            assert query["key"] == [str(spans[index])]
            assert page.locator("#source-text").text_content() == text
        if not last:
            page.goto(address)
            if positive:
                page.locator('#answer [data-kind="decision"]').first.click()
                expect(page.locator("#page-name")).to_have_text(
                    f"Decision #{assertion['decision']}"
                )
            expect(links).to_have_count(record["citations"])
    assert not errors, errors
    print(case, outcome, len(originals), "citations verified", flush=True)
    return outcome


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    folder = args.folder.resolve()
    raw = (folder / "frozen.json").read_bytes()
    assert digest(raw) == FIXTURE
    fixture = json.loads(raw)
    routes = oracle(fixture)
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as tmp, Client(tmp, max_workers=1) as client, sync_playwright() as pw:
        records = []
        for case, steps, citations in (
            ("base", 15, 15),
            ("flip", 15, 15),
            ("absent", 7, 7),
            ("opposed", 7, 9),
        ):
            record = json.loads((folder / f"{case}-scores.json").read_bytes())
            rid = record["id"]
            assert record["passed"] and record["case"] == case and record["mutations_rejected"] == 3
            assert (record["steps"], record["citations"]) == (steps, citations)
            assert rid == json.loads((folder / f"{case}-dispatch.json").read_bytes())["id"]
            src = folder / "state"
            clone(src, client.complete_reader, src / "complete" / (rid + ".db"))
            assert ledger.replay(client.complete_reader, rid)["calls"] == record["calls"]
            with client.complete_reader.connection(rid) as db:
                stats = tree_audit(db)
            assert record.get("preliminary", stats) == stats
            record["preliminary"] = stats
            print(case, "preliminary", json.dumps(stats), flush=True)
            records.append(record)
        with client.board() as url:
            browser = chromium(pw)
            try:
                results = []
                for record in records:
                    case = record["case"]
                    view = client.complete_reader.view(record["id"])
                    assert view["goal"] == fixture["question"]
                    page = browser.new_page(viewport={"width": 1400, "height": 960})
                    results.append(
                        check(
                            page,
                            url,
                            record,
                            args.screenshots,
                            routes[case],
                            fixture["documents"][case],
                            view,
                        )
                    )
                    page.close()
                assert results[0] and results[1] and results[0] != results[1]
            finally:
                browser.close()


if __name__ == "__main__":
    main()
