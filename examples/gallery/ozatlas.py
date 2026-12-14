"""Index fourteen Oz novels, build two local model pages, and replay their checks.

Run ``python -m examples.gallery.ozatlas PATH`` with a local LM Studio model.
An empty PATH starts live inference. Use ``--replay`` to require existing
responses and check the generated pages without contacting any model.
"""

import argparse
from pathlib import Path
import hashlib
import json
import os
import re
import time

from examples.books import novels
from examples.oz.prepare import EDITIONS
from myrmia import Client, LM_STUDIO, WorkerRequest, webplan
from myrmia.artifacts import apply_edits, html_document
from myrmia.browser import CSP, URL
from myrmia.workers.openai_compat import OpenAICompatWorker

MODEL = "qwen/qwen4-35b-a3b"
NAMES = ("Dorothy", "Ozma", "Scarecrow", "Toto", "Glinda", "Tin Woodman")

BRIEF = """Build Oz Atlas, an offline interactive literary concordance of L. Frank Baum's 14 Oz novels. Return one self-contained HTML file with inline CSS and vanilla JS, no external assets. Aim for a jewel-like illustrated library catalog: dark evergreen, luminous jade mosaic, warm ivory, brass, serif type, elegant compass ornament, tiny letterspaced labels. Make a beautiful dense dashboard that fits a 870px wide preview and phones.
Python supplies window.oz before scripts: {names:array of six character names, books:array of 14 objects {title:string,url:source URL,chapters:array of objects {title:string,n:array of six integer exact name counts,q:array of six real excerpt strings, empty for no mention}}}. All arrays zero-based. Do not generate data.
Use select #person (options values 0..5) default Dorothy. Display series total #total for selected name. Draw a heatmap of 14 labeled book rows and up to 30 chapter cells per row. Use button.cell for each actual chapter (341), intensity by count, hover titles, clear selected outline. Show each book's numeric total and proportional bar for comparison. Click any cell to display book and chapter numbers and titles, count, its actual q excerpt with name highlighted via mark, and link to book.url. Handle zero mentions. Start on book 1 chapter 1. Add #search input for literal case-insensitive search within selected name's EXCERPTS only. Dim nonmatches and auto-select first match. Highlight a matching phrase, show No matches for nonsense. Changing name clears search and selects its first mention. Keep heatmap and passage together, label scope honestly. Return ONLY HTML. Compact code within 2100 tokens."""

SHELL = """<header><div class="seal">✧</div><div><small>L. FRANK BAUM · 1900–1920</small><h1>Oz Atlas</h1></div><div class="stat"><b id="total"></b><small> NAME MENTIONS</small></div></header>
<section class="tools"><select id="person" aria-label="Character"></select><input id="search" type="search" aria-label="Search excerpts" placeholder="Search excerpts…"></section>
<section class="atlas"><small>14 BOOKS · 341 CHAPTERS &nbsp; ◇ &nbsp; DARK TO LIGHT BY FREQUENCY</small><div id="map"></div></section>
<article id="reading" aria-live="polite"></article>
<footer>Exact names in chapter text · One excerpt per matching chapter · Source editions via Project Gutenberg</footer>"""

CONTRACT = (
    """Use this supplied body structure, already present before scripts:
"""
    + SHELL
    + """
The JS worker fills #map with 14 div.row, each contains span.book (full title), div.cells (up to 30 button.cell), div.bar (child i with inline percentage width), b.sum. JS sets each cell's inline CSS custom property --v to 0..1 relative intensity, .selected on active, .dim on filtered. JS fills #reading with small (book/chapter number and count), h2 (title), blockquote (excerpt with mark), a (book source, target=_blank rel=noopener)."""
)

