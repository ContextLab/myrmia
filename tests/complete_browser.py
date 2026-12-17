"""Exercise the complete reader in Chromium with a deterministic local adapter.

Run with python -m tests.complete_browser. No model or external service is used.
"""

from tempfile import TemporaryDirectory
from threading import Event
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from myrmia import Client
from myrmia.delivery import canonical, digest
from myrmia.instances import source

ANSWER = """## Depot
The answer is **West**.

- The glossary assigns *class B*.
  - See [reference](https://example.org/guide).

| Class | Route |
| :--- | ---: |
| B | West |

```text
**literal** <img src=x>
```

<img src=x onerror=alert(1)> [unsafe](javascript:alert(1)) [local](/api/state)
![pixel](https://example.org/pixel.png)
"""
GOAL = "Find the depot <img src=x onerror=alert(1)>"
FILES = [b"a" * (256 * 1024 - 1) + "🌈\r\n".encode()] + [b""] * 49 + [b"\nClass B goes West.\r\n"]


class Adapter:
    """Hold the first read and the writer's continuation for live inspection."""

    before = after = ""
    template = "test"

    def __init__(self, config):
        self.config = config
        config["identity"] = "browser-test"

    def check(self):
        pass

    @staticmethod
    def count(text):
        return len(text)

    @staticmethod
    def prepare(prompt, limit):
        return {"prompt": list(prompt.encode()), "limit": limit}

    def infer(self, prompt, req):
        if "Answer the task" in prompt:
            if "Scratchpad FIND Class B" in prompt:
                assert "Class B goes West." in prompt
                assert self.finish.wait(30)
                output = ANSWER
            else:
                output = "FIND Class B"
        else:
            assert self.release.wait(30)
            output = "Reading **accepted**."
        return output, dict(
            model=self.config["model"],
            backend=self.config["identity"],
            prompt=digest(prompt.encode()),
            request=digest(canonical(req)),
            prefill=len(req["prompt"]),
            echo=digest(prompt.encode()),
            generated=8,
            template=self.template,
        )


def exercise(page, address, reader):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(8000)
    page.goto(address)
    page.get_by_role("link", name="Reader", exact=True).click()
    page.locator("textarea").fill(GOAL)
    page.locator("[name=context]").fill("131072")
    page.locator("[type=file]").set_input_files(
        [dict(name="part.txt", mimeType="text/plain", buffer=b) for b in FILES]
    )
    page.get_by_text("Preview reading").click()
    expect(page.locator("#status")).to_have_text("Preview")
    params = parse_qs(urlsplit(page.url).query)
    assert "secret" not in params
    rid = params["id"][0]
    with reader.connection(rid) as db:
        for index, content in enumerate(FILES):
            assert source(db, index, 0, len(content)) == content
    assert not page.locator("main img").count()
    expect(page.locator("#consent")).to_contain_text("127.0.0.1:8888")
    expect(page.locator("#documents")).to_contain_text("Missing")
    expect(page.locator("#documents")).to_contain_text("Empty file awaiting")
    expect(page.locator("#download")).to_be_hidden()
    page.locator("#next").click()
    expect(page.locator(".file")).to_have_count(1)
    page.locator("#previous").click()
    expect(page.locator(".file")).to_have_count(50)
    page.locator("#start").click()
    expect(page.locator("#work")).to_contain_text("1 of 1 slots active")
    page.locator("#stop").click()
    expect(page.locator("#start")).to_have_text("Resume reading")
    Adapter.release.set()
    assert reader.wait(rid)["status"] == "paused"
    page.locator("#budget").fill("125")
    page.locator("#start").click()
    expect(page.locator("#detail")).to_contain_text("FIND Class B", timeout=15000)
    expect(page.locator("#detail")).to_contain_text("Class B goes West.")
    assert page.locator(".branches button").count() < 20
    expect(page.locator(".branches svg .cross")).to_have_count(1)
    page.locator("#links button").click()
    expect(page.locator("#detail")).to_contain_text("Document 50")
    assert page.locator("#detail .original").text_content() == FILES[-1].decode()
    page.locator("#plus").click()
    page.reload()
    expect(page.locator("#detail")).to_contain_text("Document 50")
    assert page.locator("#tree").evaluate("el => el.style.fontSize") == "110%"
    page.get_by_text("Model receipt").click()
    Adapter.finish.set()
    expect(page.locator("#status")).to_have_text("Complete")
    expect(page.locator("#detail .receipt pre")).to_be_visible()
    expect(page.locator("#map .cross")).to_have_count(1)
    expect(page.locator("#map a").first).to_be_visible()
    expect(page.locator("#coverage")).to_contain_text("51 of 51 documents")
    page.locator(".branches button").filter(has_text="Merge").click()
    expect(page.locator("#detail")).to_contain_text("Merge #")
    expect(page.locator("#detail .passage strong")).to_have_text("accepted")
    page.locator("#map a").filter(has_text="Write #").click()
    expect(page.locator("#detail h3").first).to_contain_text("Write #")
    page.locator("#root").click()
    expect(page.locator("#detail")).to_contain_text("Class B goes West.")
    answer = page.locator("#answer")
    expect(answer.locator("h2")).to_have_text("Depot")
    expect(answer.locator("strong")).to_have_text("West")
    expect(answer.locator("li em")).to_have_text("class B")
    expect(answer.locator("td").last).to_have_text("West")
    expect(answer.locator("td").last).to_have_css("text-align", "right")
    expect(answer.locator("th").first).to_have_css("text-transform", "none")
    expect(answer.locator("pre code")).to_have_text("**literal** <img src=x>")
    expect(answer.locator("img, script")).to_have_count(0)
    expect(answer.locator("a")).to_have_count(1)
    expect(answer.locator("li li a")).to_have_attribute("href", "https://example.org/guide")
    expect(answer.locator("a")).to_have_attribute("rel", "noreferrer noopener")
    expect(answer).to_contain_text("<img src=x onerror=alert(1)>")
    with page.expect_download() as result:
        page.locator("#download").click()
    assert result.value.suggested_filename == "summary.txt"
    assert result.value.path().read_text() == ANSWER
    page.set_viewport_size({"width": 375, "height": 812})
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    assert not errors, errors


if __name__ == "__main__":
    from tests.browser_runtime import chromium

    with TemporaryDirectory() as tmp, Client(tmp) as client, client.board() as url:
        client.add_worker("Reader", endpoint="http://127.0.0.1:8888/v1")
        client.complete_reader.engine = Adapter
        Adapter.release, Adapter.finish = Event(), Event()
        with sync_playwright() as pw:
            browser = chromium(pw)
            try:
                exercise(browser.new_page(), url, client.complete_reader)
            finally:
                Adapter.release.set()
                Adapter.finish.set()
                browser.close()
