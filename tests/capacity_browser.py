"""Step through every closed arm of the reader-capacity comparison offline."""

from contextlib import closing
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

from benchmarks.field_return.report import record, rows
from benchmarks.long_papers import capacity_report as report
from tests.browser_runtime import chromium
from tests.focus_browser import advance, section


def check_access(page, tx, d, i):
    messages = tx["payload"]["messages"]
    first = next(m["content"] for m in messages if m["role"] == "user")
    access = page.locator(".access")
    commands = access.locator(".input").filter(has_text="Text commands").inner_text()
    last = messages[-1]["content"].splitlines()[-1]
    if (
        "No spare calls." in last
        or "Finish now. Final call. No more tools." in last
        or "Finish now without another request" in last
        or "Do not send another command" in last
    ):
        assert "finish without another request" in commands
    else:
        for name in ("MYRMIA", "LOOKUP"):
            assert (name in commands) == (name in first), (i, commands, name)
    labels = access.locator("summary").all_text_contents()
    assert "Merged summary" not in access.inner_text()
    passage = d["flow"][i - 1]["passage"]
    if passage and passage.get("message"):
        label = "paper.txt · bytes {} to {} · message {}".format(
            passage["start"], passage["end"] - 1, passage["message"]
        )
        assert labels.count(label) == 1
    matches = [r for r in d["flow"][i - 1]["children"] if r["message"]]
    assert access.locator(".linked-summary").all_text_contents() == [
        d["drafts"][child["path"]] for child in matches
    ]
    for child in matches:
        if "filename" in child:
            body = d["drafts"][child["path"]]
            block = "## " + child["filename"] + "\n" + body + "\n"
            assert block in messages[child["message"] - 1]["content"]
            assert any(child["filename"] in label for label in labels)
    if tx["balance"].get("required") is not None:
        assert "Calls at dispatch" in access.inner_text()
        assert f"{tx['balance']['optional']} optional" in access.inner_text()