ROLES = {
    "design": CONTRACT
    + """
Deliver CSS ONLY, no tags, under 1100 tokens. Use color-mix with calc(var(--v) * 100%) for luminous cell fills. Fit header, tools, map (rows around 19px) and passage in 755px. Ellipsize book names, use grid-template-columns for .row and a 30-column .cells grid, min-width:0. Very narrow phones should retain all columns with abbreviated labels. Add distinctive ornament, tactile selected state, serif reading card.""",
    "interaction": CONTRACT
    + """
Deliver JavaScript ONLY, no tags, under 1450 tokens. Use an IIFE. Follow the exact supplied structure. Never generate CSS except --v and bar widths. Use textContent and DOM nodes, never interpolate user or excerpt text as HTML. Handle literal searches including [ without regex errors. Reset selection on each search. Include full book and chapter info in the reading panel. Format counts as plain integers.""",
}


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def request(role, folder, model):
    system = webplan.SYSTEM if role == "planner" else ""
    prompt = BRIEF + (
        "\n\nYOUR ASSIGNMENT OVERRIDES THE OUTPUT FORMAT. " + ROLES[role] if role in ROLES else ""
    )
    path = folder / f"{role}.json"
    if path.exists():
        old = json.loads(path.read_text())
        if old["prompt"] != prompt or old["system"] != system or old["model"] != MODEL:
            raise ValueError("Use a fresh output folder for changed prompts")
        if old.get("error") and role != "planner":
            raise RuntimeError(old["error"])
        return old["text"]
    if model is None:
        raise FileNotFoundError(path)
    limit = {"planner": 2300, "solo": 5000, "design": 4500, "interaction": 4000}[role]
    start = time.monotonic()
    answer = model.run(
        WorkerRequest(
            prompt=prompt,
            system=system,
            max_output_tokens=limit,
            temperature=0 if system else 0.2,
            timeout_s=900,
        )
    )
    save(
        path,
        dict(
            prompt=prompt,
            system=system,
            model=MODEL,
            text=answer.content,
            usage=answer.usage,
            seconds=time.monotonic() - start,
            error=answer.error,
        ),
    )
    print(role, answer.usage, answer.error, flush=True)
    if not answer.ok and role != "planner":
        raise RuntimeError(answer.error)
    return answer.content


def index():
    """Count exact names in chapter bodies and keep a contiguous original excerpt for each."""
    books = []
    patterns = [re.compile(r"\b" + re.escape(name) + r"\b", re.I) for name in NAMES]
    for (filename, text), (edition, count) in zip(novels(full=True).items(), EDITIONS, strict=True):
        chapters = []
        for part in re.split(r"(?m)^Chapter \d+\n", text)[1:]:
            title, body = part.strip().split("\n\n", 1)
            counts, quotes = [], []
            for pattern in patterns:
                hits = list(pattern.finditer(body))
                counts.append(len(hits))
                quote = ""
                if hits:
                    hit = hits[0]
                    left = max(0, hit.start() - 75)
                    right = min(len(body), hit.end() + 116)
                    if left:
                        left = body.find(" ", left, hit.start()) + 1 or left
                    if right < len(body):
                        end = body.rfind(" ", hit.end(), right)
                        if end >= 0:
                            right = end
                    quote = body[left:right].strip()
                quotes.append(quote)
            chapters.append(dict(title=title, n=counts, q=quotes))
        if len(chapters) != count:
            raise ValueError("Chapter count differs from bundled edition")
        books.append(
            dict(
                title=Path(filename).stem[3:],
                url=f"https://www.gutenberg.org/ebooks/{edition}",
                chapters=chapters,
            )
        )
    return dict(names=list(NAMES), books=books)


def embed(html, data):
    script = (
        "<script>window.oz="
        + json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
        + "</script>"
    )
    marker = re.search(r"<head\b[^>]*>", html, re.I)
    pos = marker.end() if marker else 0
    return html[:pos] + script + html[pos:]


def fragment(raw, role):
    """Choose a single requested fragment, even when the model over-delivers."""
    match = re.fullmatch(r"\s*```(?:html|css|js|javascript)?\s*\n(.*?)\n```\s*", raw, re.S | re.I)
    text = (match[1] if match else raw).strip()
    tag = {"design": "style", "interaction": "script"}[role]
    if re.match(r"<(?:!doctype|html|script|style)\b", text, re.I):
        blocks = re.findall(rf"<{tag}\s*>(.*?)</{tag}\s*>", text, re.I | re.S)
        if len(blocks) != 1:
            raise ValueError(f"Expected exactly one {tag} block")
        text = blocks[0].strip()
    if not text or re.search(rf"</{tag}\b", text, re.I):
        raise ValueError(f"Invalid {tag} fragment")
    return text


def assemble(parts, data):
    page = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Oz Atlas</title><style>'
        + parts["design"]
        + "</style></head><body>"
        + SHELL
        + "<script>"
        + parts["interaction"]
        + "</script></body></html>"
    )
    return embed(page, data)


