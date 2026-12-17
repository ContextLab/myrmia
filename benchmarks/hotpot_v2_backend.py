"""Runtime provenance shared by the single-slot Hotpot and Oz studies."""

from benchmarks import study_gate
import os
from pathlib import Path

from myrmia.delivery import Llama, canonical, digest
from myrmia.native import BUILD, LIBRARIES, WEIGHTS, checksum, require


def preflight():
    # Local metadata and digests only. Do not provision, start a process or call an endpoint.
    path = Path(
        os.environ.get("MYRMIA_GGUF", Path.home() / ".ollama/models/blobs" / ("sha256-" + WEIGHTS))
    )
    require(checksum(path) == WEIGHTS, "Wrong weights")
    folder = Path.home() / ".lmstudio/extensions/backends" / BUILD
    for name, sha in LIBRARIES.items():
        require(checksum(folder / (name + ".dylib")) == sha, "Unexpected native library")
    return dict(build=BUILD, libraries=LIBRARIES, weights=WEIGHTS, cpu_threads=threads())


def threads():
    # Match the effective per-slot setting in Runtime. All study arms have one slot.
    value = max(1, int(os.environ.get("MYRMIA_CPU_THREADS", "8")))
    require(value <= 64, "Invalid thread budget")
    return value


def verify_threads(manifest):
    pinned = manifest.get("cpu_threads")
    require(
        type(pinned) is int and pinned == threads(),
        f"Use the frozen MYRMIA_CPU_THREADS={pinned} or the original archived code",
    )
    return pinned


def verify_backend(proof, context, cpu_threads):
    """Reconstruct the exact single-slot native identity independently from each proof."""
    identity = digest(
        canonical([WEIGHTS, LIBRARIES, context, 1, cpu_threads, proof["epoch"], Llama.template])
    )
    require(
        proof["backend"] == identity and proof["slot"] == 0,
        "Unexpected evaluated context, thread count, build, slot or epoch",
    )


def commit_review(path, name, votes):
    """Bind accepted judgments before revealing disputes or method identities."""
    study_gate.legacy_entry("hotpot_v2_backend.commit_review")
    identity = digest(canonical([name, sorted(votes.items())]))
    try:
        with path.open("x") as receipt:
            receipt.write(identity)
            receipt.flush()
            os.fsync(receipt.fileno())
    except FileExistsError:
        require(path.read_text() == identity, "Changed accepted review")
    return identity
