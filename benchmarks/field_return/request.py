"""Maintainer Python caller. No grading or answer keys."""

import sys
from pathlib import Path

from myrmia import Client

with Client("state") as client:
    if sys.argv[1] == "attachments":
        sources = {
            "files": {p.name: p.read_bytes().decode() for p in sorted(Path("inputs").iterdir())}
        }
    else:
        assert sys.argv[1] == "directory"
        sources = {"project": "inputs"}
    run = client.submit_prompt(
        Path("prompt").read_bytes().decode(), worker="local", sole_model=True, **sources
    )
    print(run.id, flush=True)
    print(run.wait(only=True).status, flush=True)
