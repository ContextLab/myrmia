"""Strict Sphinx build using the installed distribution."""

from importlib.metadata import version as distribution_version

project = "Myrmia"
author = "Context Lab"
version = release = distribution_version("myrmia")
extensions = ["myst_parser", "sphinx.ext.autodoc", "sphinx.ext.viewcode"]
autodoc_member_order = "bysource"
autodoc_typehints = "signature"
autodoc_typehints_format = "short"
myst_heading_anchors = 3
exclude_patterns = ["_build"]
html_theme = "furo"
html_title = "Myrmia"
html_logo = "../myrmia/static/myrmia.svg"
html_favicon = html_logo
html_static_path = ["_static"]
html_css_files = ["myrmia.css", "harness.css", "gallery.css", "frontier.css"]
html_js_files = [
    ("harness.js", {"defer": "defer"}),
    ("gallery.js", {"defer": "defer"}),
    ("charts.js", {"defer": "defer"}),
    ("frontier.js", {"defer": "defer"}),
    ("discovery.js", {"defer": "defer"}),
    ("document-charts.js", {"defer": "defer"}),
]
html_theme_options = {
    "source_repository": "https://github.com/ContextLab/myrmia/",
    "source_branch": "main",
    "source_directory": "docs/",
    "light_css_variables": {
        "color-brand-primary": "#07674f",
        "color-brand-content": "#07674f",
        "color-foreground-primary": "#123a35",
        "color-foreground-secondary": "#34544e",
        "color-foreground-muted": "#48635e",
        "color-foreground-border": "#d1ded4",
        "color-background-primary": "#fffef9",
        "color-background-secondary": "#f6f5ed",
        "color-link": "#07674f",
        "color-link--hover": "#a71b52",
    },
    "dark_css_variables": {
        "color-brand-primary": "#9ce2c3",
        "color-brand-content": "#9ce2c3",
        "color-foreground-primary": "#f6f5ed",
        "color-foreground-secondary": "#dfede6",
        "color-foreground-muted": "#afc8bf",
        "color-foreground-border": "#39594e",
        "color-background-primary": "#102824",
        "color-background-secondary": "#15342f",
        "color-link": "#9ce2c3",
        "color-link--hover": "#f6b4cd",
    },
}


def walkthrough_files(run, chart, books=None):
    """Use real offline artifacts without copying controller state into the guide."""
    import json

    state = run.snapshot()
    if run.status != "completed":
        raise RuntimeError(state["run"]["error"])
    events = run.events()
    inputs = {
        event["task_id"]: [run.file(name) for name in event["detail"]["files"]]
        for event in events
        if event["type"] == "inputs"
    }
    published = {
        event["task_id"]: event["detail"]["files"][0]
        for event in events
        if event["type"] == "artifact_published"
    }
    files = []
    nodes = {}
    for path in inputs[state["run"]["root_task_id"]]:
        if chart == "task":
            files.append(["goal", path.name, path.read_text()])
        else:
            files.append(["inputs", path.name + " · opening", path.read_text()[:800] + "…"])
    for task in state["tasks"]:
        path = run.file(published[task["id"]])
        text = path.read_text()
        if task["document"]:
            meta = json.loads(task["document"])
            label = task["title"]
            scopes = meta.get("scopes", [])
            if chart == "task":
                if "collection" in scopes:
                    files.append(["ready", "Shared digest", text])
                continue
            key = task["id"].split(":")[-1]
            node = nodes[key] = dict(title=label, text=text, children=meta["children"])
            if "section" in scopes:
                node["passage"] = inputs[task["id"]][0].read_text()
                if text.strip() != books["NO_CLUE"]:
                    files.append(["split", meta["source"], node["passage"]])
                    files.append(["read", label, text])
            if meta["level"] and text.strip() != books["NO_CLUE"]:
                files.append(["merge", label, text])
            for scope, stage in [
                ("chapter", "chapters"),
                ("file", "books"),
                ("collection", "share"),
            ]:
                if scope in scopes:
                    files.append([stage, label, text])
        else:
            stage = "deliver" if chart == "document" else "work" if task["digest"] else "done"
            files.append([stage, path.name, text])
    if books:
        subject = run.lookup(kind="summary", scope="collection")[0]["text"].strip()
        rows = books["evidence"](run.lookup, subject)
        for clue, row in zip(("first", "identity", "scene", "source"), rows):
            node = nodes[row["node"]]
            node["clue"] = clue
            stage = "source" if "bytes" in row else "find"
            label = node["title"]
            if stage == "source":
                start, end = row["bytes"]
                label = f"{row['file']} · {row['chapter']} · excerpt {start + 1}–{end}"
                node["highlight"] = "I married " + row["text"].split("I married ")[1].split()[0]
            files.append([stage, label, row["text"]])
    return files, nodes


def walkthrough_evidence(app, pagename, templatename, context, doctree):
    if pagename != "harness":
        return
    import html
    import json
    import runpy
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from myrmia import Client

    books = runpy.run_path(str(Path(app.srcdir).parent / "examples" / "books.py"))
    with TemporaryDirectory() as folder, Client(folder) as client:
        task, _ = walkthrough_files(client.feedback().wait(30), "task")
        document, nodes = walkthrough_files(books["study"](client), "document", books)
        files = {"task": task, "document": document, "tree": nodes}
    payload = html.escape(json.dumps(files, ensure_ascii=False))
    context["body"] += f'<div hidden id="walk-files" data-files="{payload}"></div>'


