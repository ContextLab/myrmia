"""Keep inputs and candidate versions separate from mutable task workspaces."""

import csv
import io
import shutil
import tempfile
from pathlib import Path


def same_content(left, right):
    """Compare current bytes even when an edit preserves file size and mtime."""
    if not right.is_file() or left.stat().st_size != right.stat().st_size:
        return False
    with left.open("rb") as a, right.open("rb") as b:
        while chunk := a.read(65536):
            if chunk != b.read(len(chunk)):
                return False
        return not b.read(1)


def apply_edits(original, text):
    """Apply only exact, unambiguous changes anchored to the supplied checkpoint."""
    import json
    import re

    text = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text, flags=re.I)
    edits = json.loads(text)
    if not isinstance(edits, list) or not 1 <= len(edits) <= 16:
        raise ValueError("Expected one to sixteen edits")
    spans = []
    for edit in edits:
        if not isinstance(edit, dict) or set(edit) != {"before", "after"}:
            raise ValueError("Expected before and after")
        old, new = edit["before"], edit["after"]
        if (
            not isinstance(old, str)
            or not isinstance(new, str)
            or not old
            or old == new
            or old not in original
            or original.find(old) != original.rfind(old)
        ):
            raise ValueError("Each edit must match exactly one source passage and change it")
        index = original.index(old)
        spans.append((index, index + len(old), new))
    right = len(original)
    for start, end, value in sorted(spans, reverse=True):
        if end > right:
            raise ValueError("Overlapping changes")
        original = original[:start] + value + original[end:]
        right = start
    return original


def html_document(text):
    """Isolate one page while keeping the unmodified reply available in receipts.

    The HTML parser skips tag-shaped strings inside script, style and comments.
    Reject ambiguous full pages instead of joining alternatives into one file.
    """
    from html.parser import HTMLParser
    import re

    class Bounds(HTMLParser):
        def handle_decl(self, decl):
            if decl.lower().startswith("doctype html"):
                bounds.append(("doctype", self.getpos()))

        def handle_starttag(self, tag, attrs):
            if tag == "html":
                bounds.append(("start", self.getpos()))

        def handle_endtag(self, tag):
            if tag == "html":
                bounds.append(("end", self.getpos()))

    if not re.match(r"(?i)\s*(?:<!doctype|<html\b)", text):
        fences = re.findall(
            r"(?im)^[ \t]*```(?:html)?[ \t]*\r?\n([\s\S]*?)\r?\n[ \t]*```[ \t]*\r?$", text
        )
        if len(fences) > 1:
            raise ValueError("Expected a single HTML page, received multiple fenced blocks")
        if fences:
            text = fences[0]
    bounds = []
    parser = Bounds()
    parser.feed(text)
    parser.close()
    if any(sum(kind == tag for kind, _ in bounds) > 1 for tag in ("start", "doctype")):
        raise ValueError("Expected a single HTML page, received multiple documents")
    if bounds and bounds[0][0] in ("doctype", "start") and any(kind == "end" for kind, _ in bounds):
        lines = text.split("\n")

        def index(pos):
            line, col = pos
            return sum(len(line) + 1 for line in lines[: line - 1]) + col

        first = index(bounds[0][1])
        end = text.index(">", index(next(pos for kind, pos in bounds if kind == "end"))) + 1
        if text[:first].strip() or text[end:].strip():
            return text[first:end]
        return text
    return text


def component(name):
    if not name or name in {".", ".."} or Path(name).name != name or "\\" in name or "\0" in name:
        raise ValueError("Expected a single file name")
    return name


def save_inputs(store, run_id, task_id, inputs):
    if not inputs:
        return
    root = Path(store.state_dir, "runs", run_id)
    folder = root / "inputs" / component(task_id)
    folder.mkdir(parents=True)
    files = []
    for src in inputs:
        dest = folder / Path(src).name
        if dest.exists():
            raise ValueError(f"Duplicate input name: {dest.name}")
        shutil.copyfile(src, dest)
        files.append(str(dest.relative_to(root)))
    store.log_event(run_id, task_id, "inputs", {"files": files})