CORRECTIONS = {
    "mobile": ("design", "Phone layout and color"),
    "cells": ("design", "Chapter button sizing"),
    "highlight": ("interaction", "Search phrase highlight"),
    "fallback": ("interaction", "Restore names when search is empty"),
}


def handoff(folder, role, model):
    """Replay model corrections only on the exact source sent for review."""
    source = fragment(request(role, folder, model), role)
    for key, (owner, title) in CORRECTIONS.items():
        path = folder / f"{key}.json"
        if role != owner or not path.exists():
            continue
        reply = json.loads(path.read_text())
        if not reply["prompt"].endswith(source) or reply["error"] or reply["model"] != MODEL:
            raise ValueError(f"Stale or invalid correction for {title}")
        if key == "fallback":
            # The reviewer scoped this request to one declaration. The returned
            # substring also occurs in the unrelated search-input handler.
            target = re.findall(r"(?m)^var sv=.*$", source)
            if len(target) != 1 or "declaration var sv=" not in reply["prompt"]:
                raise ValueError("Ambiguous highlight declaration")
            source = source.replace(target[0], apply_edits(target[0], reply["text"]))
        elif owner == "interaction":
            source = apply_edits(source, reply["text"])
        else:
            source += "\n" + fragment(reply["text"], role)
    return source


def team(folder, model, data):
    def implement(req):
        key = req.meta["task_id"].split(":")[-1]
        return handoff(folder, key, model)

    def link(req):
        parts = {}
        for key in ROLES:
            (path,) = Path(req.workspace).glob(f"child-*__{key}-0.txt")
            parts[key] = path.read_text()
        return assemble(parts, data)

    with Client(folder / "state", max_workers=1, task_attempt_limit=1) as client:
        worker = client.scripted("local-qwen", implement)
        owner = client.scripted("assemble", link)
        plan = dict(
            root=dict(id="page", goal=BRIEF, worker=owner, children=list(ROLES)),
            tasks=[dict(id=role, goal=prompt, worker=worker) for role, prompt in ROLES.items()],
        )
        run = client.submit_plan(BRIEF, plan, max_calls=3, deadline="45m").wait(only=True)
        save(folder / "trace.json", run.events())
        if run.status != "completed":
            raise RuntimeError(run.snapshot()["run"]["error"])
        return run.artifacts()[0].read_text()


