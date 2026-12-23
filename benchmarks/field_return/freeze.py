"""Prepare two isolated installations. Never submit the prompts from this process."""

import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile

from benchmarks import queued_trial as t

BASE = Path(".benchmarks/field-return")
STUDY = Path("plans/allocation/operator-return")
TOOLS = Path(__file__).resolve().parent
ROUTES = ("inline", "attachments", "attachments", "directory", "directory", "missing")


def save(path, obj):
    with path.open("x") as stream:
        json.dump(obj, stream, indent=2)


def read(path):
    return json.loads(path.read_bytes())


def cases():
    def expand(source):
        if isinstance(source, str):
            return source
        entries = "".join(source["entry"].format(i=i) for i in range(1, 961))
        return source["prefix"] + entries + source["suffix"]

    a, b, c = [
        {
            "prompt": row["prompt"],
            "inputs": {name: expand(value) for name, value in row["files"].items()},
        }
        for row in read(STUDY / "cases.json")
    ]
    assert len(c["inputs"]["orchard-log.txt"].encode()) == 88901
    return [
        a,
        b,
        c,
        b,
        c,
        {"prompt": "Summarize the decisions in minutes.txt for me.", "inputs": {}},
    ]


def check(base, expected):
    assert expected == read(base / "source.json")
    assert expected["prompt"] == t.digest((base / "prompt").read_bytes())
    assert expected["inputs"] == t.files(base / "inputs")
    assert not (base / "minutes.txt").exists()


def verify(directory, role):
    frozen = read(directory / "frozen.json")
    assert frozen["rehearsal"] == (directory != BASE)
    if not frozen["rehearsal"]:
        assert frozen["commit"] == t.command("git", "rev-parse", "HEAD")
        assert not t.command("git", "status", "--porcelain")
    root = Path((directory / role).read_text())
    [wheel] = root.glob("*.whl")
    assert frozen["wheel"] == t.digest(wheel.read_bytes())
    assert (
        frozen["packet"]
        == t.digest((root / "packet").read_bytes())
        == t.digest((STUDY / "packet.txt").read_bytes())
    )
    python = root / "env/bin/python"
    assert t.command(python, "--version") == frozen["python"]
    site = (
        Path(t.command(python, "-I", "-c", "import myrmia; print(myrmia.__file__)"))
        .resolve()
        .parents[1]
    )
    assert site.is_relative_to(root / "env")
    with ZipFile(wheel) as package:
        names = {n for n in package.namelist() if n.startswith("myrmia/") and not n.endswith("/")}
        assert names == set(t.command("git", "ls-files", "myrmia").splitlines())
        for name in names:
            assert (site / name).read_bytes() == package.read(name) == Path(name).read_bytes()
    assert t.files(root / "guides") == {
        str(Path(name).relative_to("docs")): t.digest(Path(name).read_bytes())
        for name in t.command("git", "ls-files", "docs").splitlines()
    }
    assert (root / "setting.txt").read_text() == "auto"
    for i, expected in enumerate(frozen["inputs"], 1):
        check(root / str(i), expected)
    return root, frozen


def freeze(directory, assignments):
    assert __debug__ and len(assignments) == len(ROUTES)
    live = directory == BASE
    if live:
        assert not t.command("git", "status", "--porcelain")
    [wheel] = BASE.glob("*.whl")
    data = {
        "rehearsal": not live,
        "commit": t.command("git", "rev-parse", "HEAD"),
        "guides": t.command("git", "rev-parse", "HEAD:docs"),
        "wheel": t.digest(wheel.read_bytes()),
        "packet": t.digest((STUDY / "packet.txt").read_bytes()),
        "model": t.MODEL,
        "digest": t.DIGEST,
        "ollama": "0.40.25",
        "inputs": [
            {
                "prompt": t.digest(c["prompt"].encode()),
                "inputs": {name: t.digest(text.encode()) for name, text in c["inputs"].items()},
            }
            for c in assignments
        ],
    }
    for role in ("maintainer", "independent") if live else ("maintainer",):
        root = Path(tempfile.mkdtemp()).resolve()
        with (directory / role).open("x") as f:
            f.write(str(root))
        shutil.copy(wheel, root)
        shutil.copy(STUDY / "packet.txt", root / "packet")
        (root / "setting.txt").write_text("auto")
        subprocess.run(["uv", "venv", "--offline", "--python", "3.12", root / "env"], check=True)
        python = root / "env/bin/python"
        subprocess.run(
            ["uv", "pip", "install", "--offline", "--python", python, root / wheel.name], check=True
        )
        version = t.command(python, "--version")
        assert version.startswith("Python 3.12.") and version == data.setdefault("python", version)
        for name in t.command("git", "ls-files", "docs").splitlines():
            dst = root / "guides" / Path(name).relative_to("docs")
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(name, dst)
        for i, c in enumerate(assignments, 1):
            base = root / str(i)
            for folder in ("home", "state", "captures"):
                (base / folder).mkdir(parents=True)
            (base / "prompt").write_bytes(c["prompt"].encode())
            save(base / "source.json", data["inputs"][i - 1])
            for name, source in c["inputs"].items():
                (base / "inputs").mkdir(exist_ok=True)
                (base / "inputs" / name).write_bytes(source.encode())
        print(role, root)
    save(directory / "frozen.json", data)
    for role in ("maintainer", "independent") if live else ("maintainer",):
        verify(directory, role)


if __name__ == "__main__":
    freeze(BASE, cases())
