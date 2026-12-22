"""Reopen a real board against a disposable scripted chat service."""

from contextlib import closing, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from playwright.sync_api import sync_playwright, expect

from myrmia import Client
from tests.browser_runtime import chromium
from tests.test_decisions import question
from tests.test_models import reply


@contextmanager
def service(kind, *, scripted=None):
    sends = []
    responses = iter(
        [question(kind, "May I group <July>?\nKeep A  B separate from A B."), "Monthly", "PASS"]
    )

    class Chat(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self.answer({})

        def do_POST(self):
            assert self.path == "/v1/chat/completions"
            sends.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.answer(next(scripted) if scripted is not None else reply(next(responses)))

        def answer(self, obj):
            data = json.dumps(obj).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    with ThreadingHTTPServer(("127.0.0.1", 0), Chat) as server:
        t = Thread(target=server.serve_forever, args=(0.05,))
        t.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/v1", sends
        finally:
            server.shutdown()
            t.join()


def check(browser, width, kind, deny):
    with TemporaryDirectory() as root, service(kind) as (endpoint, sends):
        with Client(root) as client:
            worker = client.add_worker("mock", endpoint=endpoint)
            rid = (
                client.submit_prompt(
                    "List entries. Ask before grouping.", worker=worker, plan=False, max_calls=4
                )
                .wait(6)
                .id
            )
        with Client(root) as client, client.board() as url:
            run = client.run(rid)
            assert run.status == "failed" and len(sends) == 1, run.snapshot()["run"]
            p = browser.new_page(viewport={"width": width, "height": 820})
            p.set_default_timeout(6000)
            errors = []
            p.on("pageerror", lambda exc: errors.append(str(exc)))
            button = "Approve this step" if kind == "permission" else "Apply revised brief"

            def history():
                p.goto(url + "/#board")
                p.locator('[data-action="history"]').first.press("Enter")
                p.locator('[data-action="submissions"]').press("Enter")
                p.get_by_text("Task scope · List entries.", exact=False).first.wait_for()
                field = p.get_by_label("May I group <July>?")
                label = field.locator("..")
                assert "May I group <July>?\nKeep A  B separate from A B." in label.inner_text()
                assert label.evaluate("e=>getComputedStyle(e).whiteSpace") == "pre-wrap"
                assert (
                    p.get_by_text("Task scope · List entries.", exact=False).first.evaluate(
                        "e=>getComputedStyle(e).whiteSpace"
                    )
                    == "pre-wrap"
                )
                field.fill("Group by month.")
                assert field.evaluate(
                    "e=>e.closest('section').scrollWidth<=e.closest('section').clientWidth+1"
                )

            history()
            if not deny:
                with patch.object(client._store, "remaining_time", return_value=0):
                    p.get_by_role("button", name=button).press("Enter")
                    p.get_by_text("Original allowance expired", exact=False).first.wait_for()
                p.goto(url + "/#run/" + rid)
                p.locator('[data-action="continue"]:visible').first.press("Enter")
                form = p.locator("dialog form")
                expect(form.locator("#renewal")).to_contain_text("Work stays stopped")
                form.locator('[name="max_calls"]').fill("2")
                expect(form.locator("#renewal")).to_contain_text("2 calls from confirmation")
                form.locator("[type=submit]").press("Enter")
                expect(form).not_to_be_visible()
                assert len(sends) == 1 and run.status == "failed"
                p.reload()
                history()
            p.get_by_role("button", name="Deny and stop" if deny else button).press("Enter")
            expect(p.get_by_label("May I group <July>?")).to_have_count(0)
            run.wait(6)
            trace = run.submission_trace()
            assert not trace["pending"] and not trace["balance"]["discrepancies"]
            assert run.status == ("failed" if deny else "completed"), trace["run"]
            assert len(sends) == trace["balance"]["dispatched"] == (1 if deny else 3)
            assert not errors, errors
            p.close()
            print(width, kind, run.status, len(sends))


def main():
    with sync_playwright() as engine, closing(chromium(engine)) as browser:
        for width in (1280, 390):
            for kind in ("permission", "change"):
                for deny in (False, True):
                    check(browser, width, kind, deny)


if __name__ == "__main__":
    main()
