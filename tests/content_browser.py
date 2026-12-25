"""Exercise the walkthrough without sending any prompts or modifying the user's notes."""

import tempfile
import threading
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from tests.browser_runtime import chromium
from tests.test_content_demo import example
from tests.test_content_reader import output
from examples.content.serve import make_server


def main():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        key = example(folder)

        def reply(*_):
            return output("This is an offline test reply.")

        with make_server(folder, 0, reply) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with sync_playwright() as session:
                    browser = chromium(session)
                    errors = []
                    for width in (1120, 390):
                        page = browser.new_page(viewport={"width": width, "height": 740})
                        page.on("pageerror", lambda e: errors.append(str(e)))
                        page.set_default_timeout(3500)
                        page.goto(f"http://127.0.0.1:{server.server_port}/")
                        expect(page.locator("#original")).to_contain_text("Which copy")
                        page.click(".next .main")
                        expect(page.locator("#heading")).to_contain_text("every byte")
                        page.click("#tree")
                        page.click("[data-child]")
                        expect(page.locator("#branch pre").first).to_contain_text("Which copy")
                        url = page.url
                        assert key not in url or "tree" in url
                        page.click("#note")
                        page.fill("textarea", f"test <note> at {width}")
                        page.click("#send")
                        expect(page.locator("#state")).to_have_text("Saved.")
                        page.keyboard.press("Escape")
                        page.click("#walk")
                        page.reload()
                        page.click("#note")
                        page.locator("[data-return]").first.click()
                        expect(page).to_have_url(url)
                        page.click("#ask")
                        page.fill("textarea", "What happened?")
                        page.click("#send")
                        expect(page.locator("#threads")).to_contain_text("offline test reply")
                        page.keyboard.press("Escape")
                        page.click("#walk")
                        page.click("#result")
                        expect(page.locator("#step")).to_contain_text("Example only")
                        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                        page.close()
                    browser.close()
                    assert not errors, errors
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    main()
