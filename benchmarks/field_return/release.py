"""Verify a fresh independent workspace after external review of the first pass."""

import json

from benchmarks import queued_trial as t
from benchmarks.single_return import gate

from .freeze import BASE, ROUTES, read, save, verify
from .run import missing, validate


def ready():
    maintainer, frozen = verify(BASE, "maintainer")
    assert read(BASE / "recover.json")["commit"] == frozen["commit"]
    inspection = read(BASE / "audit.json")
    assert inspection["reviewer"] and inspection["resolved"] is True
    assert len(inspection["cases"]) == len(ROUTES)
    for n, (entry, expected, route) in enumerate(
        zip(inspection["cases"], frozen["inputs"], ROUTES, strict=True), 1
    ):
        out = maintainer / str(n) / "captures"
        assert entry["evidence"] == t.digest(json.dumps(t.files(out), sort_keys=True).encode())
        if (out / "no-intake.json").exists():
            assert read(out / "initial-list.stdout") == [] and entry["calls"] == 0
            if route == "missing":
                assert entry["missing"] == read(out / "missing.json") == missing(None, "")
        else:
            assert validate(read(out / "first/trace.json"), expected, route) == entry["calls"]
            assert read(out / "verify.json")["exit"] == 0
            if route == "missing":
                assert (
                    entry["missing"]
                    == read(out / "missing.json")
                    == missing(read(out / "first/trace.json"), (out / "request.stderr").read_text())
                )
    root, _ = verify(BASE, "independent")
    assert root != maintainer
    for n in range(1, len(ROUTES) + 1):
        assert all(not any((root / str(n) / k).iterdir()) for k in ("state", "home", "captures"))
    service = gate.resources(root / "1")
    gate.validate(service, before=True)
    save(
        BASE / "ready.json",
        {"service": service, "audit": t.digest((BASE / "audit.json").read_bytes())},
    )
    print(root)


if __name__ == "__main__":
    ready()