def evaluate(browser, source, data, shot):
    """Score observable controls, heatmap and source quotations against the supplied corpus."""
    ctx = browser.new_context(viewport={"width": 870, "height": 755}, service_workers="block")
    checks = []

    def check(label, ok):
        checks.append([label, bool(ok)])

    try:

        def route(req):
            if req.request.url == URL and req.request.resource_type == "document":
                req.fulfill(
                    body=source,
                    content_type="text/html; charset=utf-8",
                    headers={"Content-Security-Policy": CSP},
                )
            else:
                req.abort()

        ctx.route("**/*", route)
        ctx.route_web_socket("**/*", lambda sock: sock.close())
        page = ctx.new_page()
        page.set_default_timeout(2200)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(URL)
        page.wait_for_timeout(450)
        page.screenshot(path=shot)
        body = page.locator("body")
        cells = page.locator("button.cell")
        people = page.locator("#person")
        search = page.locator("#search")
        books = data["books"]

        def visible():
            return " ".join(body.inner_text().split()).lower()

        def marked(name):
            return any(
                name.lower() in s.lower() for s in page.locator("mark:visible").all_inner_texts()
            )

        def quote(book, chapter, person):
            q = books[book]["chapters"][chapter]["q"][person]
            return q and " ".join(q.split()).lower() in visible()

        def edition(book):
            return page.locator("a:visible").evaluate_all(
                "(links,url)=>links.some(a=>a.href===url)", books[book]["url"]
            )

        def series(person):
            total = sum(c["n"][person] for b in books for c in b["chapters"])
            return re.findall(r"\d+", page.locator("#total").inner_text().replace(",", "")) == [
                str(total)
            ]

        try:
            check(
                "Six named characters",
                people.locator("option").all_text_contents() == data["names"],
            )
            check("341 visible chapter buttons", page.locator("button.cell:visible").count() == 341)
            check("Dorothy total matches chapter bodies", series(0))
            check(
                "Book 1 opening quotation and highlighted name",
                quote(0, 0, 0) and marked("Dorothy"),
            )
            check("Opening title and edition link", "the cyclone" in visible() and edition(0))
            text = visible()
            check(
                "All 14 Dorothy book totals visible",
                all(
                    re.search(rf"(?<!\d){sum(c['n'][0] for c in book['chapters'])}(?!\d)", text)
                    for book in books
                ),
            )
            before = cells.evaluate_all("els=>els.map(e=>getComputedStyle(e).backgroundColor)")
            check("Intensity has at least four shades", len(set(before)) >= 4)
            people.select_option("1")
            page.wait_for_timeout(380)
            check("Ozma total matches chapter bodies", series(1))
            after = cells.evaluate_all("els=>els.map(e=>getComputedStyle(e).backgroundColor)")
            check(
                "Changing characters redraws the heatmap",
                sum(a != b for a, b in zip(before, after)) > 80,
            )
            check(
                "Changing character opens first mention",
                quote(1, next(i for i, c in enumerate(books[1]["chapters"]) if c["n"][1]), 1),
            )
            cells.nth(0).click()
            check("Zero cell clears prior quote", not marked("Ozma") and "the cyclone" in visible())
            cells.last.click()
            check(
                "Final chapter shows source text and title",
                quote(13, -1, 1) and books[-1]["chapters"][-1]["title"].lower() in visible(),
            )
            check("Book 14 citation and highlight", edition(13) and marked("Ozma"))
            search.fill("[no such passage]")
            check("Literal unmatched search", "no matches" in visible())
            people.select_option("0")
            check("Changing character clears search", search.input_value() == "" and quote(0, 0, 0))
            search.fill("kaNSas")
            check("Case-insensitive search highlights Kansas", marked("Kansas") and quote(0, 0, 0))
            search.fill("")
            check(
                "Clearing query restores all names",
                all(people.select_option(str(i)) and series(i) for i in range(6)),
            )
            page.set_viewport_size({"width": 360, "height": 760})
            page.wait_for_timeout(250)
            check(
                "Phone page fits viewport",
                page.evaluate("document.documentElement.scrollWidth<=innerWidth"),
            )
            check(
                "Phone cells remain reachable",
                cells.evaluate_all(
                    """els => els.length === 341 && els.every(e => {
                        const b = e.getBoundingClientRect();
                        return b.width > 0 && b.height > 0 && b.left >= 0 && b.right <= innerWidth+1
                    })"""
                ),
            )
        except Exception as exc:
            check("Stopped at " + str(exc).splitlines()[0][:140], False)
        check(
            "No uncaught page errors" if not errors else "Page error · " + errors[0][:120],
            not errors,
        )
    finally:
        ctx.close()
    return dict(
        task="ozatlas",
        checks=checks,
        sha256=hashlib.sha256(source).hexdigest(),
        suite=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    )


