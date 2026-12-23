"""Offline board walkthrough. The optional local archives are never needed for the fixtures."""

from contextlib import closing
import json
import socket
from myrmia.board import Handler
from pathlib import Path
import sys
import tarfile
from tempfile import TemporaryDirectory
from unittest.mock import patch

from playwright.sync_api import sync_playwright, expect

from myrmia import Client
from tests.browser_runtime import chromium
from tests.test_project_inputs import PLAN, nested_outputs, reply


def history(page, url):
    page.goto(url + "/#board")
    page.locator('[data-action="history"]').first.press("Enter")
    page.locator('[data-action="submissions"]').press("Enter")
    page.locator(".walk-controls button.primary").wait_for()


def open_stepper(page, *, focused=False):
    page.locator(".walk-controls button.primary").press("Enter")
    page.locator(".walk-title").wait_for()
    view = page.locator(".walk-view")
    mode = view.locator(".walk-mode")
    if (mode.inner_text() == "Overview") != focused:
        mode.click()
    return view


def advance(view):
    view.locator(".walk-next").press("Space")
    expect(view.locator(".walk-title")).to_be_focused()


def fits(view):
    assert view.evaluate("""e=>[e,e.closest('dialog')].every(x=>x.scrollWidth<=x.clientWidth+1)""")


def part(view, label, model=None):
    expect(view.locator(".walk-parts [aria-current]")).to_have_text(label)
    expect(view.locator(".walk-model")).to_be_visible()
    if model:
        expect(view.locator(".walk-model")).to_contain_text(model)
    if label != "Changes":
        assert not view.locator(".walk-local-format").count()
    cards = view.locator(".walk-box > strong").all_text_contents()
    for name, title in (
        ("Inputs", "Prompt, files and tools"),
        ("Response", "Model response"),
        ("Changes", "What changed"),
    ):
        assert (title in cards) == (label == name), cards
    assert view.locator(".walk-next").evaluate(
        "e => e.getBoundingClientRect().bottom <= innerHeight"
    )
    fits(view)


def local_checks(trace, send):
    return [
        detail
        for event in trace.get("run_events", [])
        if event["type"] == "check"
        and (detail := json.loads(event["detail"])).get("local_format")
        and detail["attempt"] == send["role"].get("attempt")
        and detail["draft_call"] == send["call"]
    ]


