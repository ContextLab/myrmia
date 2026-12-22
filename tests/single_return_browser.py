"""Check every controller replay against the recorded API messages while offline."""

from contextlib import closing
from pathlib import Path
from hashlib import sha256

from playwright.sync_api import sync_playwright
from tests.browser_runtime import chromium
from benchmarks.paired_recovery import rows
from benchmarks.single_return.report import ROOT, record


def check(browser, width, path):
    data = record(path.read_text())
    page = browser.new_page(viewport=dict(width=width, height=860), accept_downloads=True)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on(
        "request",
        lambda r: errors.append(r.url) if not r.url.startswith(("blob:", "file:")) else None,
    )
    page.context.set_offline(True)
    page.goto(path.resolve().as_uri())
    panel = page.locator("article")
    count = 0
    downloads = 0
    for code, row in data["rows"].items():
        page.locator("#case").select_option(code[1])
        page.locator("#pass").select_option(code[0])
        page.wait_for_function(
            "id=>location.hash==='#'+id+'/0' && document.querySelector('#step').value==='0'",
            arg=code,
            timeout=3000,
        )
        t = row["trace"]
        wire = page.evaluate(
            "id=>JSON.stringify(JSON.parse(document.querySelector('#study').textContent).rows[id].trace,null,2)",
            code,
        )
        assert sha256(wire.encode()).hexdigest() == row["recovery"][0]["trace"][0]
        sends = rows(t, "send")
        assert page.locator("#step").input_value() == "0"
        assert panel.locator(".prose").first.text_content() == t["request"]["goal"]
        for index in range(len(sends) + 2):
            count += 1
            assert page.locator("#step").input_value() == str(index)
            assert not errors, errors
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            facts = dict(
                panel.locator(".fact").evaluate_all(
                    "xs=>xs.map(x=>[x.firstChild.textContent,x.lastChild.textContent])"
                )
            )
            if 0 < index <= len(sends):
                send = sends[index - 1]
                [receipt] = [r for r in rows(t, "receive") if r["call"] == send["call"]]
                assert facts["Requested model"] == send["payload"]["model"]
                assert facts["Reported model"] == receipt["model"] + " · match"
                assert send["role"]["kind"] in facts["Node"]
                if send["role"]["kind"] == "draft":
                    filename = rows(t, "requirements")[0]["filename"]
                    assert facts["Named-file route"] == (
                        filename or "No qualifying filename recorded"
                    )
                    assert facts["Medium review assigned"].startswith("Yes") == (
                        "single_file" in rows(t, "assignment")[0]
                    )
                for label in ("Exact prompt", "Model response", "What changed"):
                    panel.locator(".quick").get_by_role("button", name=label, exact=True).press(
                        "Enter"
                    )
                    assert page.evaluate(
                        "document.activeElement.getBoundingClientRect().top<innerHeight"
                    )
                assert panel.locator(".walk-box .walk-message").all_text_contents() == [
                    m["content"] for m in send["payload"]["messages"]
                ]
                assert panel.locator(".walk-reply").text_content() == receipt["content"]
                assert row["steps"][index - 1]["changes"].items() <= facts.items()
                for file in t["files"]:
                    assert file["path"] in facts["File text in prompt"]
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            if index == len(sends) + 1:
                assert facts["Published file"] == (row["path"] or "None")
                assert facts["Evaluation"] == row["grade"]
            expected = []
            if not index:
                expected = list(row["originals"].items())
            if index == len(sends) + 1:
                expected = [
                    *row["files"].items(),
                    *row["versions"].items(),
                    (t["id"] + ".json", dict(body=row["trace_text"])),
                ]
            for j, (name, blob) in enumerate(expected):
                button = panel.locator("button.download").nth(j)
                button.evaluate('e=>{if(e.closest("details"))e.closest("details").open=true}')
                page.wait_for_timeout(150)
                with page.expect_download() as event:
                    button.press("Enter")
                assert event.value.suggested_filename == Path(name).name
                assert event.value.path().read_bytes() == blob["body"].encode()
                downloads += 1
            if index <= len(sends):
                nav = panel.locator("nav").nth(index % 2)
                nav.locator(".primary").press("Enter")
                page.wait_for_function(
                    "n=>document.querySelector('#step').value===String(n)", arg=index + 1
                )
        panel.locator("nav").first.locator("button").first.press("Enter")
        page.wait_for_function(
            "n=>document.querySelector('#step').value===String(n)", arg=len(sends), timeout=3000
        )
        page.locator("#step").select_option("0")
    assert not errors, errors
    page.close()
    print(width, count, "steps", downloads, "downloads", flush=True)


if __name__ == "__main__":
    with sync_playwright() as pw, closing(chromium(pw)) as browser:
        for width in (390, 1280):
            check(browser, width, ROOT / "walkthrough.html")
