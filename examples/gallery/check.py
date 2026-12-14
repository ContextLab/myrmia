"""Check an unmodified gallery candidate in a disposable Chromium context."""

import argparse
import hashlib
import json
import os
from pathlib import Path

from myrmia.browser import CSP, URL
from .lab_checks import atlas, sound


CHECKS = {"atlas": atlas, "sound": sound}


def evaluate(browser, name, source, preview=None):
    context = browser.new_context(viewport={"width": 870, "height": 755}, service_workers="block")
    results = []

    def verify(label, passed):
        results.append([label, bool(passed)])

    try:
        page = context.new_page()
        page.set_default_timeout(1750)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))

        def route(r):
            if r.request.url == URL and r.request.resource_type == "document":
                r.fulfill(
                    body=source,
                    content_type="text/html; charset=utf-8",
                    headers={"Content-Security-Policy": CSP},
                )
            else:
                r.abort()

        context.route("**/*", route)
        context.route_web_socket("**/*", lambda s: s.close())
        page.goto(URL)
        page.wait_for_timeout(350)
        if preview:
            page.screenshot(path=str(preview))
        page.set_viewport_size({"width": 360, "height": 765})
        verify("Fits 360 px", page.evaluate("document.documentElement.scrollWidth<=innerWidth"))
        page.set_viewport_size({"width": 870, "height": 755})
        try:
            CHECKS[name](page, verify)
        except Exception as e:
            verify("Stopped at " + (str(e) or type(e).__name__).splitlines()[0][:150], False)
        verify(
            "No uncaught page errors" if not errors else "Page error · " + errors[0][:150],
            not errors,
        )
    finally:
        context.close()
    suite = hashlib.sha256(
        Path(__file__).read_bytes() + Path(__file__).with_name("lab_checks.py").read_bytes()
    ).hexdigest()
    return dict(task=name, suite=suite, sha256=hashlib.sha256(source).hexdigest(), checks=results)


if __name__ == "__main__":
    from playwright.sync_api import sync_playwright

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=CHECKS)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--versions", nargs="+", default=["solo", "team", "candidate", "revision"])
    args = parser.parse_args()
    with sync_playwright() as driver:
        browser = driver.chromium.launch(
            executable_path=os.getenv("CHROMIUM"), chromium_sandbox=True
        )
        for version in args.versions:
            if not version.isidentifier():
                parser.error("Use version names without paths")
            page = args.folder / (version + ".html")
            if page.is_file():
                result = evaluate(browser, args.name, page.read_bytes(), page.with_suffix(".png"))
                page.with_suffix(".checks.json").write_text(json.dumps(result, indent=2))
                print(version, result["checks"])
        browser.close()
