"""Check all post-run comparisons and links to the five recorded answers per case."""

from playwright.sync_api import expect

from check_recording import feedback_check, run
from deeper import server
from study import read


def verify_parts(page, url, folder, screenshot, questions, **_):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(7000)
    report = read(folder.parent / "retention/report.json")
    page.goto(url)
    page.click('a[href="#parts/h2"]')
    expect(page.locator("#parts")).to_have_attribute("data-case", "h2")
    if screenshot:
        page.screenshot(path=screenshot)
    page.set_viewport_size(dict(width=360, height=760))
    for tag, review in sorted(report.items()):
        page.click(f'a[href="#parts/{tag}"]')
        expect(page.locator("#parts")).to_have_attribute("data-case", tag)
        boxes = page.locator("#parts section")
        assert boxes.count() == len(review["parts"])
        for j, part in enumerate(review["parts"]):
            block = boxes.nth(j)
            assert block.locator(":scope > p").text_content() == part
            items = block.locator(":scope > details")
            assert items.count() == 5
            for slot, method in enumerate("UVWBO"):
                el = items.nth(slot)
                n = review["calls"][method]
                endpoint = "http://127.0.0.1:47876/" if method in "UVB" else ""
                assert el.locator("a").get_attribute("href") == endpoint + f"#call/{n}"
                assert [
                    p.split(" ", 3)[3]
                    for p in el.locator(":scope > p").all_text_contents()
                    if p.startswith("Answer reader")
                ] == [review["marks"][method][i][j][1] for i in "12"]
                before = review["answers"][method]
                original = [before] if before is not None else []
                if method in "BO":
                    for i in "12":
                        row = review["checks"][method][i][j]
                        original.extend(row["request"][1] + row["evidence"][1])
                assert el.locator("pre").all_text_contents() == original
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
    assert sum(len(r["parts"]) for r in report.values()) == 37
    page.goto(url + "/#parts/h2")
    expect(page.locator("#parts")).to_have_attribute("data-case", "h2")
    section = page.locator("#parts section").first.locator(":scope > details").last
    section.locator(":scope > summary").click()
    section.locator("a").click()
    page.wait_for_selector('[data-run="call-245"]')
    page.click("#up")
    page.click('a[href="#parts/h2"]')
    expect(page.locator("#parts")).to_have_attribute("data-case", "h2")
    feedback_check(page, url, questions, 246, 512, "ContentDeeper")
    assert not errors, errors


if __name__ == "__main__":
    run(server, handoff=False, deeper=True, verify_recording=verify_parts)
