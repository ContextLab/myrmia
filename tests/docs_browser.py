"""Exercise both interactive diagrams from a built site without an HTTP server."""

import os
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

from tests.document_charts import document_charts


def discovery(page, folder):
    page.goto((folder / "discovery.html").resolve().as_uri())
    panel = page.locator("#oz-reading")
    panel.wait_for()
    assert panel.locator(".oz-book").count() == 14
    assert sum(map(int, panel.locator(".oz-book strong").all_text_contents())) == 4804
    for i in range(1, 5):
        panel.locator("button").nth(i).click()
        assert panel.locator("[data-passage]").count() == 17
        if i in (2, 3):
            passage = panel.locator('[data-passage="P04187"]')
            passage.locator("summary").click()
            assert "I married Chopfyt" in passage.inner_text()
        else:
            assert "Chopfyt" not in panel.inner_text()
        panel.locator("details").first.locator("summary").click()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def exercise(page, url, width):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(3500)
    page.goto(url)
    page.locator(".map-node").first.wait_for()
    assert page.locator("[data-harness]").count() == 2
    for chart in page.locator("[data-harness]").all():
        for node in chart.locator(".map-node").all():
            node.click()
            assert chart.locator(".map-title").inner_text() == node.inner_text()
            assert chart.locator(".map-rule").inner_text()
            assert chart.locator(".map-example").inner_text()
            if node.get_attribute("data-key") in (
                "goal",
                "read",
                "merge",
                "work",
                "done",
                "find",
                "source",
                "deliver",
            ):
                file = chart.locator(".map-file").first
                file.locator("summary").click()
                assert file.locator("pre").inner_text()
                if node.get_attribute("data-key") == "done":
                    assert "Fix sync (60 of 120 users)" in file.locator("pre").inner_text()
            if width < 616:
                chart.locator(".map-close").click()
        if width > 616:
            # Each connector opens the destination, just as its route button does.
            for edge in chart.locator(".map-canvas g").all():
                edge.evaluate("g => g.dispatchEvent(new MouseEvent('click'))")
                assert edge.evaluate("""g => {
                  const active = g.closest('.map-canvas').querySelector('[aria-pressed=true]');
                  return active.dataset.key === g.dataset.to;
                }""")
    for start, count, expected in [
        ("goal", 9, "Fix sync (60 of 120 users)"),
        ("inputs", 14, "She married Chopfyt."),
    ]:
        page.locator(f"[data-walk={start}]").click()
        for step in range(1, count + 1):
            page.get_by_text(f"Walkthrough · {step} / {count}", exact=True).wait_for()
            assert page.get_by_text("Walkthrough ·", exact=False).count() == 1
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            if width < 616:
                assert page.locator(".floating .map-actions").evaluate(
                    "el => el.getBoundingClientRect().bottom <= innerHeight + 1"
                )
            if step < count:
                page.get_by_role("button", name="Next →", exact=True).click()
            else:
                panel = page.locator(".map-detail").filter(has_text="Walkthrough ·")
                panel.locator(".map-file summary").first.click()
                assert expected in panel.locator(".map-file pre").first.inner_text()
                page.get_by_role("button", name="← Back", exact=True).click()
                page.get_by_text(f"Walkthrough · {count - 1} / {count}", exact=True).wait_for()
                if width < 616:
                    panel.locator(".map-close").click()
    tree = page.locator("#reading-tree")
    assert tree.locator(".tree-node").count() == 569
    assert tree.locator(".tree-source").count() == 285
    assert tree.locator("p").first.inner_text() == "Munchkin girl"
    for button, chapter, clue in [
        ("1 · The wait", "Chapter 5", "waiting"),
        ("2 · Her name", "Chapter 18", "Nimmie Amee"),
        ("3 · The reunion", "Chapter 22", "mentions her husband"),
    ]:
        tree.get_by_text(button, exact=True).click()
        assert chapter in page.locator(":focus").inner_text()
        assert clue in page.locator(":focus + p").inner_text()
        assert "Chopfyt" not in page.locator(":focus + p").inner_text()
    tree.get_by_text("4 · Her answer", exact=True).click()
    assert tree.locator("mark:focus").inner_text() == "I married Chopfyt"
    assert tree.locator("mark").evaluate("el => el.getBoundingClientRect().top < innerHeight")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors


def gallery(page, url, width):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(7500)
    page.goto(url)
    viewer = page.locator("#gallery-viewer")
    choices = viewer.locator(".g-nav button")
    choices.first.wait_for()
    assert choices.all_text_contents() == [
        "Fault Lines",
        "Glasshouse",
        "Afterimage",
        "Meridian",
        "Oz Atlas",
    ]
    for choice in choices.all():
        choice.click()
        title = choice.inner_text()
        assert viewer.locator("h2").inner_text() == title
        frame = viewer.locator("iframe")
        assert frame.get_attribute("sandbox") == "allow-scripts allow-downloads"
        assert frame.get_attribute("srcdoc")
        viewer.get_by_text("Expand ↗", exact=True).click()
        assert frame.evaluate("el => el.clientWidth") >= width - 45
        assert choices.first.evaluate("e=>!!e.closest('[inert]')")
        if title == "Fault Lines":
            page.frame_locator("#gallery-viewer iframe").locator("#mag").press("Escape")
            viewer.get_by_text("Expand ↗", exact=True).wait_for()
            assert not choices.first.evaluate("e=>!!e.closest('[inert]')")
        else:
            viewer.get_by_text("Close preview", exact=True).click()
        app = page.frame_locator("#gallery-viewer iframe")
        app.locator("body").wait_for()
        # Chrome may discard clicks in a cross-origin frame just after a layout shift.
        # Settle the preview after closing fullscreen before testing a single real click.
        frame.evaluate("el => el.scrollIntoView({block: 'center', behavior: 'instant'})")
        page.wait_for_timeout(650)
        if title == "Glasshouse":
            pads = app.locator(".pad")
            pads.nth(63).wait_for()
            assert pads.count() == 64
            before = pads.first.get_attribute("aria-pressed")
            pads.first.click()
            assert pads.first.get_attribute("aria-pressed") != before
            app.locator("#undo").click()
            assert pads.first.get_attribute("aria-pressed") == before
            if width == 1220:
                with page.expect_download() as event:
                    app.locator("#export").click()
                assert event.value.suggested_filename == "glasshouse.wav"
                assert event.value.path().read_bytes()[:4] == b"RIFF"
        elif title == "Fault Lines":
            assert app.locator("#count").inner_text().replace(",", "") == "2061"
            app.locator("#mag").fill("7.1")
            assert app.locator("#count").inner_text() == "1"
            if width == 1220:
                with page.expect_download() as event:
                    app.locator("#export").click()
                assert event.value.suggested_filename == "ridgecrest.csv"
                assert "ci38457511" in event.value.path().read_text()
        elif title == "Afterimage":
            canvas = app.locator("canvas").first
            before = canvas.evaluate("el=>el.toDataURL()")
            app.locator("#phase").fill("90")
            page.wait_for_timeout(160)
            assert canvas.evaluate("el=>el.toDataURL()") != before
            if width == 1220:
                import struct

                with page.expect_download() as event:
                    app.get_by_role(
                        "button", name=re.compile("export|download", re.I)
                    ).first.click()
                assert event.value.suggested_filename == "afterimage.png"
                raw = event.value.path().read_bytes()
                assert raw.startswith(b"\x89PNG") and struct.unpack(">II", raw[16:24]) == (
                    1600,
                    2000,
                )
        elif title == "Meridian":
            assert app.locator("#minutes").inner_text().strip() == "14"
            app.locator("#Coral").check()
            assert app.locator("#minutes").inner_text().strip() == "16"
            assert "Civic" in app.locator("#route").inner_text()
            if width == 1220:
                import json

                with page.expect_download() as event:
                    app.get_by_role(
                        "button", name=re.compile("export|download|save", re.I)
                    ).first.click()
                assert event.value.suggested_filename == "meridian.json"
                assert json.loads(event.value.path().read_text())["stops"] == [
                    "Port",
                    "Market",
                    "Civic",
                    "Beach",
                ]
        elif title == "Oz Atlas":
            assert app.locator("#person option").count() == 6
            assert app.locator("button.cell").count() == 341
            app.locator("#person").select_option("1")
            app.locator("button.cell").last.click()
            assert "Ozma" in app.locator("mark:visible").first.inner_text()
            app.locator('a[href$="/ebooks/961"]').first.click()
            link = viewer.locator("dialog.g-edition a")
            link.wait_for()
            assert link.get_attribute("href") == "https://www.gutenberg.org/ebooks/961"
            viewer.locator("dialog.g-edition button").click()
            link.wait_for(state="detached")
        viewer.get_by_text("Walkthrough", exact=True).first.click()
        nodes = viewer.locator(".g-node")
        assert nodes.count() > 5
        assert viewer.locator(".g-prompt").inner_text()
        for i in range(nodes.count()):
            assert nodes.nth(i).get_attribute("aria-pressed") == "true"
            assert viewer.locator(".g-detail h3").inner_text() == nodes.nth(i).inner_text()
            assert viewer.locator(".g-detail .g-prose").first.inner_text()
            if i:
                assert viewer.locator(".g-map .g-on").count()
            if i + 1 < nodes.count():
                viewer.get_by_text("Next →", exact=True).click()
        assert viewer.get_by_text("Next →", exact=True).is_disabled()
        viewer.locator(".g-choice").click()
        assert (
            viewer.locator(".g-route strong").inner_text()
            in viewer.locator(".g-choice").inner_text()
        )
        assert nodes.nth(1).get_attribute("aria-pressed") == "true"
        viewer.get_by_role("button", name="Compare", exact=True).first.click()
        assert viewer.locator("small").first.inner_text().startswith("SHA-256")
        viewer.locator(".g-shot").first.click()
        shot = viewer.locator("dialog img")
        shot.wait_for()
        assert shot.evaluate("el=>el.decode().then(()=>el.naturalWidth)") == 870
        page.keyboard.press("Escape")
        shot.wait_for(state="detached")
        assert viewer.locator(".g-tip .g-prose strong").count()
        assert "**" not in viewer.locator(".g-tip").inner_text()
        direct = viewer.locator(".g-result").last
        assert not errors, errors
        direct.get_by_role("button", name="Try One call").click()
        assert frame.get_attribute("title") == title + " · One call"
        assert "```" not in app.locator("body").inner_text()
        if title == "Oz Atlas":
            # The archived direct response indexes a number as if it were
            # a list. Reproduce its recorded crash, isolating this version.
            app.locator("#person").wait_for()
            assert errors == ["Cannot read properties of undefined (reading 'replace')"], errors
            errors.clear()
            assert "11 / 20" in viewer.locator(".g-notice").inner_text()
        viewer.get_by_text("Walkthrough", exact=True).first.click()
        assert nodes.nth(1).get_attribute("aria-pressed") == "true"
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert viewer.evaluate("v=>v.scrollWidth<=v.clientWidth+1")
    assert not errors, errors