def check(browser, path, width, *, title=None):
    records = record(path.read_text())
    errors = []
    count = downloads = 0
    with closing(browser.new_page(offline=True, viewport={"width": width, "height": 810})) as page:
        page.set_default_timeout(4000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on(
            "request",
            lambda r: None if r.url.startswith(("file:", "blob:")) else errors.append(r.url),
        )
        page.goto(path.as_uri())
        loc = page.locator
        section(page, next(iter(records)), 0, "start")
        for key, row in records.items():
            page.goto(path.as_uri() + "#" + key + "/0/start")
            section(page, key, 0, "start")
            if title:
                assert "Original request and attachment." in loc("article").inner_text()
            assert loc(".goal:visible").text_content() == row["source"]["prompt"]
            assert loc(".file").text_content() == row["source"]["inputs"]["paper.txt"]
            number = int(key.split("-")[0]) + 1
            label = title or f"Paper {number}"
            if title and path.name == "diagnostic.html":
                label += " · Interrupted · Excluded"
            assert f"{label} · {report.LABELS[row['arm']]}" in loc("article").inner_text()
            d = row["data"]
            direct = row["arm"] == "D"
            for i in range(1, d["calls"] + 1):
                if direct:
                    tx = rx = d["record"]
                    model = d["reported_model"]
                else:
                    block = d["trace"]["events"][slice(*d["steps"][i - 1]["span"])]
                    [tx] = rows(block, "send")
                    [rx] = rows(block, "receive")
                    model = rx["model"]
                advance(page)
                section(page, key, i, "inputs")
                assert model in loc(".identity").inner_text()
                assert loc(".message:visible").all_text_contents() == [
                    m["content"] for m in tx["payload"]["messages"] if m.get("content")
                ]
                if direct:
                    assert ("Full packet inline" if title else "Full paper inline") in loc(
                        ".access"
                    ).inner_text()
                else:
                    check_access(page, tx, d, i)
                    archived = path == report.experiment.ROOT / "walkthrough.html"
                    if archived and key == "0-W" and i >= 4:
                        assert "Section summary from call 3" in loc(".access").inner_text()
                        assert "Source excerpts · 18" in loc(".access").inner_text()
                advance(page)
                section(page, key, i, "response")
                assert loc(".answer:visible").all_text_contents() == (
                    [rx["content"]] if rx["content"] else []
                )
                advance(page)
                section(page, key, i, "changes")
                body = loc(".flow").inner_text()
                for label in (
                    "Shared storage",
                    "Other nodes" if direct else "Node changes",
                    "Artifacts",
                    "Records",
                ):
                    assert label in body
                if not direct:
                    for changes in d["steps"][i - 1]["changes"].values():
                        for line in changes:
                            assert line in body, (key, i, line)
                count += 1
            advance(page)
            section(page, key, d["calls"] + 1, "outcome")
            if title and not direct and d["trace"]["run"] is None:
                [error] = rows(d["trace"]["events"], "error")
                assert error["message"] in loc("article").inner_text()
                assert (
                    f"{d['trace']['balance']['uncommitted']} unused" in loc("article").inner_text()
                )
            text = d["record"]["content"] if direct else d["returned"]
            if text is not None:
                with page.expect_download() as saved:
                    loc("a[download]").click()
                assert saved.value.path().read_bytes() == text.encode()
                downloads += 1
            else:
                assert (
                    not loc("a[download]").count()
                    and (d.get("error") or "No text returned.") in loc("article").inner_text()
                )
        if path == series_page():
            for target, sources in [(4, [3]), (5, [3]), (6, [3, 4])]:
                page.goto(path.as_uri() + f"#0-W/{target}/inputs")
                section(page, "0-W", target, "inputs")
                items = loc(".access details").filter(has=loc(".linked-summary"))
                assert items.count() == len(sources)
                if target == 5:
                    assert loc(".draft").text_content() == loc(".linked-summary").text_content()
                labels = items.locator("summary").all_text_contents()
                assert "Section summary" in labels[0]
                if target == 6:
                    assert "2 prior results" in loc(".access > summary").inner_text()
                    assert "Child answer" in labels[1]
                    assert all("Identical contents" in x for x in labels)
                for index, number in enumerate(sources):
                    items.nth(index).locator("summary").click()
                    items.nth(index).locator("button").click()
                    section(page, "0-W", number, "inputs")
                    page.go_back()
                    section(page, "0-W", target, "inputs")
            page.goto(path.as_uri() + "#0-W/6/changes")
            section(page, "0-W", 6, "changes")
            assert "A decision must be a standalone command" in loc(".flow").inner_text()
        if len(records) > 1:
            key, other = list(records)[:2]
            page.goto(path.as_uri() + "#" + key + "/0/start")
            section(page, key, 0, "start")
            loc("article button", has_text=report.LABELS[records[other]["arm"]]).click()
            section(page, other, 0, "start")
        assert not errors, errors
    print(width, count, "calls", downloads, "downloads")


def series_page():
    from benchmarks.long_papers.paper_series import ROOT

    return ROOT / "review/0/walkthrough.html"


def run(path, *, title=None):
    with sync_playwright() as engine, closing(chromium(engine)) as browser:
        for width in (390, 1280):
            check(browser, path, width, title=title)


if __name__ == "__main__":
    if sys.argv[1:] == ["scripted"]:
        from tests.test_capacity_report import rehearsal

        with TemporaryDirectory() as folder:
            page, _ = rehearsal(Path(folder))
            run(page)
    elif sys.argv[1:] in (["festival"], ["diagnostic"]):
        from benchmarks.long_papers.festival import ROOT

        run(
            ROOT / ("diagnostic.html" if sys.argv[1] == "diagnostic" else "walkthrough.html"),
            title="Festival",
        )
    elif sys.argv[1:] == ["photo-scripted"]:
        from tests.test_photo_day import simulate

        for read_pages in (False, True):
            with TemporaryDirectory() as folder:
                root = Path(folder) / "photo-day"
                simulate(root, read_pages=read_pages)
                run(root / "walkthrough.html", title="Family Photo Day")
    elif sys.argv[1:] == ["photo-day"]:
        from benchmarks.long_papers.photo_day import ROOT

        run(ROOT / "walkthrough.html", title="Family Photo Day")
    elif sys.argv[1:] == ["series"]:
        run(series_page())
    elif not sys.argv[1:]:
        run(report.experiment.ROOT / "walkthrough.html")
    else:
        raise SystemExit(
            "Use scripted, festival, diagnostic, photo-scripted, photo-day, series or omit the argument for the saved page"
        )
