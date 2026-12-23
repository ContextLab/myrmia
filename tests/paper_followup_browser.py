"""Verify every recorded message, operation, handoff and outcome offline."""

import json
from contextlib import closing
from pathlib import Path

from playwright.sync_api import sync_playwright

from benchmarks.field_return.report import rows
from benchmarks.long_papers.followup import PAGE, observations, render
from tests.browser_runtime import chromium


def check(browser, width, records, *, live=False, trial_page=None):
    page = browser.new_page(
        viewport={"width": width, "height": 820}, offline=True, accept_downloads=True
    )
    page.set_default_timeout(4000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "request", lambda r: None if r.url.startswith(("file:", "blob:")) else errors.append(r.url)
    )
    loc = page.locator
    from benchmarks.long_papers import live_reader

    url = (trial_page or (live_reader.PAGE if live else PAGE)).as_uri()

    def at(key, i):
        loc(f'article[data-position="{key}/{i}"]').wait_for()
        assert not errors, errors
        assert loc("#step").input_value() == str(i) and loc("#example").input_value() == key
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"), (key, i, width)

    if trial_page:
        assert live
    elif live:
        page.goto(url + "#0-A/12")
        at("0-A", 12)
        loc("button", has_text="Go to writer · call 10").press("Enter")
        at("0-A", 10)
        page.go_back()
        at("0-A", 12)
        assert "NO VERDICT" in loc(".result-line").inner_text()
        loc("nav button").first.click()
        at("0-A", 11)
        page.goto(url + "#0-P/8")
        at("0-P", 8)
        assert "No operation ran" in loc(".result-line").inner_text()
        page.goto(url + "#0-D/1")
        at("0-D", 1)
        if width >= 1000:
            for selector in (".identity", ".snippet", ".reply-body", ".result-line"):
                bounds = loc(selector).bounding_box()
                assert bounds["y"] + bounds["height"] < loc("nav").bounding_box()["y"]
    else:
        page.goto(url + "#3-A/12")
        at("3-A", 12)
        loc("nav button").first.press("Enter")
        at("3-A", 11)
        page.go_back()
        at("3-A", 12)
        page.goto(url + "#3-B/7")
        loc("button", has_text="Failed local check · call 6").click()
        at("3-B", 6)
        page.goto(url + "#5-B/8")
        at("5-B", 8)
        assert "No operation ran." in loc("article").inner_text()
    page.goto(url + "#0-D/999")
    at("0-D", 0)
    calls = downloads = 0
    for key, row in records.items():
        page.goto(url + "#" + key + "/0")
        at(key, 0)
        if row.get("status"):
            assert row["status"] in loc("article").inner_text()
            if row.get("stop"):
                assert str(row["stop"]["started"]) + " calls started" in loc("article").inner_text()
            assert not loc(".primary, .goal, .answer, .snippet").count()
            continue
        direct = row["arm"] == "D"
        d = row["data"]
        source = row["source"]
        text = source["inputs"]["paper.txt"]
        assert loc(".goal").text_content() == source["prompt"]
        assert loc(".file").text_content() == text
        for i in range(d["calls"]):
            title = "Direct Qwen" if direct else d["steps"][i]["title"]
            assert loc("nav .primary").text_content() == f"Next · {title} · Call {i + 1} →"

            loc("nav .primary").press("Enter")
            at(key, i + 1)
            calls += 1
            if direct:
                payload = d["record"]["payload"]
                reply = d["record"]
                assert loc(".identity").inner_text().find(d["reported_model"]) >= 0
                assert "Full paper inline" in loc(".flow").inner_text()
            else:
                t = d["trace"]
                s = d["steps"][i]
                group = t["events"][slice(*s["span"])]
                [send] = rows(group, "send")
                [reply] = rows(group, "receive")
                payload = send["payload"]
                assert reply["model"] in loc(".identity").inner_text()
                for k in ("task", "attempt"):
                    if send["role"].get(k):
                        assert send["role"][k] in loc(".identity").inner_text()
                ranges = []
                part = d["flow"][i]["passage"]
                if part and part["message"]:
                    ranges.append((part["start"], part["end"]))
                ranges.extend((a, b) for _, a, b, _, _ in s["ranges"])
                assert loc(".range").all_text_contents() == [
                    text.encode()[a:b].decode() for a, b in ranges
                ]
                assert loc(".linked-summary").all_text_contents() == [
                    d["drafts"][x["path"]] for x in d["flow"][i]["children"] if x["message"]
                ]
                assert loc(".excerpt").all_text_contents() == [
                    x["text"] for x in d["flow"][i]["ranked"]
                ]
                if trial_page:
                    local = [
                        json.loads(e["detail"])
                        for e in t["run_events"]
                        if e["type"] == "check"
                        and json.loads(e["detail"]).get("draft_call") == send["call"]
                    ]
                    if local:
                        assert "Local JSON check rejected" in loc(".result-line").inner_text()
                        assert local[0]["evidence"] in loc(".flow").text_content()
                    if s.get("local_failure"):
                        if send["role"]["kind"] == "repair" and not d["flow"][i]["node"]:
                            snippet = loc(".snippet").text_content()
                            assert snippet.startswith("Local format feedback (")
                            loc(".preview-link").click()
                            assert page.evaluate("window.getSelection().toString()") == snippet
                        button = page.get_by_text(
                            f"Failed local check · call {s['local_failure']}", exact=True
                        )
                        button.evaluate("e => e.click()")
                        at(key, s["local_failure"])
                        page.go_back()
                        at(key, i + 1)
                if send["role"]["kind"] == "verify":
                    assert (
                        loc(".draft").text_content()
                        == rows(t["events"], "receive")[s["review_of"] - 1]["content"]
                    )
                    if trial_page:
                        target = s["review_of"]
                        loc("button", has_text=f"Go to writer · call {target}").press("Enter")
                        at(key, target)
                        page.go_back()
                        at(key, i + 1)
                effects = loc(".flow section").last
                actual = effects.text_content()
                assert all(line in actual for lines in s["changes"].values() for line in lines)
                assert json.loads(effects.locator("details pre").nth(-2).text_content()) == group
                assert json.loads(effects.locator("details pre").last.text_content()) == [
                    e for e in t["run_events"] if e["id"] in s["controller"]
                ]
                [service] = rows(group, "service")
                assert f"{service['elapsed_s']:.3f} s" in actual
                assert "undefined" not in loc(".flow").inner_text()
                assert json.loads(loc(".trace pre").last.text_content()) == s["context"]
                assert json.loads(loc(".trace pre").nth(1).text_content()) == send["balance"]
                if allocations := rows(group, "allocation"):
                    assert (
                        json.loads(effects.locator("details pre").first.text_content())
                        == allocations
                    )
                for op in rows(group, "workspace"):
                    assert op in [
                        json.loads(x) for x in effects.locator("details pre").all_text_contents()
                    ]

                assert s["allowance"]["role"] == send["role"]
            assert json.loads(loc(".trace pre").first.text_content()) == payload
            expected_reply = reply
            if direct:
                expected_reply = {k: reply[k] for k in ("content", "tools", "finish", "usage")}
                expected_reply["model"] = d["reported_model"]
            assert json.loads(loc(".reply details pre").text_content()) == expected_reply
            assert loc(".message").all_text_contents() == [
                m["content"] for m in payload["messages"]
            ]
            if live:
                assert loc(".snippet").text_content() in payload["messages"][-1]["content"]
                assert "undefined" not in loc("article").inner_text()
                assert loc(".result-line").inner_text()
                assert (
                    "Protected planning" in loc(".route").first.text_content()
                    if row["arm"] == "P"
                    else True
                )
            assert loc(".answer").text_content() == reply["content"]
            assert loc(".arguments").all_text_contents() == [
                tool["function"]["arguments"] for tool in reply.get("tools") or []
            ]
            if i == 0:
                loc(".transcript summary").press("Space")
                at(key, i + 1)
                loc(".transcript summary").press("Space")
        assert loc("nav .primary").text_content() == "Next · Caller outcome →"
        loc("nav .primary").press("Enter")
        at(key, d["calls"] + 1)
        if direct or (trial_page and d["returned"] is not None):
            expected = d["record"]["content"] if direct else d["returned"]
            with page.expect_download() as download:
                loc("a[download]").click()
            assert Path(download.value.path()).read_bytes() == expected.encode()
            downloads += 1
        else:
            assert not loc("a[download]").count()
            assert d["error"] in loc("article").inner_text()
            if (d["trace"]["run"] or {}).get("error"):
                assert d["trace"]["run"]["error"] in loc("article .prompt").first.text_content()
    assert not errors, errors
    if trial_page:
        completed = [r for r in records.values() if "data" in r]
        assert calls == sum(r["data"]["calls"] for r in completed)
        assert downloads == sum(r["score"]["returned"] for r in completed)
    else:
        assert (calls, downloads) == ((50, 2) if live else (166, 6))
    page.close()
    print(width, calls, "calls", downloads, "downloads")