def focused_calls(page, trace):
    """Compare one visible part at a time with the saved messages and receipts."""
    view = open_stepper(page, focused=True)
    loc = view.locator
    loc("select").select_option("0")
    assert loc(".walk-goal").all_text_contents() == [
        r["request"]["goal"] for r in trace["requests"]
    ]
    events = trace["events"]
    sends = [e for e in events if e["kind"] == "send"]
    for number, send in enumerate(sends, 1):
        d = send["data"]
        model = d["payload"]["model"]
        advance(view)
        assert loc("select").input_value() == str(number)
        part(view, "Inputs", model)
        expect(loc(".walk-next")).to_contain_text("Response")
        texts = [
            m["content"] for m in d["payload"]["messages"] if isinstance(m.get("content"), str)
        ]
        assert loc(".walk-message").all_text_contents() == texts
        assert loc(".walk-message:visible").all_text_contents() == [t for t in texts if t]
        if number == 1:
            loc(".walk-jump").press("Enter")
            expect(
                view.get_by_text("Exact prompt", exact=False).filter(visible=True).last
            ).to_be_visible()
            assert view.evaluate(
                "e => e.contains(document.activeElement) && document.activeElement.tagName === 'SUMMARY'"
            )
            loc(".walk-parts button").last.click()
            part(view, "Changes", model)
            loc(".walk-back").click()
            part(view, "Response", model)
            loc(".walk-mode").click()
            assert loc(".walk-grid").is_visible()
            loc(".walk-mode").click()
            part(view, "Response", model)
            page.locator(".walk-controls button:not(.primary)").click()
            page.locator(".walk-controls button.primary").click()
            part(view, "Response", model)
            loc(".walk-back").press("Enter")
            part(view, "Inputs", model)
        if d["payload"].get("tools"):
            expect(view).to_contain_text("Native tool definitions")
        advance(view)
        part(view, "Response", model)
        linked = [
            e
            for e in events
            if e["submission"] == send["submission"] and e["data"].get("call") == d["call"]
        ]
        [reply] = [e["data"] for e in linked if e["kind"] == "receive"]
        if reply["content"]:
            assert loc(".walk-reply:visible").text_content() == reply["content"]
        if reply.get("tools"):
            assert json.loads(loc(".walk-tools").text_content()) == reply["tools"]
            for tool in reply["tools"]:
                expect(view).to_contain_text("Requested " + tool["function"]["name"])
        expect(loc(".walk-next")).to_contain_text("Changes")
        advance(view)
        part(view, "Changes", model)
        assert loc(".walk-local-format:visible").all_text_contents() == [
            check["evidence"] for check in local_checks(trace, d)
        ]
        for heading in (
            "Shared storage",
            "Other nodes",
            "Artifacts and records",
            "Resources and call records",
        ):
            expect(view).to_contain_text(heading)
        stop = events.index(sends[number]) if number < len(sends) else len(events)
        interval = events[events.index(send) : stop]
        assert loc(".walk-note:visible").all_text_contents() == [
            event["data"]["note"] for event in interval if event["kind"] == "note"
        ]
        for event in interval:
            if event["kind"] == "workspace" and event["data"].get("result", {}).get("shared"):
                expect(view).to_contain_text("Note shared")
        for e in linked:
            if e["kind"] == "tool_result" and (w := e["data"].get("write")):
                expect(view).to_contain_text(f"Write receipt · {w['path']} · {w['size']} bytes")
        if reply.get("summary_command"):
            expect(loc(".walk-summary-decision")).to_be_visible()
        if any(e["kind"] == "reply_command" for e in linked):
            expect(loc(".walk-rejected-text")).to_be_visible()
        if number == len(sends):
            expect(loc(".walk-next")).to_contain_text("Outcome")
    advance(view)
    expect(loc(".walk-title")).to_have_text("Outcome")
    if sends:
        loc(".walk-back").click()
        part(view, "Changes")
        advance(view)
    advance(view)
    expect(loc(".walk-title")).to_have_text("Original request")
    page.locator(".walk-controls button:not(.primary)").click()