def reviews(page, url):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(url)
    chart = page.locator("#review-bars")
    chart.locator(".bird").first.wait_for()
    assert chart.locator(".bird").count() == 2
    assert chart.locator(".bird").evaluate_all(
        "els=>els.every(e=>getComputedStyle(e).backgroundImage.includes('myrmia.svg'))"
    )
    for i, values in enumerate(
        [
            ["267/288 · 92.7%", "247/288 · 85.8%", "274/288 · 95.1%", "283/288 · 98.3%"],
            ["0", "0", "11", "12"],
            ["12", "36", "59", "12"],
            ["0", "0", "1,482", "6,756"],
            ["6,261", "8,269", "16,012", "6,756"],
            ["17.88 s", "20.83 s", "60.79 s", "103.08 s"],
        ]
    ):
        page.select_option("#review-metric", str(i))
        direction = "Higher is better" if i == 0 else "Lower is better"
        assert direction in page.locator("#review-legend").inner_text()
        assert chart.locator("strong").all_text_contents() == values
        assert page.locator("#reviews").evaluate("e=>e.scrollWidth<=e.clientWidth+1")
    assert not errors, errors


def frontier(page, url):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(url)
    page.locator("#answers .team").wait_for()

    def content(name):
        return page.locator("#" + name).inner_text()

    assert "89/96" in content("answers") and "90/96" in content("answers")
    assert content("requests") == "40 of 96" and content("reduction") == "58.9%"
    assert "13/16" in content("books") and "194,708" in content("volume")
    assert page.locator("#model-key .model-label").count() == 5
    for chart in ("answers", "books", "volume", "local-results", "local-time"):
        assert page.locator(f"#{chart} .bird").count() == (2 if chart == "books" else 1)
        direction = "Lower" if chart in ("volume", "local-time") else "Higher"
        legend = page.locator(f".experiment .legend:has(~ #{chart})").last.inner_text()
        assert direction + " is better" in legend
    assert "248/256" in content("local-results") and "21.3 s" in content("local-time")
    assert content("qwen-calls") == "167 of 256" and content("saved") == "33.4%"
    assert content("overall") == "+75.9%"
    page.locator("#prices summary").click()
    assert "3,289 in + 320 out = $0.00929" in content("invoice")
    page.fill("#rate-out", "0")
    assert "$0.00625" in content("invoice")
    page.fill("#rate-in", "0")
    assert content("reduction") == "—"
    page.select_option("#sample", "pilot")
    assert "82/96" in content("answers") and content("requests") == "35 of 96"
    for dataset in ("arc", "book", "cs"):
        page.select_option("#subject", dataset)
        page.locator("#confidence").press("Home")
        assert content("requests") == "0 of 32"
        page.locator("#confidence").press("End")
        assert content("requests") == "32 of 32"
    page.click("#reset-rule")
    assert content("requests") == "40 of 96" and "$0.00929" in content("invoice")
    page.click("#ledger summary")
    page.select_option("#strategy", "double")
    page.locator("#risk").press("Home")
    assert "31,389 + 303" in content("use") and "21,351 + 219" in content("big-use")
    assert content("sum") == "53,262 tokens" and "+114.5%" in content("spend")
    assert "24,580 + 256" in content("base-use")
    page.locator("#ratio").press("End")
    assert "+114.5%" not in content("spend")
    for dataset in ("arc", "book", "cs"):
        page.select_option("#bench", dataset)
        for mode in ("single", "double"):
            page.select_option("#strategy", mode)
            page.locator("#risk").press("Home")
            assert content("amount") == "0%"
            initial_time = content("local-time")
            page.locator("#risk").press("End")
            assert content("amount") == "15%"
            assert initial_time != content("local-time")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert page.locator(".experiment").evaluate_all(
                "els=>els.every(e=>e.scrollWidth<=e.clientWidth+1)"
            )
    page.click("#reset-local")
    assert content("amount") == "2%" and content("price") == "1×"
    assert content("qwen-calls") == "167 of 256" and "248/256" in content("local-results")
    assert page.locator("a.reference.download").count() >= 4
    assert not errors, errors


if __name__ == "__main__":
    url = Path(sys.argv[1], "harness.html").resolve().as_uri()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        for width, scheme in [(1220, "light"), (390, "dark"), (320, "light")]:
            page = browser.new_page(
                viewport={"width": width, "height": 568 if width == 320 else 844},
                color_scheme=scheme,
            )
            discovery(page, Path(sys.argv[1]))
            document_charts(page, Path(sys.argv[1]))
            reviews(page, Path(sys.argv[1], "scale.html").resolve().as_uri())
            frontier(page, Path(sys.argv[1], "frontier.html").resolve().as_uri())
            exercise(page, url, width)
            gallery(page, Path(sys.argv[1], "gallery.html").resolve().as_uri(), width)
            print(width, scheme, "passed")
            page.close()
        browser.close()
