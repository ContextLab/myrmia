"""Pinned local Lean checker and optional interval-only archive experiment."""

import argparse
import json
import os
import platform
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import zipfile

from . import ledger
from .native import checksum, require

VERSION = "4.24.0"


def toolchain(*, install=True):
    """Resolve only for explicit checks. Offline replay cannot install tools."""
    name = f"leanprover/lean4:v{VERSION}"
    installed = shutil.which("lean")
    if installed and not shutil.which("elan"):
        info = subprocess.run([installed, "--version"], text=True, capture_output=True, timeout=30)
        if info.returncode == 0 and "version " + VERSION + "," in info.stdout:
            return [installed]
    elan = shutil.which("elan")
    if elan and install:
        subprocess.run([elan, "toolchain", "install", name], check=True, timeout=1200)
        return [elan, "run", name, "lean"]
    system = platform.system().lower()
    arch = platform.machine().lower()
    require(
        system in ("darwin", "linux") and arch in ("x86_64", "arm64", "aarch64"),
        "Unsupported Lean platform",
    )
    suffix = "_aarch64" if arch in ("arm64", "aarch64") else ""
    folder = f"lean-{VERSION}-{system}{suffix}"
    cache = Path.home() / ".cache/myrmia/lean"
    target = cache / folder
    binary = target / "bin/lean"
    if not binary.is_file() and elan and not install:
        # Resolve the pinned local directory without invoking an installer.
        path = Path(os.environ.get("ELAN_HOME", Path.home() / ".elan"))
        binary = path / "toolchains" / name.replace("/", "--").replace(":", "---") / "bin/lean"
    if not binary.is_file():
        require(install, "Offline verification needs the pinned Lean toolchain")
        cache.mkdir(mode=0o700, parents=True, exist_ok=True)
        gh = shutil.which("gh")
        require(gh, "The developer experiment needs a local Lean toolchain, elan or GitHub CLI")
        release = [gh, "release"]
        args = [f"v{VERSION}", "--repo", "leanprover/lean4"]
        meta = subprocess.run(
            [gh, "api", f"repos/leanprover/lean4/releases/tags/v{VERSION}"],
            text=True,
            capture_output=True,
            timeout=30,
            check=True,
        )
        assets = json.loads(meta.stdout)["assets"]
        asset = next((a for a in assets if a["name"] == folder + ".zip"), None)
        require(
            asset and (asset.get("digest") or "").startswith("sha256:"),
            "Missing Lean release digest",
        )
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            archive = Path(tmp) / "lean.zip"
            subprocess.run(
                release + ["download", *args, "--pattern", asset["name"], "--output", str(archive)],
                timeout=1200,
                check=True,
            )
            require("sha256:" + checksum(archive) == asset["digest"], "Wrong Lean archive digest")
            with zipfile.ZipFile(archive) as z:
                z.extractall(tmp)
            (Path(tmp) / folder / "bin/lean").chmod(0o755)
            try:
                os.rename(Path(tmp) / folder, target)
            except OSError:
                if not binary.is_file():
                    raise
    return [str(binary)]


def projection(reader, rid):
    """Project only after authenticating the run. No user text is emitted as Lean code."""
    ledger.replay(reader, rid)
    with reader.connection(rid) as db:
        db.execute("BEGIN")
        ledger.verify(reader, db, rid)
        root = db.execute("SELECT seal FROM ev_meta").fetchone()[0]
        code = []
        for f in db.execute("SELECT id,size FROM files ORDER BY id"):
            require(len(code) < 128, "Standalone interval check exceeds 128 files")
            spans = []
            for a, b in db.execute(
                """SELECT u.start,u.end FROM ev_units u JOIN ev_edges e
                ON e.kind='source' AND u.id=e.producer JOIN ev_turns t
                ON t.seq=e.consumer AND t.state='accepted' AND t.role='read'
                WHERE u.file=? ORDER BY t.seq,e.pos""",
                (f["id"],),
            ):
                require(len(spans) < 128, "Standalone interval check exceeds 128 units per file")
                spans.append(f"({int(a)}, {int(b)})")
            args = f"{int(f['size'])} [{','.join(spans)}]"
            code.append(
                f"theorem file{len(code)} : Myrmia.Owns {args} := Myrmia.soundFile {args} (by decide)"
            )
        require(code, "Missing files")
        return root, "\n".join(code)