def compare(page, trace, *, review_stop=False, summary_followup=None):
    view = open_stepper(page)
    sends = [e for e in trace["events"] if e["kind"] == "send"]
    assert view.locator(".walk-goal").all_text_contents() == [
        r["request"]["goal"] for r in trace["requests"]
    ]
    assert view.locator("option").count() == len(sends) + 2
    fits(view)
    for i, e in enumerate(sends, 1):
        advance(view)
        d = e["data"]
        [r] = [
            x["data"]
            for x in trace["events"]
            if x["kind"] == "receive"
            and x["submission"] == e["submission"]
            and x["data"]["call"] == d["call"]
        ]
        assert view.locator(".walk-message").all_text_contents() == [
            m["content"] for m in d["payload"]["messages"] if isinstance(m.get("content"), str)
        ]
        expect(view).to_contain_text(d["payload"]["model"])
        if r.get("model"):
            label = (
                "Requested and reported model · "
                if r["model"] == d["payload"]["model"]
                else "Reported · "
            )
            expect(view.locator(".walk-model")).to_contain_text(label + r["model"])
        if r["content"] is not None:
            assert view.locator(".walk-reply").text_content() == r["content"]
        local = local_checks(trace, d)
        expect(view.locator(".walk-local-format")).to_have_count(len(local))
        if local:
            expect(view.locator(".walk-local-format")).to_be_visible()
            expect(view).to_contain_text(local[0]["evidence"])
            expect(view).to_contain_text("No model reviewed this draft.")
        if r.get("summary_command"):
            expect(view.locator(".walk-grid + .walk-box > strong")).to_have_text("Summary rejected")
            expect(view.locator(".walk-grid + .walk-box + .walk-box > strong")).to_have_text(
                "What changed"
            )
            expect(view.locator(".walk-summary-decision")).to_contain_text("did not run")
            if summary_followup is not None:
                expect(view.locator(".walk-summary-next")).to_have_count(int(summary_followup))
            record = view.get_by_text("Model reply record", exact=True)
            record.press("Enter")
            assert json.loads(record.locator("..").locator("pre").text_content())["data"] == r
            fits(view)
            record.press("Enter")
        else:
            expect(view.locator(".walk-summary-decision,.walk-summary-next")).to_have_count(0)
        if any(
            e["kind"] == "reply_command" and e["data"]["call"] == d["call"] for e in trace["events"]
        ):
            expect(view.locator(".walk-rejected-text")).to_contain_text("rejected the mixed reply")
        else:
            expect(view.locator(".walk-rejected-text")).to_have_count(0)
        if r["tools"]:
            assert json.loads(view.locator(".walk-tools").text_content()) == r["tools"]
        assert view.locator("select").input_value() == str(i)
        if review_stop:
            [stop] = [x for x in trace["events"] if x["kind"] == "time_stop"]
            assert len(sends) == 1 and d["role"]["kind"] == "solve"
            for label in (
                "No native tool definitions",
                "Shared storage",
                "Other nodes",
                "Artifacts and records",
                "Resources and call records",
                "Check · NO VERDICT",
            ):
                expect(view).to_contain_text(label)
            row = view.locator(".walk-time-stop")
            expect(row).to_contain_text("verify · Intended model mock")
            expect(row).to_contain_text("queue estimate")
            expect(row).to_contain_text("Estimated work 0.375 s")
            expect(row).to_contain_text("Calls left including holds · 1")
            row.locator("summary").press("Enter")
            assert json.loads(row.locator("pre").text_content()) == stop
            expect(view.locator(".walk-next")).to_contain_text("Outcome")
        if d["role"]["kind"] == "verify":
            for record in trace["run_events"]:
                detail = json.loads(record["detail"])
                if (
                    record["type"] == "check"
                    and detail["attempt"] + "-review" == d["role"]["attempt"]
                ):
                    expect(view).to_contain_text("Check · " + detail["verdict"])
        payload = view.get_by_text("Full recorded request and settings", exact=True)
        payload.press("Enter")
        assert json.loads(payload.locator("..").locator("pre").text_content()) == d["payload"]
        fits(view)
        payload.press("Enter")
        if d["role"].get("task"):
            expect(view).to_contain_text(d["role"]["task"])
        fits(view)
    advance(view)
    expect(view.locator(".walk-title")).to_have_text("Outcome")
    if review_stop:
        expect(view.locator(".walk-time-stop")).to_contain_text("Controller stopped this turn")
    if (trace["result_manifest"].get("publication") or {}).get("current"):
        expect(view).to_contain_text("Current publication recorded.")
        expect(view).not_to_contain_text("No current publication")
    else:
        expect(view).to_contain_text("No current publication")
    for result in trace["results"]:
        for path in result["files"]:
            expect(view).to_contain_text(path)
    if len(sends):
        view.locator(".walk-back").press("Enter")
        assert view.locator("select").input_value() == str(len(sends))
    page.locator(".walk-controls button:not(.primary)").press("Space")
    assert page.url.endswith("/#board")
    return len(sends)


def feed(page, url, traces):
    # Serve only copies of local records to an otherwise empty disposable board.
    current = [traces[0]]

    def send(route):
        assert route.request.post_data_json == dict(key=current[0]["id"])
        route.fulfill(json=current[0])

    page.route(
        "**/api/submissions",
        lambda route: route.fulfill(
            json=[{k: t[k] for k in ("id", "created", "status", "run_id")} for t in traces]
        ),
    )
    page.route("**/api/submission", send)
    history(page, url)

    def choose(t):
        current[0] = t
        page.locator('select[name="submission"]').select_option(t["id"])
        expect(page.locator("#draft-trace h4").first).to_contain_text(t["id"])

    return choose


def archives(page, url, folder):
    traces = []
    for group in ("ordinary-return", "paired-return"):
        for path in sorted((folder / group).glob("*.tar.gz")):
            with tarfile.open(path) as tar:
                for name in tar.getnames():
                    if name.endswith("/captures/first/trace.json"):
                        traces.append(json.load(tar.extractfile(name)))
    assert len(traces) == 24 and len({t["id"] for t in traces}) == 24
    choose = feed(page, url, traces)
    count = 0
    for i, t in enumerate(traces):
        if i:
            choose(t)
        count += compare(page, t)
    assert count == 47
    print(len(traces), count, "archived submissions and calls", flush=True)