def save_version(root, task, attempt, content, *, allow_fallback=True):
    """Capture output before a repair can overwrite it, including failed work."""
    root = Path(root)
    folder = root / "versions" / component(attempt)
    folder.mkdir(parents=True, exist_ok=True)
    if task.get("document"):
        # Publish precisely the checked text, even if a callback left scratch files.
        summary = folder / "summary.txt"
        summary.write_text(content, encoding="utf-8")
        return [str(summary.relative_to(root))]
    files = []
    if task["workspace"]:
        for src in sorted(Path(task["workspace"]).rglob("*")):
            rel = src.relative_to(task["workspace"])
            if (
                src.is_symlink()
                or not src.is_file()
                or any(part.startswith(".") for part in rel.parts)
                or src.name.startswith("child-")
                or same_content(src, root / "inputs" / task["id"] / rel)
            ):
                continue
            dest = folder / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)
            files.append(dest)
    if not files and allow_fallback:
        files = [folder / "response.txt"]
        files[0].write_text(content)
    return [str(p.relative_to(root)) for p in files]


def describe(root, paths):
    path = Path(root, paths[0])
    with path.open(errors="replace") as f:
        text = f.read(8192)
    if path.suffix == ".csv":
        rows = list(csv.reader(io.StringIO(text)))
        if rows and rows[0] == ["event", "time_ms"]:
            return " → ".join(row[0] for row in rows[1:11] if row)
    preview = text.strip() or path.name
    return preview if len(preview) <= 256 else preview[:255] + "…"


def compare(root, paths, expected):
    """Match one named output. Ignore line-ending convention and one final newline."""
    name = component(expected["name"])
    path = Path(root, paths[0])
    if len(paths) != 1 or path.name != name or len(Path(paths[0]).parts) != 3:
        return False, f"Write a single file named {name}."
    try:
        actual = path.read_text(encoding="utf-8").removesuffix("\n")
    except UnicodeDecodeError:
        return False, "Expected UTF-8 text."
    wanted = expected["content"].replace("\r\n", "\n").removesuffix("\n")
    if actual == wanted:
        return True, f"{name} matches the expected text."
    if "\\n" in actual and "\n" in wanted:
        return False, "Found literal backslash-n. Write real line breaks between rows."
    return False, f"Expected {wanted[:500]!r}. Observed {actual[:500]!r}."


def result_path(version):
    """Path within versions/<attempt>/, retained through review and publication."""
    return Path(*Path(version).parts[2:])


def publish(root, attempt, paths, *, stopped=lambda: False, checked_bytes=None):
    """A directory rename makes the checked file set visible in one operation."""
    published = []
    base = Path(root, "artifacts")
    base.mkdir(exist_ok=True)
    dest = base / component(attempt)
    with tempfile.TemporaryDirectory(dir=root, prefix=".publish-") as tmp:
        work = Path(tmp, "set")
        work.mkdir()
        for path in paths:
            if stopped():
                raise ValueError("Stopped before publishing the checked files")
            rel = result_path(path)
            target = work / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            if checked_bytes is None:
                shutil.copyfile(Path(root, path), target)
            elif isinstance(checked_bytes, dict):
                if list(checked_bytes) != [result_path(p).as_posix() for p in paths]:
                    raise ValueError("Checked file set differs from candidate")
                target.write_bytes(checked_bytes[rel.as_posix()])
            else:
                if len(paths) != 1:
                    raise ValueError("Expected one reviewed text answer.")
                target.write_bytes(checked_bytes)
            published.append(str((dest / rel).relative_to(root)))
        if stopped():
            raise ValueError("Stopped before publishing the checked files")
        if dest.exists():
            if {p.relative_to(dest) for p in dest.rglob("*") if p.is_file()} != {
                p.relative_to(work) for p in work.rglob("*") if p.is_file()
            } or any(
                not same_content(p, dest / p.relative_to(work))
                for p in work.rglob("*")
                if p.is_file()
            ):
                raise ValueError("Conflicting prior artifact set")
        else:
            work.rename(dest)
            if stopped():
                dest.rename(work)
                raise ValueError("Stopped during publication")
    return published