def entry(folder, reports):
    def read(role):
        return json.loads((folder / f"{role}.json").read_text())

    def tokens(role):
        return read(role)["usage"].get("total_tokens", 0)

    def node(label, commentary, steps, state="work", parents=None, version=None, image=None):
        item = dict(
            label=label,
            commentary=commentary,
            steps=steps,
            state=state,
            parents=parents,
            version=version,
        )
        if image:
            item["image"] = image
        return item

    def step(title, note, text):
        return dict(
            title=title,
            note=note,
            text=text,
            code=title in {"Supplied interface", "Visual design", "Interactions"},
        )

    def report(role):
        return "\n".join(
            ("PASS " if ok else "FAIL ") + label for label, ok in reports[role]["checks"]
        )

    def score(role):
        checks = reports[role]["checks"]
        return f"{sum(ok for _, ok in checks)} of {len(checks)} observed checks passed."

    solo_result = (
        "Inspect the one-call page and compare its browser report with the assembled page."
    )
    if (
        "N=D.names.length" in read("solo")["text"]
        and "o.textContent=N[i]" in read("solo")["text"]
        and not dict(reports["solo"]["checks"]).get("Six named characters")
    ):
        solo_result = (
            "The selector has six blank entries. The code stores a number in `N` and later tries to read a character name from it. "
            "Opening a matching passage raises a JavaScript error."
        )

    def version(role):
        solo = role == "solo"
        note = (
            score(role)
            + " "
            + (
                solo_result
                if solo
                else "Python provided a layout skeleton and linked two independent code fragments."
            )
        )
        roles = ["solo"] if solo else list(ROLES)
        if not solo:
            roles.extend(k for k in CORRECTIONS if (folder / f"{k}.json").exists())
        overflow = sum((folder / f"{key}-overflow.json").exists() for key in roles)
        calls = "1 model call" if solo else f"{len(roles)} model calls"
        if overflow:
            calls += f" + {overflow} overflow" + ("s" if overflow > 1 else "")
            note += " Token totals exclude failed requests without reported usage."
        v = dict(
            name="One call" if solo else "Myrmia",
            image="ozatlas-" + role,
            tokens=sum(tokens(r) for r in roles),
            source=(folder / f"{role}.html").read_text(),
            calls=calls,
            note=note,
            status="Direct response" if solo else "Supplied plan",
            **reports[role],
        )
        if solo:
            v["raw"] = read("solo")["text"]
        return v

    advice = read("planner")["text"]
    try:
        plan = webplan.parse(advice)
    except ValueError:
        plan = {"functions": []}
        if not advice:
            advice = read("planner")["error"] or "Empty response"
            plan["failure"] = (
                "The planner did not return a complete answer. No recommendation was available."
            )
        else:
            plan["failure"] = (
                "The response did not meet the planner schema. The normal fallback keeps a single author."
            )
    signatures = [f["signature"] for f in plan["functions"]]
    decision = (
        ("The planner suggested separating " + ", ".join("`" + s + "`" for s in signatures) + ".")
        if signatures
        else "The planner recommended one author with no delegated calculations."
    )
    if plan.get("failure"):
        decision = plan["failure"]
    if plan.get("reason"):
        decision += " " + plan["reason"]
    planner_note = f" The independent planning response used {tokens('planner'):,} reported tokens."
    if not tokens("planner"):
        planner_note = ""
    if (folder / "planner-overflow-2.json").exists():
        planner_note += " Two previous attempts hit the 1,050 and 2,050-token output limits."
    elif (folder / "planner-overflow.json").exists():
        planner_note += " A first attempt hit the 1,050-token output limit."
    steps = [
        step(
            "Planner response",
            decision
            + planner_note
            + " This separate diagnostic call used the same brief. It did not direct either build or count toward either version’s total.",
            advice,
        ),
        step("One-call checks", score("solo"), report("solo")),
        step(
            "Supplied interface",
            "The author defined the HTML skeleton and the names shared by both workers. Each worker received the original brief and its own assignment.",
            CONTRACT,
        ),
        step("Visual design", ROLES["design"][len(CONTRACT) :].strip(), read("design")["text"]),
        step(
            "Interactions",
            ROLES["interaction"][len(CONTRACT) :].strip(),
            read("interaction")["text"],
        ),
        step("Assembled page checks", score("team"), report("team")),
    ]
    takeaway = "Both builds receive the same **341-chapter index**. The supplied split gives one worker the visual design and another the search and navigation. Compare the opening spread, then try a character switch and a search."
    flow = [
        [
            node(
                "Prompt",
                "Trace six names through fourteen novels. Python counts case-insensitive whole names in chapter bodies, excludes headings, and retains a passage around the first match per name and chapter. Search covers these excerpts only.",
                [],
                "input",
            )
        ],
        [
            node(
                "Split or one shot?",
                decision
                + " We compared two predetermined routes independently of this diagnostic.",
                [0],
                "warn" if plan.get("failure") else "work",
            )
        ],
        [
            node(
                "One call",
                solo_result,
                [1],
                "solo",
                version="One call",
                image="ozatlas-solo",
            ),
            node(
                "Supplied plan",
                "A Python plan supplies markup and assigns style and behavior to two workers.",
                [2],
            ),
        ],
        [
            node(
                "Typography",
                "Inspect the stylesheet for heatmap intensity, chapter selection and phone layout.",
                [3],
                parents=[3],
            ),
            node(
                "Concordance",
                "Inspect the code for excerpt matching, book totals and source links.",
                [4],
                parents=[3],
            ),
        ],
        [
            node(
                "Assemble",
                "The Python owner takes only the stylesheet from the visual worker and only the script from the interaction worker, even if the model returned a full HTML page. Both builds use the same chapter index.",
                [],
            )
        ],
        [
            node(
                "Browser checks",
                "Chromium compares each name total to the novel text, checks passages and citation URLs, and tries an unmatched query. The sandbox blocks navigation to external editions.",
                [5],
                "ok" if all(ok for _, ok in reports["team"]["checks"]) else "fail",
                version="Myrmia",
                image="ozatlas-team",
            )
        ],
        [node("Compare", takeaway, [], "end", [2, 7])],
    ]
    for role, node_index in (("solo", 2), ("design", 4), ("interaction", 5)):
        failure = folder / f"{role}-overflow.json"
        if failure.exists():
            stage = sum(flow, [])[node_index]
            stage["steps"].insert(0, len(steps))
            steps.append(
                step(
                    "Output limit · " + role,
                    "The server stopped before a complete response. The next request used the same assignment with a larger output allowance.",
                    json.loads(failure.read_text())["error"],
                )
            )
    review = []
    if (folder / "before-repairs.checks.json").exists():
        original = read("before-repairs.checks")
        if (
            original["sha256"]
            != hashlib.sha256((folder / "before-repairs.html").read_bytes()).hexdigest()
        ):
            raise ValueError("Stale review report")
        review.append(len(steps))
        steps.append(
            step(
                "Initial browser observations",
                "Before corrections, the two extracted sections were tested together in Chromium.",
                "\n".join(("PASS " if ok else "FAIL ") + label for label, ok in original["checks"]),
            )
        )
    for key, (_, title) in CORRECTIONS.items():
        if not (folder / f"{key}.json").exists():
            continue
        if key == "fallback" and (folder / "candidate.checks.json").exists():
            candidate = read("candidate.checks")
            if (
                candidate["sha256"]
                != hashlib.sha256((folder / "candidate.html").read_bytes()).hexdigest()
            ):
                raise ValueError("Stale candidate report")
            review.append(len(steps))
            steps.append(
                step(
                    "Recheck after search and layout changes",
                    "Kansas was now highlighted and the heatmap fit a phone. The correction also removed name highlights on the first and last chapters when the search box was empty.",
                    "\n".join(
                        ("PASS " if ok else "FAIL ") + label for label, ok in candidate["checks"]
                    ),
                )
            )
        reply = read(key)
        review.append(len(steps))
        steps.append(
            dict(
                title=title,
                note=reply["prompt"].split("\n\n", 1)[0],
                text=reply["text"],
                code=True,
            )
        )
    if review:
        flow.insert(
            -2,
            [
                node(
                    "Review",
                    "The reviewer tested the two sections together and in isolation. Inspect the phone layout and search failures, then read the feedback and the local model’s corrections. The final edit matched two places in the script. Python applied it only within the `sv` declaration named in the request.",
                    review,
                    "human",
                )
            ],
        )
        flow[-1][0]["parents"] = [2, 8]
    return dict(
        id="ozatlas",
        title="Oz Atlas",
        kind="Literary concordance",
        model=MODEL,
        description="Follow Dorothy, Ozma and four companions through all fourteen Oz novels. Search **Kansas**, clear the filter and compare the last chapter of Glinda of Oz with the opening of The Wonderful Wizard of Oz.",
        prompt=BRIEF,
        flow=flow,
        steps=steps,
        takeaway=takeaway,
        versions=[version("team"), version("solo")],
    )