def exercise(browser, folder, width):
    from tests.test_decisions import question

    with (
        patch("myrmia.workers.openai_compat._post_json") as post,
        patch(
            "myrmia.documents._get_json",
            return_value=dict(model_alias="mock", default_generation_settings=dict(n_ctx=32768)),
        ),
    ):
        state = folder / "state"
        with Client(state, repair_limit=0) as client:
            worker = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
            project = folder / "project"
            project.mkdir()
            out, files = nested_outputs(client, worker, project, post)
            assert out.status == "completed", out.snapshot()["run"]["error"]
            post.side_effect = [
                reply(text)
                for text in [
                    'MYRMIA {"note":"compare metres"}',
                    PLAN,
                    'MYRMIA {"note":"check 40 > 10"}',
                    "40 m is taller.",
                    'MYRMIA {"notes":0}',
                    "PASS",
                ]
            ]
            note = client.submit_prompt(
                "Compare 40m to 10 m, state which is taller and explain.",
                worker=worker,
                max_calls=6,
            ).wait(6)
            assert note.status == "completed"
            nested = out.submission_trace()
            trace = note.submission_trace()
            post.side_effect = [reply('Hello\nMYRMIA {"note":"tentative"}')]
            mixed = client.submit_prompt(
                "Write greeting.txt.", worker=worker, max_calls=3, plan=False
            ).wait(6)
            assert mixed.status == "failed" and not mixed.artifacts()
            rejected = mixed.submission_trace()
            assert any(e["kind"] == "reply_command" for e in rejected["events"])
            post.side_effect = [reply(question("change", "Group by month?"))]
            run = client.submit_prompt(
                "List entries. Ask before grouping.", worker=worker, max_calls=4, plan=False
            ).wait(6)
            assert run.status == "failed"
            sid = run.id
        with Client(state, repair_limit=0) as client, client.board() as url:
            page = browser.new_page(viewport=dict(width=width, height=850))
            page.set_default_timeout(6000)
            errors = []
            writes = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.on(
                "request",
                lambda req: (
                    writes.append(req.url)
                    if req.method == "POST"
                    and not req.url.endswith(("/submission", "/submissions"))
                    else None
                ),
            )
            streams = []
            original = Handler.stream

            def observed(handler):
                streams.append(handler.connection)
                return original(handler)

            with patch.object(Handler, "stream", observed):
                history(page, url)
                expect(page.locator("#connection")).to_have_class("live")
            run = client.run(sid)
            [pending] = run.submission_trace()["pending"]
            field = page.get_by_label("Group by month?")
            field.fill("Keep this answer unsent.")
            view = open_stepper(page)
            advance(view)
            expect(view).to_contain_text("Decision history")
            assert field.input_value() == "Keep this answer unsent."
            # Cut the existing notifications stream while the dialogue stays open.
            expect(page.locator("#connection")).to_have_class("live")
            streams[-1].shutdown(socket.SHUT_RDWR)
            expect(page.locator("#connection")).to_have_text("Reconnecting…", timeout=10000)
            expect(page.locator("#connection")).to_have_text("Local controller", timeout=10000)
            expect(view.locator(".walk-title")).to_be_focused()
            assert field.input_value() == "Keep this answer unsent."
            assert view.locator("select").input_value() == "1"
            assert not writes, writes
            post.side_effect = [reply("Monthly"), reply("PASS")]
            run.respond(pending["id"], "Give a brief summary.", decision="revise").wait(6)
            assert run.status == "completed"
            summary = page.locator("#draft-trace > summary")
            summary.press("Enter")
            expect(page.locator("#draft-trace")).not_to_have_attribute("open", "")
            summary.press("Enter")
            expect(page.locator("#draft-trace [class=walk-title]")).to_have_count(0)
            expect(field).to_have_count(0)
            page.locator(".walk-controls .primary").wait_for()
            view = open_stepper(page)
            assert view.locator("select").input_value() == "0"
            advance(view)
            expect(view).to_contain_text("Caller response")
            expect(view).to_contain_text("Decision applied")
            assert not field.count()
            select = page.locator('select[name="submission"]')
            for sample in [rejected, trace, nested]:
                select.select_option(sample["id"])
                expect(page.locator("#draft-trace h4").first).to_contain_text(sample["id"])
                focused_calls(page, sample)
                compare(page, sample)
                if sample is rejected:
                    assert client.trace(sample["id"]) == sample
                    continue
                view = open_stepper(page)
                if sample is trace:
                    view.locator("select").select_option("3")
                    expect(view).to_contain_text("Note shared")
                    view.locator("select").select_option("5")
                    expect(view).to_contain_text("Notes returned")
                else:
                    view.locator("select").select_option("1")
                    expect(view).to_contain_text("Native tool definitions")
                    expect(view).to_contain_text("Write receipt")
                    view.locator("select").select_option("4")
                    view.locator(".walk-downloads").press("Enter")
                    expect(page.locator(".walk-return")).to_be_focused()
                    group = page.locator(".walk-destination").filter(has_text="Current publication")
                    group.locator("summary").press("Space")
                    for a in group.locator("a").all():
                        with page.expect_download() as dl:
                            a.press("Enter")
                        assert (
                            dl.value.path().read_bytes()
                            == files[a.text_content().split("/", 2)[2]].encode()
                        )
                        dl.value.delete()
                    page.locator(".walk-return").press("Space")
                    expect(view.locator(".walk-title")).to_have_text("Outcome")
                assert client.trace(sample["id"]) == sample
            assert not errors and not writes, (errors, writes)
            page.close()
            print(width, "restarted records, note, decision, reconnect and downloads", flush=True)


