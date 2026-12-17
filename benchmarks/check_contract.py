"""Closed catalogue for individual correctness cases. Never accepts a data path or study."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import os
import platform
import sys
import threading
import time

from myrmia.delivery import canonical, digest
from myrmia.native import BUILD, LIBRARIES, WEIGHTS
from .study_gate import build, need, required, sha, claim, verify


@dataclass(frozen=True)
class Ceiling:
    calls: int
    seconds: int
    slots: int = 1
    context: int = 1024
    threads: int = 4
    disk: int = 4 << 30
    memory: int = 8 << 30
    reserve: int = 8 << 30
    usd: int = 0


# The matrix includes unpriced stages. Only implemented single checks can
# be registered here. Never accept an experiment name, documents or a queue.
DELIVERY_CASES = {
    "delivery": Ceiling(16, 180),
    "interleaved": Ceiling(24, 180, slots=2),
    "split-retry": Ceiling(48, 360),
    "prefill-mutations": Ceiling(24, 180),
}

PROSE_CASES = {
    f"{scheduler}/{case}": Ceiling(64, 600)
    for scheduler in ("ordinary", "linked")
    for case in ("weave", "weave_changed", "radio")
}
CASES = {**DELIVERY_CASES, **PROSE_CASES}


def environment():
    # platform.platform() loads additional macOS frameworks which conflict
    # with the pinned native model loader. Keep the fingerprint uname-only.
    return dict(
        platform=[platform.system(), platform.release(), platform.version()],
        architecture=platform.machine(),
        python=sys.version,
        weights=WEIGHTS,
        backend=BUILD,
        libraries=LIBRARIES,
        threads=int(os.environ.get("MYRMIA_CPU_THREADS", "8")),
    )


def contract(case, fixture, oracle, prompts):
    need(
        case in CASES
        and case in set(required())
        and all(sha(v) for v in (fixture, oracle, prompts))
    )
    limit = CASES[case]
    return dict(
        version=1,
        purpose="correctness",
        case=case,
        build=build(),
        environment=environment(),
        fixture=fixture,
        oracle=oracle,
        prompts=prompts,
        sampling="greedy",
        seed=0,
        limits=asdict(limit),
        tokens=limit.calls * limit.context,
    )


class Registrar:
    """Private controller catalogue. No user-provided input text or candidate manifest."""

    def __init__(self, state, key, catalogue):
        need(type(key) is bytes and len(key) >= 32 and catalogue.keys() <= CASES.keys())
        self.state, self.key = state, key
        self.catalogue = {case: tuple(v) for case, v in catalogue.items()}

    def admit(self, case, ticket):
        need(case in self.catalogue)
        permit = verify(self.key, ticket, "case manifest expires nonce")
        expected = contract(case, *self.catalogue[case])
        need(expected["environment"]["threads"] == CASES[case].threads)
        need(
            permit["case"] == case
            and permit["manifest"] == digest(canonical(expected))
            and type(permit["expires"]) is int
            and time.time() < permit["expires"]
        )
        claim(self.state, permit["nonce"], permit)
        return Allowance(expected, permit["expires"])


class Allowance:
    """Metering inside a registered runner. This object grants no dispatch rights."""

    def __init__(self, manifest, expires):
        self.identity = digest(canonical(manifest))
        self.limit = CASES[manifest["case"]]
        self.deadline = min(expires, time.time() + self.limit.seconds)
        self.calls = self.tokens = 0
        self.lock = threading.Lock()

    def charge(self, slot, prefill, output):
        with self.lock:
            need(
                time.time() < self.deadline and all(type(x) is int for x in (slot, prefill, output))
            )
            need(
                0 <= slot < self.limit.slots
                and self.calls < self.limit.calls
                and prefill > 0
                and output > 0
                and prefill + output + 8 <= self.limit.context
            )
            # Charge the full reservation even if inference fails.
            self.calls += 1
            self.tokens += prefill + output