def main():
    from playwright.sync_api import sync_playwright

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--replay", action="store_true", help="Require saved model responses.")
    args = parser.parse_args()
    folder = args.folder
    folder.mkdir(parents=True, exist_ok=True)
    data = index()
    model = None if args.replay else OpenAICompatWorker("local", model=MODEL, endpoint=LM_STUDIO)
    if args.replay:
        for key in ROLES:
            request(key, folder, None)
    request("planner", folder, model)
    solo = request("solo", folder, model)
    (folder / "solo.html").write_text(embed(html_document(solo), data), encoding="utf-8")
    team_path = folder / "team.html"
    if not team_path.exists():
        team_path.write_text(team(folder, model, data), encoding="utf-8")
    expected = assemble({role: handoff(folder, role, model) for role in ROLES}, data)
    if team_path.read_text(encoding="utf-8") != expected:
        raise ValueError("The assembled page differs from the recorded handoffs")
    reports = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.getenv("CHROMIUM") or None, chromium_sandbox=True
        )
        for role in ("team", "solo"):
            source = (folder / f"{role}.html").read_bytes()
            report = reports[role] = evaluate(browser, source, data, folder / f"ozatlas-{role}.png")
            save(folder / f"{role}.checks.json", report)
            print(role, report["checks"])
        browser.close()
    save(folder / "entry.json", entry(folder, reports))


if __name__ == "__main__":
    main()