def timing(page, url, folder):
    from tests.test_time_stop import refused_review

    actual = refused_review(folder / "refused", shared=True, queued=True)
    earlier = dict(
        id=1,
        kind="time_stop",
        submission="prior",
        data=dict(
            stage="queue",
            role=dict(kind="draft", model="earlier"),
            reason="occupied",
            remaining_s=1,
            first_free_s=1,
            save_s=0.02,
        ),
    )
    empty = dict(
        id="prior",
        status="stopped",
        created=1,
        run_id=None,
        events=[earlier],
        request=dict(goal="Earlier"),
        files=[],
        tasks=[],
        results=[],
    )
    a = dict(kind="solve", model="worker", task="left", attempt="a")
    b = dict(kind="solve", model="worker", task="right", attempt="b")
    c = dict(kind="solve", model="worker", task="third", attempt="c")
    model = '<i id="unlikely">older</i>'
    decision = dict(
        stage="service",
        reason="search_exhausted",
        finish_s=8,
        remaining_s=7,
        save_s=0.14,
        role=dict(c, model=model),
    )
    continued = dict(
        empty,
        id="new",
        status="completed",
        events=[earlier]
        + [
            dict(id=i, kind=kind, submission="new", data=data)
            for i, (kind, data) in enumerate(
                [
                    ("send", dict(call="left", role=a, payload={})),
                    ("send", dict(call="right", role=b, payload={})),
                    ("time_stop", decision),
                    ("receive", dict(call="right", role=b, content="Done")),
                    ("receive", dict(call="left", role=a, content="Also done")),
                    ("send", dict(call="again", role=c, payload={})),
                    ("receive", dict(call="again", role=c, content="Recovered")),
                ],
                2,
            )
        ],
    )
    parallel = dict(
        empty,
        id="parallel",
        events=[
            dict(
                id=1,
                submission="parallel",
                kind="time_stop",
                data=dict(
                    decision,
                    reason="forecast_miss",
                    remaining_s=10,
                    save_s=0.2,
                    finish_s=9.9,
                ),
            )
        ],
    )
    choose = feed(page, url, [actual, empty, continued, parallel])
    compare(page, actual, review_stop=True)
    choose(empty)
    empty_view = open_stepper(page, focused=True)
    advance(empty_view)
    expect(empty_view.locator(".walk-title")).to_have_text("Outcome")
    empty_view.locator(".walk-back").click()
    expect(empty_view.locator(".walk-title")).to_have_text("Original request")
    page.locator(".walk-controls button:not(.primary)").click()
    view = open_stepper(page)
    expect(view).to_contain_text("No send recorded")
    expect(view.locator(".walk-time-stop")).to_contain_text("Estimated wait for a slot")
    advance(view)
    expect(view.locator(".walk-time-stop")).to_contain_text("earlier")
    page.locator(".walk-controls button:not(.primary)").press("Space")
    choose(continued)
    view = open_stepper(page)
    expect(view.locator(".walk-time-stop")).to_contain_text("Submission prior")
    advance(view)
    assert not view.locator(".walk-time-stop").count()
    advance(view)
    row = view.locator(".walk-time-stop")
    for text in (
        "service estimate",
        "Task third",
        "Attempt c",
        model,
        "search limit",
        "Submission new · event 4",
    ):
        expect(row).to_contain_text(text)
    assert not page.locator("#unlikely").count()
    assert (
        not view.locator(".walk-box")
        .filter(has_text="What changed")
        .locator(".walk-time-stop")
        .count()
    )
    fits(view)
    advance(view)
    expect(view.locator(".walk-reply")).to_have_text("Recovered")
    advance(view)
    expect(view).to_contain_text("Submission completed")
    expect(view.locator(".walk-time-stop")).to_contain_text("Submission new")
    assert "Submission prior" not in view.inner_text()
    fits(view)
    page.locator(".walk-controls button:not(.primary)").press("Space")
    choose(parallel)
    view = open_stepper(page)
    row = view.locator(".walk-time-stop")
    expect(row).to_contain_text("Parallel work and saving exceed the time left")
    expect(row).to_contain_text("9.9 s · Saving allowance 0.2 s")
    fits(view)


