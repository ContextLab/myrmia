"""Check real formal outcomes after restart in a browser using an isolated copy."""

import argparse
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from benchmarks.formal_native import inputs
from myrmia import Client, formal
from myrmia.delivery import canonical, digest
from tests.browser_runtime import chromium


def download(page, button, name):
    with page.expect_download() as result:
        page.locator(button).click()
    assert result.value.suggested_filename == name
    return result.value.path().read_bytes()


def visible_assertions(page, expected):
    prose = page.locator("#answer article .prose")
    expect(prose).to_have_text(expected, use_inner_text=True)
    for index in range(len(expected)):
        expect(prose.nth(index)).to_be_visible()


def check(page, url, record):
    rid = record["id"]
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(url.rstrip("/") + "/static/complete.html?id=" + rid)

    def displayed_proof():
        summary = page.locator("#verification summary")
        expect(summary).to_be_visible()
        if not page.locator("#verification pre").is_visible():
            summary.click()
        expect(page.locator("#verification pre")).to_be_visible()
        return json.loads(page.locator("#verification pre").text_content())

    proof = displayed_proof()
    assert proof["assurance"] == record["requested"]
    for field in ("proof", "certificate", "journal"):
        assert proof[field] == record[field]
    page.reload()
    assert displayed_proof() == proof
    if record["status"] == "unresolved":
        expect(page.locator("#publication")).to_be_hidden()
        expect(page.locator("#diagnostic")).to_be_visible()
        raw = download(page, "#save-diagnostic", "diagnostic.json")
        item = json.loads(raw)
        assert "answer" not in item
        assert digest(canonical(item["diagnostic"])) == proof["candidate"]
        assert item["diagnostic"]["code"] == (
            "disputed" if record["diagnostic"] == "conflict" else "missing_dependency"
        )
        for kind in ("manifest", "markdown"):
            assert (
                page.request.get(
                    f"{url.rstrip('/')}/api/complete/export?id={rid}&kind={kind}"
                ).status
                == 400
            )
    else:
        expect(page.locator("#diagnostic")).to_be_hidden()
        expect(page.locator("#answer article").first).to_be_visible()
        raw = download(page, "#download", record["format"] + ".md")
        item = json.loads(download(page, "#manifest", "manifest.json"))
        assert digest(raw) == proof["candidate"] == item["sha256"]
        facts, goal = inputs(record["format"], proof["property"], scoped=True)
        assert item["goal"] == goal and item["format"] == record["format"]
        expected = facts if record["format"] == "report" else ["Paris"]
        assert [r["body"] for r in item["assertions"]] == expected
        visible_assertions(page, expected)
        if record["format"] == "report":
            for index, assertion in enumerate(item["assertions"]):
                (source,) = assertion["sources"]
                data = expected[index].encode()
                assert (source["file"], source["start"], source["end"], source["hash"]) == (
                    index,
                    0,
                    len(data),
                    digest(data),
                )
    assert item["id"] == rid
    assert item["verification"] == proof
    assert not errors, errors
    print(record["format"], record["requested"], record["status"], rid, "passed", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    rows = [
        json.loads(line)
        for line in (folder / "matrix.log").read_text().splitlines()
        if line.startswith("{")
    ]
    # Build C also records an exploratory report with a different task.
    matrix = [r for r in rows if not (r["format"] == "report" and r.get("scoped") is False)]
    starts = [r for r in matrix if "passed" not in r]
    results = [r for r in matrix if "passed" in r]
    expected = {
        (fmt, prop + "-" + mode, diagnostic)
        for mode in ("compiled", "kernel")
        for fmt, prop, diagnostic in [
            ("answer", "delivery", None),
            ("answer", "closure", None),
            ("report", "delivery", None),
            ("report", "closure", None),
            ("answer", "diagnostic", "gap"),
            ("answer", "diagnostic", "conflict"),
        ]
    }
    assert len(starts) == len(results) == len(expected)
    assert len({r["id"] for r in results}) == len(results)
    for start, result in zip(starts, results, strict=True):
        assert result["passed"] is True and start.items() <= result.items()
        assert result["format"] != "report" or result["scoped"] is True
        assert result["status"] == ("unresolved" if result["diagnostic"] else "complete")
    assert {(r["format"], r["requested"], r["diagnostic"]) for r in results} == expected
    assert all(r["build"] == formal.build() for r in results)
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        copy = Path(tmp) / "state"
        shutil.copytree(folder / "state", copy)
        with Client(copy, max_workers=1) as client, client.board() as url:
            browser = chromium(pw)
            try:
                for record in results:
                    page = browser.new_page()
                    check(page, url, record)
                    page.close()
            finally:
                browser.close()


if __name__ == "__main__":
    main()
