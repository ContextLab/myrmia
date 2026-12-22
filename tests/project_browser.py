"""Folder selection, attached drafts, review and reopening in an offline Chromium."""

import json
from contextlib import closing
import os
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import sync_playwright

from myrmia import Client
from tests.browser_runtime import chromium
from tests.test_models import reply


@patch.dict(os.environ, {"MYRMIA_OPENJEV": "off"})
def main():
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as engine:
        root = Path(tmp) / "archive"
        (root / "old").mkdir(parents=True)
        (root / "old" / "data").write_bytes(b"first\r\n")
        (root / "data").write_text("second")
        (root / "image").write_bytes(b"\x00\xff")
        fields = dict(
            title="Check versions",
            instructions="Compare",
            check="Read both",
            max_calls=16,
            minutes=60,
        )
        with (
            Client(Path(tmp) / "state") as client,
            closing(chromium(engine)) as browser,
            patch("myrmia.documents.context", return_value=16384),
            patch(
                "myrmia.workers.openai_compat._post_json", return_value=reply(json.dumps(fields))
            ) as send,
        ):
            client.add_worker("fixture")
            with client.board() as url:
                for width in (1120, 390):
                    page = browser.new_page()
                    page.set_viewport_size({"width": width, "height": 760})
                    page.set_default_timeout(8000)
                    page.goto(url + "/#board")
                    page.locator('[data-action="new"]:visible').first.click()
                    form = page.locator("dialog form")
                    form.locator('[name="goal"]').fill("Which changed?")
                    form.locator('[name="sole_model"]').check()
                    form.locator('[name="sole_model"]').uncheck()
                    assert not form.locator("#draft-status").inner_text()
                    folder = form.locator('[name="folder"]')
                    folder.focus()
                    folder.set_input_files(str(root))
                    assert send.call_count == int(width == 390)
                    form.locator("#draft").click()
                    form.locator("#draft-status").filter(has_text="Review the draft").wait_for()
                    assert form.locator("[name=max_calls]").input_value() == "8"
                    assert form.locator("[name=deadline]").input_value() == "10m"
                    panel = form.locator("#draft-trace")
                    panel.locator("summary").first.click()
                    before = send.call_count
                    draft = form.evaluate(
                        "f=>[f.dataset.draft, [...new FormData(f).entries()].map(([k,v])=>[k,String(v)])]"
                    )
                    panel.locator(".walk-controls .primary").press("Space")
                    panel.locator(".walk-next").press("Enter")
                    panel.locator(".walk-view select").select_option("0")
                    panel.locator(".walk-controls button:not(.primary)").press("Enter")
                    assert page.url.endswith("/#board") and send.call_count == before
                    assert (
                        form.evaluate(
                            "f=>[f.dataset.draft, [...new FormData(f).entries()].map(([k,v])=>[k,String(v)])]"
                        )
                        == draft
                    )
                    panel.get_by_text("send · draft", exact=True).click()
                    panel.locator("pre:visible").filter(has_text="old/data").first.wait_for()
                    assert "first" in str(send.call_args.args[1])
                    trace = client.trace(client.submissions()[0]["id"])
                    assert client.original(trace["id"], "image") == b"\x00\xff"
                    assert client.original(trace["id"], "old/data") == b"first\r\n"
                    if width == 390:
                        form.locator('[name="goal"]').fill("Which files changed?")
                        form.locator("#draft").click()
                        panel.get_by_text("Which files changed?", exact=True).wait_for()
                        assert panel.locator("pre").first.text_content() == "Which changed?"
                        with page.expect_download() as saved:
                            panel.get_by_text("Download private trace").click()
                        history_data = json.loads(saved.value.path().read_text())
                        assert [entry["request"]["goal"] for entry in history_data["requests"]] == [
                            "Which changed?",
                            "Which files changed?",
                        ]
                    page.reload()
                    page.locator('[data-action="history"]').first.click()
                    page.locator('[data-action="submissions"]').click()
                    page.get_by_text("receive · draft · stop", exact=True).first.wait_for()
                    assert not client.runs()
                    page.close()
                page = browser.new_page()
                page.set_default_timeout(8000)
                page.goto(url + "/#board")
                page.locator('[data-action="new"]:visible').first.click()
                form = page.locator("dialog form")
                form.locator('[name="goal"]').fill("Summarize")
                form.locator('[name="files"]').set_input_files(str(root / "data"))
                form.locator("#page-options summary").click()
                form.locator('[name="paged"]').check()
                send.return_value = reply(
                    json.dumps(dict(fields, instructions="Create a single HTML page."))
                )
                form.locator('[name="active_context"]').fill("12288")
                form.locator("#draft").click()
                form.locator("#draft-status").filter(has_text="Review the draft").wait_for()
                trace = client.trace(client.submissions()[0]["id"])
                windows = [e["data"]["window"] for e in trace["events"] if e["kind"] == "context"]
                assert windows == [12288], windows
                limit = form.locator('[name="max_calls"]')
                assert limit.get_attribute("min") == "4"
                form.locator('[name="instructions"]').fill("Answer as text.")
                assert limit.get_attribute("min") == "3"
                page.close()
                # The first draft needs two independent lookups. After removing both
                # subtasks, a four-call budget covers the draft, one read, a writer and a reviewer.
                scoped = Path(tmp) / "scoped"
                scoped.mkdir()
                parts = []
                for name in ("a.txt", "b.txt"):
                    (scoped / name).write_text("x" * 17000 + name)
                    parts.append(dict(goal=f"Use only {name}. Read the end.", check="Check ending"))
                page = browser.new_page()
                page.set_default_timeout(8000)
                page.goto(url + "/#board")
                page.locator('[data-action="new"]:visible').first.click()
                form = page.locator("dialog form")
                form.locator('[name="goal"]').fill("Compare both sources.")
                folder = form.locator('[name="folder"]')
                folder.focus()
                folder.set_input_files(str(scoped))
                limit = form.locator('[name="max_calls"]')
                limit.fill("4")
                send.return_value = reply(json.dumps(dict(fields, subtasks=parts)))
                form.locator("#draft").click()
                form.locator("#draft-status").filter(has_text="Review the draft").wait_for()
                assert limit.get_attribute("min") == "9", limit.get_attribute("min")
                for _ in parts:
                    form.locator('[data-action="remove-part"]').first.click()
                assert limit.get_attribute("min") == "3", limit.get_attribute("min")
                assert limit.evaluate("(el)=>el.checkValidity()")
                page.close()
                for edit in (False, True):
                    entered = threading.Event()
                    release = threading.Event()

                    def mismatch(*args, **kwargs):
                        entered.set()
                        release.wait(5)
                        return dict(reply(json.dumps(fields)), model="wrong")

                    send.side_effect = mismatch
                    page = browser.new_page(viewport={"width": 390, "height": 800})
                    page.set_default_timeout(6000)
                    page.goto(url + "/#board")
                    page.locator('[data-action="new"]:visible').first.click()
                    form = page.locator("dialog form")
                    goal = form.locator('[name="goal"]')
                    goal.fill("Summarize the options.")
                    form.locator('[name="sole_model"]').check()
                    before = send.call_count
                    form.locator("#draft").click()
                    try:
                        assert entered.wait(4)
                        if edit:
                            goal.fill("Summarize the revised options.")
                    finally:
                        release.set()
                    status = form.locator("#draft-status")
                    status.filter(has_text="New run").wait_for()
                    assert "1 planning call" in status.inner_text()
                    goal.fill("Try again")
                    assert form.locator("#draft").is_disabled()
                    assert form.locator('[type="submit"]').is_disabled()
                    assert send.call_count == before + 1
                    panel = form.locator("#draft-trace")
                    panel.locator("summary").first.click()
                    panel.get_by_text("Summarize the options.", exact=True).wait_for()
                    page.close()
            # Reopen a first stop and answer it through the same private history.
            send.side_effect = [
                reply('MYRMIA {"question":"Which county?"}'),
                reply("Alpha"),
                reply("PASS"),
            ]
            run = client.submit_prompt(
                "List local options", worker=client.workers()[0]["id"], plan=False, max_calls=3
            ).wait()
            assert run.status == "failed"
            with client.board() as url:
                page = browser.new_page(viewport={"width": 390, "height": 850})
                page.set_default_timeout(10000)

                def history():
                    page.goto(url + "/#board")
                    page.locator('[data-action="history"]').first.click()
                    page.locator('[data-action="submissions"]').click()

                history()
                page.get_by_label("Which county?").fill("County Alpha")
                page.get_by_text("Answer within remaining limits").click()
                run.wait(8)
                assert run.status == "completed", run.snapshot()["run"]
                page.reload()
                history()
                page.get_by_text("Output file · response.txt · published", exact=True).wait_for()
                page.get_by_text("Jump to a task, call or result", exact=True).click()
                page.get_by_role("button", name="Assignment and sources").click()
                page.locator("details[open] > pre:visible").filter(
                    has_text="List local options"
                ).first.wait_for()
                page.locator("summary").filter(has_text="Candidate ·").first.focus()
                page.keyboard.press("Enter")
                with page.expect_download() as downloaded:
                    page.locator('a[download="response.txt"]:visible').first.click()
                assert downloaded.value.path().read_text() == "Alpha"
                with page.expect_download() as downloaded:
                    page.get_by_text("Download private trace").click()
                assert json.loads(downloaded.value.path().read_text())["run"]["calls_made"] == 3
                page.close()
            from tests.test_project_inputs import nested_outputs

            run, results = nested_outputs(
                client, client.workers()[0]["id"], Path(tmp) / "nested", send
            )
            assert run.status == "completed", run.snapshot()["run"]
            with patch("myrmia.downloads.MAC", False), client.board() as url:
                page = browser.new_page(viewport={"width": 390, "height": 850})
                page.set_default_timeout(5000)
                page.goto(url + "/#board")
                for name, content in results.items():
                    with page.expect_download() as downloaded:
                        page.get_by_text("Download " + name, exact=False).first.click()
                    assert downloaded.value.suggested_filename == "main.py"
                    assert downloaded.value.path().read_text() == content
                page.close()
        with (
            Client(Path(tmp) / "state") as reopened,
            closing(chromium(engine)) as browser,
            reopened.board() as url,
        ):
            published = reopened.run(run.id).result_manifest()["publication"]
            for width in (390, 1120):
                page = browser.new_page(viewport={"width": width, "height": 850})
                page.set_default_timeout(8000)
                page.goto(url + "/#board")
                page.locator('[data-action="history"]').first.click()
                page.locator('[data-action="submissions"]').click()
                for name in results:
                    page.get_by_text(f"Source edit · {name} · published", exact=True).wait_for()
                page.locator("summary").filter(has_text="Current publication ·").first.focus()
                page.keyboard.press("Enter")
                for path in published["files"]:
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name=path, exact=True).click()
                    assert (
                        downloaded.value.path().read_bytes()
                        == reopened.run(run.id).file(path).read_bytes()
                    )
                page.close()
        from tests.test_file_sets import tool

        with Client(Path(tmp) / "deliveries") as client:
            worker = client.add_worker("fixture")
            outputs = {"a/report.md": "first report\r\n", "b/report.md": "second report"}
            replies = [
                reply(tools=[tool(k, k, v) for k, v in outputs.items()]),
                reply(None),
                reply("PASS " + json.dumps(outputs)),
            ]
            with (
                patch("myrmia.documents._get_json", return_value={}),
                patch("myrmia.workers.openai_compat._post_json", side_effect=replies),
            ):
                queued = client.submit_prompt(
                    "Write a/report.md and b/report.md.", worker=worker, max_calls=3
                ).wait(5)
                assert queued.status == "completed"
        with (
            Client(Path(tmp) / "deliveries") as reopened,
            closing(chromium(engine)) as browser,
            reopened.board() as url,
        ):
            pub = reopened.run(queued.id).result_manifest()["publication"]
            for width in (390, 1120):
                page = browser.new_page(viewport={"width": width, "height": 850})
                page.set_default_timeout(8000)
                page.goto(url + "/#board")
                page.locator('[data-action="history"]').first.click()
                page.locator('[data-action="submissions"]').click()
                page.locator("summary").filter(has_text="Current publication ·").first.focus()
                page.keyboard.press("Enter")
                for name, ref in zip(outputs, pub["files"], strict=True):
                    assert ref.endswith("/" + name)
                    with page.expect_download() as download:
                        page.get_by_role("link", name=ref, exact=True).click()
                    assert download.value.path().read_bytes() == outputs[name].encode()
                page.close()
    print("Verified folder intake, draft payloads, budgets and local history at two widths.")


if __name__ == "__main__":
    main()