def summaries(page, url):
    from tests.test_document_format import LIST, BODY, PASS, run_case

    t = run_case(['MYRMIA {"list":0}', LIST, BODY, PASS], 13)
    [rejection] = [
        json.loads(e["detail"])
        for e in t["run_events"]
        if e["type"] == "check" and json.loads(e["detail"]).get("local_format")
    ]
    assert (
        rejection["draft_call"]
        == [e["data"]["call"] for e in t["events"] if e["kind"] == "send"][-3]
    )
    feed(page, url, [t])
    focused_calls(page, t)
    assert compare(page, t) == 13
    page.unroute_all()
    page.goto("about:blank")

    from tests.test_summary_command import EXAMPLE, GOOD, HEADED, SummaryCommands

    for pool, limit, command in (
        (False, 12, HEADED),
        (True, 13, HEADED),
        (True, 12, HEADED),
        (False, 12, EXAMPLE),
        (True, 12, EXAMPLE),
    ):
        t = SummaryCommands().run_trial([command] + GOOD, limit, pool)
        funded = limit == 12 + pool
        assert bool(t["result_manifest"]["publication"]) == funded
        feed(page, url, [t])
        focused_calls(page, t)
        assert compare(page, t, summary_followup=funded) == (12 if funded else 1)
        page.unroute_all()
        page.goto("about:blank")

    # Independent display controls. Identical words alone do not link two calls.
    role = dict(task="a", attempt="x", kind="solve", model="test")
    events, expected = [], []

    def put(kind, call, **data):
        events.append(dict(id=len(events) + 1, kind=kind, data=dict(call=call, **data)))

    for case in ("overlap", "other", "parent", "duplicate", "missing", "untagged", "not_sent"):
        first, second = case + "1", case + "2"
        put("send", first, role=role, payload={})
        receipt = dict(role=role, content=HEADED, summary_command=case != "untagged")
        if case not in ("missing", "overlap"):
            put("receive", first, **receipt)
        if case == "duplicate":
            put("receive", first, **receipt)
        messages = [dict(role="assistant", content=HEADED), dict(role="user", content="Retry")]
        put(
            "send",
            second,
            role=dict(role, task="b") if case == "other" else role,
            pool_parent="other" if case == "parent" else first,
            payload=dict(messages=messages),
        )
        if case == "overlap":
            put("receive", first, **receipt)
        put("not_sent" if case == "not_sent" else "receive", second, content="ok")
        expected.extend([case not in ("duplicate", "missing", "untagged"), False])
    trace = dict(
        id="summary",
        created=1,
        status="active",
        run_id="r",
        request=dict(goal="Example"),
        files=[],
        tasks=[],
        events=events,
        results=[],
        run_events=[],
    )
    feed(page, url, [trace])
    view = open_stepper(page)
    for decision in expected:
        advance(view)
        expect(view.locator(".walk-summary-decision")).to_have_count(int(decision))
        expect(view.locator(".walk-summary-next")).to_have_count(0)
        fits(view)


