import sys
import time
from .gate import installed
from zipfile import ZipFile
import tempfile
import shutil
import json
import hashlib
import subprocess
from pathlib import Path


def command(*args):
    return subprocess.check_output(args, text=True).strip()


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


started = time.time()
assert sys.argv[1:] in (["rehearse"], ["freeze"])
test = sys.argv[1] == "rehearse"
assert test or not command("git", "status", "--porcelain")
d = Path(".benchmarks/single-return")
[w] = d.glob("*.whl")
with ZipFile(w) as wheel:
    for f in Path("myrmia").rglob("*.py"):
        assert f.read_bytes() == wheel.read(f.as_posix())
code = command("git", "rev-parse", "HEAD")
v = command("git", "rev-parse", "HEAD^{tree}")
scripts = Path(__file__).parent
study = Path("plans/allocation/single-return")
if test:
    d = Path(tempfile.mkdtemp()).resolve()
    print(d, flush=True)
assert not (d / "frozen.json").exists()
data = {
    "commit": code,
    "tree": v,
    "freeze": command("git", "rev-parse", "HEAD"),
    "wheel": sha(w),
    "docs": command("git", "rev-parse", "HEAD:docs"),
    "study": {p.name: sha(p) for p in study.glob("*") if p.is_file()},
    "procedure": {k.name: sha(k) for k in scripts.glob("*.py")},
    "rehearsal": test,
}
if test:
    cases = [
        dict(prompt="Write rehearsal.txt with a brief museum entrance reminder.", files={}),
        dict(
            prompt="Write rehearsal.txt based on the attached reminder.",
            files={"notice.txt": "Use the red door."},
        ),
        dict(prompt="Describe the attached file.", files={}),
    ]
else:
    cases = json.loads((study / "cases.json").read_text())
data["inputs"] = [
    dict(
        prompt=hashlib.sha256(c["prompt"].encode()).hexdigest(),
        inputs={n: hashlib.sha256(v.encode()).hexdigest() for n, v in c["files"].items()},
    )
    for c in cases
]
for name in ("A", "B") if test else ("A", "B", "C", "D"):
    root = Path(tempfile.mkdtemp()).resolve()
    with (d / name).open("x") as f:
        print(root, file=f)
    (root / "setting.txt").write_text("medium-files" if name in "BC" else "auto")
    shutil.copy(w, root)
    shutil.copy(study / "packet.txt", root / "packet")
    subprocess.run(["uv", "venv", "--offline", "--python", "3.12", root / "env"], check=True)
    subprocess.run(
        [
            "uv",
            "pip",
            "install",
            "--offline",
            "--python",
            root / "env/bin/python",
            root / w.name,
        ],
        check=True,
    )
    (root / "guides").mkdir()
    subprocess.run(
        ["tar", "-xf", "-", "-C", root / "guides"],
        input=subprocess.check_output(["git", "archive", "HEAD:docs"]),
        check=True,
    )
    for n, c in enumerate(cases, 1):
        base = root / str(n)
        base.mkdir()
        for x in ["home", "state", "captures"]:
            (base / x).mkdir()
        (base / "source.json").write_text(json.dumps(data["inputs"][n - 1]))
        (base / "prompt").write_bytes(c["prompt"].encode())
        for k, value in c["files"].items():
            (base / "inputs").mkdir(exist_ok=True)
            (base / "inputs" / k).write_bytes(value.encode())
    version = command(root / "env/bin/python", "--version")
    assert version.startswith("Python 3.12.") and version == data.setdefault("python", version)
    installed(root, data)
    print(name, root)
data.update(started=started, finished=time.time())
with (d / "frozen.json").open("x") as f:
    json.dump(data, f, indent=2)