def frontier_results(app, pagename, templatename, context, doctree):
    if pagename != "frontier":
        return
    import html
    import json
    from hashlib import sha256
    from pathlib import Path

    # Present the previous public report. Building the guide cannot launch
    # a scorer or grant permission for another benchmark.
    assets = Path(app.srcdir) / "assets"
    archive = json.loads((assets / "pilot-chart.json").read_text())
    for name in ("frontier.jsonl", "pilot.jsonl", "repeat.jsonl", "haystack.jsonl"):
        if sha256((assets / name).read_bytes()).hexdigest() != archive["inputs"][name]:
            raise ValueError(f"Published pilot chart no longer matches {name}")
    report = json.dumps(archive["report"], separators=(",", ":"))
    data = (Path(app.srcdir) / "assets" / "frontier.json").read_text()
    timing = (Path(app.srcdir) / "assets" / "timing.json").read_text()
    context["body"] += (
        f'<div hidden id="frontier-data" data-results="{html.escape(data)}" '
        f'data-report="{html.escape(report)}" data-timing="{html.escape(timing)}"></div>'
    )


def setup(app):
    app.connect("html-page-context", discovery_evidence)
    app.connect("html-page-context", frontier_results)
    app.connect("html-page-context", walkthrough_evidence)
    app.connect("html-page-context", gallery_examples)
    app.connect("source-read", gallery_dependency)


def gallery_dependency(app, docname, source):
    if docname == "discovery":
        app.env.note_dependency("assets/discovery.jsonl", docname=docname)
        app.env.note_dependency("../examples/oz/oz.zip", docname=docname)
    if docname == "frontier":
        for file in (
            "frontier.json",
            "pilot-chart.json",
            "frontier.jsonl",
            "pilot.jsonl",
            "repeat.jsonl",
            "haystack.jsonl",
            "timing.json",
        ):
            app.env.note_dependency("assets/" + file, docname=docname)
    if docname == "gallery":
        app.env.note_dependency("gallery.json", docname=docname)


def literal_output(text):
    """Keep source files and line-oriented browser evidence verbatim."""
    import json
    import re

    text = text.lstrip()
    if text.startswith(("{", "[")):
        try:
            json.loads(text)
            return True
        except ValueError:
            pass  # A Markdown link can also start with a bracket.
    return bool(
        re.match(
            r"<!|<[a-zA-Z]|/\*|//|(?:const|let|var|function|import|export|class)\s+"
            r"|async\s+function\b|(?:window|document|console)\.|\(\s*function\b"
            r"|@(?:media|import|font-face|keyframes)\b|[.#:*\w-][^\n{}]*\{\s*[\w-]+\s*:"
            r"|Opened isolated Chromium\b|\d+\. \w+ · |(?:PASS|FAIL) [^\n]*\n(?:PASS|FAIL) ",
            text,
        )
    )


def gallery_content(data):
    """Pair original evidence with rendered prose. Never trust supplied HTML fields."""
    import html
    from markdown_it import MarkdownIt

    parser = MarkdownIt("commonmark", {"html": False, "breaks": True})
    parser.validateLink = lambda url: url.startswith(("https://", "#"))
    parser.renderer.rules["image"] = lambda tokens, i, *_: html.escape(tokens[i].content)
    fields = {"description", "prompt", "note", "text", "commentary", "afterword", "takeaway"}

    def render(value):
        if isinstance(value, list):
            return [render(item) for item in value]
        if not isinstance(value, dict):
            return value
        result = {k: render(v) for k, v in value.items() if not k.endswith("Html")}
        for key, text in value.items():
            if key not in fields or not isinstance(text, str):
                continue
            if key == "text" and (value.get("code") or literal_output(text)):
                continue
            tokens = parser.parse(text)
            if len(tokens) == 1 and tokens[0].type == "fence":
                if tokens[0].info.strip().lower() in {"markdown", "md"}:
                    tokens = parser.parse(tokens[0].content)
            result[key + "Html"] = parser.renderer.render(tokens, parser.options, {})
        return result

    return render(data)


def gallery_examples(app, pagename, templatename, context, doctree):
    if pagename != "gallery":
        return
    import html
    import json
    from pathlib import Path

    raw = Path(app.srcdir, "gallery.json").read_text(encoding="utf-8")
    payload = html.escape(json.dumps(gallery_content(json.loads(raw)), ensure_ascii=False))
    context["body"] += f'<div hidden id="gallery-data" data-examples="{payload}"></div>'


def discovery_evidence(app, pagename, templatename, context, doctree):
    """Build the replay from the logged calls and original, byte-addressed sources."""
    if pagename != "discovery":
        return
    import hashlib
    import html
    import json
    from pathlib import Path
    from zipfile import ZipFile

    root = Path(app.srcdir)
    with ZipFile(root.parent / "examples/oz/oz.zip") as archive:
        texts = {name: archive.read(name).decode() for name in archive.namelist()}
    runs = [
        json.loads(line)
        for line in (root / "assets/discovery.jsonl").read_text(encoding="utf-8").splitlines()[:2]
    ]
    digest = hashlib.sha256(json.dumps(texts, sort_keys=True).encode()).hexdigest()
    for run in runs:
        if run["corpus"] != digest:
            raise ValueError("Discovery sources differ from the recorded novels")
        for key, loc in run["locations"].items():
            name, _, start, end, *_ = loc
            loc.append(texts[name].encode()[start:end].decode())
    payload = html.escape(json.dumps(runs, ensure_ascii=False))
    context["body"] += f'<div hidden id="oz-trace" data-runs="{payload}"></div>'