def shapes(page, url):
    """Synthetic display controls for incomplete and interleaved streams."""
    events = []

    def put(kind, call=None, sub="current", **fields):
        events.append(
            dict(id=len(events) + 1, kind=kind, submission=sub, data=dict(call=call, **fields))
        )

    marker = '<b id="unlikely">héllo</b>'
    a = dict(task="a", attempt="ax", kind="solve", model="first")
    b = dict(task="b", attempt="bx", kind="solve", model="second")
    put("error", sub="before", message="Earlier draft failed")
    put("assignment", sub="before", fields=dict(subtasks=[{"title": "Intake"}]))
    put(
        "send",
        "classifier",
        sub="before",
        role=dict(kind="classifier"),
        payload=dict(prompt=marker, model="helper"),
    )
    put("receive", "classifier", sub="before", model="helper", content="B")
    put(
        "send",
        "classifier",
        role=dict(kind="classifier"),
        payload=dict(prompt="Revised", model="helper"),
    )
    put("receive", "classifier", model="helper", content="C")
    payload = dict(
        system="One system message",
        messages=[
            dict(
                role="user", content=[dict(type="text", text='{"files":[[0,"source",24,"text"]]}')]
            ),
            dict(role="assistant", content=[dict(type="tool_use", name="read")]),
            dict(role="user", content=[dict(type="tool_result", content="raw text")]),
            dict(
                role="user",
                content='{"id":0,"start":7,"text":"é","cells":true,"view":"notebook"}\nFinal call. No more tools.',
            ),
        ],
    )
    put("send", "1", role=a, payload=payload)
    put("send", "2", role=b, payload=dict(messages=[]))
    put("assignment", fields=dict(subtasks=[{"title": "Review"}]))
    put("owner_context", role=b, included=True)
    put("receive", "2", role=b, content="MYRMIA {}", model="different", identity="different")
    put("workspace", role=b, command="MYRMIA {}", result=dict(error="Missing instruction"))
    put("receive", "1", role=a, content="MYRMIA {}", model="first", identity="match")
    put("workspace", role=a, command="MYRMIA {}", result=dict(pending=True))
    put("send", "3", role=a, payload={})
    put("pool", "3", previous_call="1", role=a, decision="note cancelled")
    put("transport_error", "3", error="Timed out")
    for cid, kind in enumerate(["not_sent", "omitted", "malformed", None], 4):
        put("send", str(cid), role=a, payload=dict(omitted="image or credential"))
        if kind:
            put(kind, str(cid), identity="different")
    put("send", "8", role=b, payload={})
    put("receive", "8", role=b, content="do not assign")
    put("receive", "8", role=b, content="duplicate")
    put("send", "9", role=dict(task="a", attempt="slot-review", kind="verify"), payload={})
    put("receive", "9", content="PASS")
    put("send", "10", role=dict(kind="classifier"), payload={"messages": [None]})
    put("not_sent", "10", role=dict(kind="classifier"))
    put("transport_error", "10", error="NotSent")
    put("send", "11", role=b, payload=dict(messages=[]))
    put(
        "receive",
        "11",
        role=b,
        withheld="inline_reasoning",
        finish="withheld",
        native_finish="stop",
        usage=dict(completion_tokens=805),
    )
    trace = dict(
        id="current",
        created=1,
        status="active",
        run_id="r",
        request=dict(goal="Updated"),
        requests=[
            dict(id="before", request=dict(goal=marker)),
            dict(id="current", request=dict(goal="Updated")),
        ],
        files=[],
        tasks=[],
        events=events,
        results=[
            dict(task="a", version=version, files=[version + ".txt"], event="artifact_version")
            for version in ["slot-review", "writer"]
        ],
        run_events=[
            dict(
                id=1,
                task_id="a",
                type="retest_started",
                detail=json.dumps(dict(slot="slot-review", attempt="writer")),
            )
        ],
    )
    feed(page, url, [trace])
    view = open_stepper(page, focused=True)
    expect(view.locator(".walk-assigned")).to_contain_text("Intake")
    advance(view)
    expect(view.locator(".walk-prompt")).to_be_visible()
    assert not page.locator("#unlikely").count()
    view.locator("select").select_option("3")
    expect(view.locator(".walk-system")).to_be_visible()
    assert len(view.locator(".walk-message:visible").all()) == 4
    view.locator(".walk-parts button").last.click()
    assert not view.locator(".walk-assigned").count()
    expect(view).to_contain_text("Note pending")
    advance(view)
    advance(view)
    expect(view.locator(".walk-model")).to_contain_text("Identity different")
    advance(view)
    expect(view.locator(".walk-assigned li")).to_have_text("Review")
    expect(view).to_contain_text("Operation failed")
    assert "Note pending" not in view.text_content()
    view.locator("select").select_option(str(view.locator("option").count() - 2))
    advance(view)
    expect(view).to_contain_text("Myrmia withheld")
    assert not view.locator(".walk-reply,.walk-tools").count()
    view.locator("select").select_option("0")
    view.locator(".walk-mode").click()
    assert view.locator(".walk-goal").all_text_contents() == [marker, "Updated"]
    advance(view)
    assert view.locator(".walk-prompt").text_content() == marker
    assert view.locator(".walk-reply").text_content() == "B"
    advance(view)
    assert view.locator(".walk-reply").text_content() == "C"
    advance(view)
    for text in (
        "One system message",
        "tool_result",
        "tool_use",
        "notebook · cells · [7, 9)",
        "No more tools.",
        "Note pending",
        "note cancelled · previous call",
        "File listing",
    ):
        expect(view).to_contain_text(text, use_inner_text=False)
    assert not view.locator(".walk-assignment,.walk-context").count()
    assert "second" in view.locator(".walk-following").inner_text()
    assert "Operation failed" not in view.text_content()
    view.evaluate("el=>el.querySelectorAll('details').forEach(d=>d.open=true)")
    fits(view)
    advance(view)
    assert "1 subtask" in view.locator(".walk-assignment").inner_text()
    assert "included" in view.locator(".walk-context").inner_text()
    assert "Assignment" not in view.locator(".walk-row").nth(1).inner_text()
    expect(view).to_contain_text("Operation failed")
    assert "Note pending" not in view.text_content()
    for text in (
        "Transport error",
        "Not sent",
        "Response omitted",
        "Malformed response",
        "No matching terminal",
        "Ambiguous link",
    ):
        advance(view)
        expect(view).to_contain_text(text)
        if text == "Malformed response":
            expect(view).to_contain_text("Identity different")
        assert not view.locator(".walk-reply").count()
    advance(view)
    for path in ("slot-review.txt", "writer.txt"):
        expect(view).to_contain_text(path)
    advance(view)
    expect(view).to_contain_text("Not sent")
    expect(view).to_contain_text("Unrecognized message")
    advance(view)
    expect(view).to_contain_text("Myrmia withheld the reply and tool requests")
    expect(view).to_contain_text("Service finish · stop")
    expect(view).to_contain_text("Reported usage")
    assert not view.locator(".walk-reply,.walk-tools").count()
    advance(view)
    assert (
        not page.locator("#unlikely").count() and "Earlier draft failed" not in view.text_content()
    )


def main():
    with (
        TemporaryDirectory() as tmp,
        patch.dict("os.environ", HOME=tmp, MYRMIA_STATE=tmp + "/empty", MYRMIA_OPENJEV="off"),
        sync_playwright() as engine,
        closing(chromium(engine)) as browser,
    ):
        for width in (390, 1280):
            page = browser.new_page(viewport=dict(width=width, height=820))
            page.set_default_timeout(4000)
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            with Client(Path(tmp) / str(width)) as client, client.board() as url:
                if "--archives" in sys.argv:
                    archives(page, url, Path(sys.argv[-1]))
                page.unroute_all()
                page.goto("about:blank")
                timing(page, url, Path(tmp) / str(width))
                page.unroute_all()
                page.goto("about:blank")
                shapes(page, url)
                page.unroute_all()
                page.goto("about:blank")
                summaries(page, url)
            assert not errors, errors
            page.close()
            exercise(browser, Path(tmp) / str(width), width)


if __name__ == "__main__":
    main()
