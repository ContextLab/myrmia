"""Check actual continuation previews and confirmation at both board widths."""

from contextlib import closing
import tempfile
from unittest.mock import patch

from playwright.sync_api import sync_playwright, expect

from myrmia import Client
from tests.browser_runtime import chromium
from tests.test_models import reply


def main():
    with (
        tempfile.TemporaryDirectory() as root,
        Client(root) as client,
        sync_playwright() as engine,
        closing(chromium(engine)) as browser,
        patch("myrmia.documents._get_json", return_value={}),
        patch("myrmia.workers.openai_compat._post_json") as post,
    ):
        worker = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
        for width in (1280, 390):
            post.side_effect = [reply("24"), reply("PASS"), reply("20+4=24"), reply("PASS")]
            run = client.submit_prompt(
                "What is twenty plus four?", worker=worker, max_calls=16, plan=False
            ).wait(5)
            before = run.submission_trace()
            with client.board() as url:
                p = browser.new_page(viewport={"width": width, "height": 800})
                errors = []
                p.on("pageerror", lambda error: errors.append(str(error)))
                p.set_default_timeout(6000)
                p.goto(url + "/#run/" + run.id)
                p.locator('[data-action="continue"]:visible').first.press("Enter")
                form = p.locator("dialog form")
                view = form.locator("#renewal")
                expect(view).to_contain_text("8 calls from confirmation")
                form.locator('[name="note"]').fill("Show steps")
                form.locator('[name="max_calls"]').fill("4")
                form.locator('[name="deadline"]').fill("2m")
                expect(view).to_contain_text("Submission limit 16 → 6")
                form.locator('[name="unlimited"]').check()
                form.locator('[name="untimed"]').check()
                expect(view).to_contain_text(
                    "Unlimited calls from confirmation. Estimated expiry no deadline"
                )
                form.locator('[name="unlimited"]').uncheck()
                form.locator('[name="untimed"]').uncheck()
                expect(view).to_contain_text("Submission limit 16 → 6")
                assert run.submission_trace() == before
                assert form.evaluate("e=>e.scrollWidth<=e.clientWidth")
                form.locator("[type=submit]").press("Enter")
                expect(form).not_to_be_visible()
                assert run.wait(6).status == "completed"
                updated = run.submission_trace()
                assert updated["balance"]["ceiling"] == 6
                assert updated["segments"][-1]["kind"] == "extension"
                assert not errors, errors
                p.close()
                print(width, run.status, updated["balance"]["ceiling"])


if __name__ == "__main__":
    main()