def experiment(reader=None, rid=None):
    anchor, code = projection(reader, rid) if reader else (None, "")
    exe = toolchain()
    with tempfile.TemporaryDirectory() as tmp:

        def run(*args):
            return subprocess.run(
                exe + list(args), cwd=tmp, timeout=180, text=True, capture_output=True, check=True
            ).stdout

        require("version " + VERSION + "," in run("--version"), "Wrong Lean version")
        src = Path(__file__).with_name("Ownership.lean")
        path = Path(tmp) / "Check.lean"
        path.write_text(src.read_text() + "\n" + code + "\n")
        output = run("-DwarningAsError=true", str(path))
        audit(output, AUDITED)
        if reader:
            require(projection(reader, rid) == (anchor, code), "Reading changed during experiment")
        return dict(
            experiment="finite interval ownership only",
            source=checksum(path),
            version=VERSION,
            anchor=anchor,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path)
    parser.add_argument("--reading")
    args = parser.parse_args()
    if bool(args.state) != bool(args.reading):
        parser.error("Supply --state and --reading together")
    try:
        if args.state:
            from . import Client

            with Client(args.state) as client:
                result = experiment(client.complete_reader, args.reading)
        else:
            result = experiment()
        print(json.dumps(result))
    except subprocess.CalledProcessError as e:
        parser.exit(1, str(e.stdout or e.stderr or e) + "\n")
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        parser.exit(1, f"Ownership experiment unavailable ({e})\n")


# Closed templates. No journal bytes, strings, quoted identifiers, instructions
# or executable expressions can be supplied through the data channel.
THEOREMS = {
    "delivery": ("Answer", "AnswerDelivery", "checkDelivery", "soundDelivery"),
    "closure": ("Support", "Closure", "checkClosure", "soundClosure"),
    "diagnostic": ("Diagnostic", "DiagnosticDelivery", "checkDiagnostic", "soundDiagnostic"),
}
AUDITED = (
    "soundFrom",
    "soundFile",
    "soundDelivery",
    "soundClosure",
    "soundDiagnostic",
    "pagesRefine",
    "restartRefines",
)
MAX_PROOF = 4 * 1024 * 1024


def literal(value):
    if type(value) is bool:
        return "true" if value else "false"
    if type(value) is int:
        require(0 <= value < 2**256, "Out of range formal integer")
        return str(value)
    if type(value) in (tuple, list):
        left, right = ("⟨", "⟩") if type(value) is tuple else ("[", "]")
        return left + ",".join(literal(item) for item in value) + right
    raise ValueError("Invalid certificate field")


def specialization(prop, mode, value):
    typ, spec, checker, sound = THEOREMS[prop]
    data = literal(value)
    require(len(data.encode()) <= MAX_PROOF, "Formal certificate exceeds the proof budget")
    body = (
        "\nnamespace Myrmia\nset_option maxHeartbeats 20000000\n"
        "set_option maxRecDepth 8192\n"
        f"def input : {typ} := {data}\n"
    )
    if mode == "kernel":
        body += (
            f"theorem certified : {spec} input := {sound} input (by decide +kernel)\n"
            "#print axioms certified\n"
        )
    else:
        require(mode == "compiled", "Unsupported Lean execution mode")
        body += f"#eval {checker} input\n"
    return body + "end Myrmia\n"


def audit(output, names):
    for name in names:
        found = re.findall(
            r"'Myrmia\."
            + name
            + r"' (?:does not depend on any axioms|depends on axioms: \[([^\]]*)\])",
            output,
        )
        require(
            len(found) == 1
            and set(found[0].replace(",", " ").split()) <= {"propext", "Quot.sound"},
            "Missing theorem or unapproved Lean assumptions",
        )


def verify_specialization(prop, mode, value, *, install=True):
    """Run the pinned check. The only varying syntax is nested natural/Bool data."""
    from .delivery import digest

    body = specialization(prop, mode, value)
    code = Path(__file__).with_name("Ownership.lean").read_text() + body
    require(
        not re.search(r"\b(sorry|admit|axiom|native_decide)\b", code), "Unexpected Lean declaration"
    )
    exe = toolchain(install=install)
    with tempfile.TemporaryDirectory() as tmp:
        env = {k: v for k, v in os.environ.items() if not k.startswith("LEAN_")}

        def execute(*args):
            return subprocess.run(
                exe + list(args),
                cwd=tmp,
                timeout=180,
                env=env,
                text=True,
                capture_output=True,
            )

        info = execute("--version")
        require(
            info.returncode == 0 and "version " + VERSION + "," in info.stdout, "Wrong Lean version"
        )
        path = Path(tmp) / "MyrmiaCheck.lean"
        path.write_text(code)
        result = execute("-DwarningAsError=true", "-M2048", "-s32768", str(path))
        require(
            result.returncode == 0, "Lean rejected the certificate or exceeded a resource limit"
        )
        output = result.stdout
        audit(output, (*AUDITED, "certified") if mode == "kernel" else AUDITED)
        if mode == "compiled":
            require(output.splitlines()[-1:] == ["true"], "Lean rejected the certificate")
        return dict(proof=digest(code.encode()), toolchain=info.stdout.strip())


if __name__ == "__main__":
    main()