def controls(browser, records):
    from copy import deepcopy

    def display(data):
        page = browser.new_page(offline=True)
        page.set_content(render(data))
        return page

    page = display({})
    assert "No recorded assignments" in page.locator("article").inner_text()
    page.close()
    data = {"0-A": {"arm": "A", "status": "quarantined"}, "0-D": records["0-D"]}
    page = display(data)
    assert "quarantined" in page.locator("article").inner_text()
    assert not page.locator(".goal, .primary").count()
    page.locator("#example").select_option("0-D")
    page.locator(".goal").wait_for(timeout=3000)
    page.close()
    for variant, label in [
        ({"withheld": True}, "withheld"),
        ({}, "No response text"),
        ({"tools": [{"function": {"name": "test", "arguments": "{}"}}]}, "Tool requests only"),
    ]:
        row = deepcopy(records["0-A"])
        rows(row["data"]["trace"]["events"], "receive")[0].update(content=None, **variant)
        page = display({"0-A": row})
        page.locator(".primary").click(timeout=3000)
        assert label in page.locator(".reply").inner_text(timeout=3000)
        page.close()


if __name__ == "__main__":
    records = observations()
    assert PAGE.read_bytes() == render(records).encode()
    with sync_playwright() as engine, closing(chromium(engine)) as browser:
        controls(browser, records)
        for width in (390, 1280):
            check(browser, width, records)
