"""Maintainer submission. No evaluation or later inspection."""

from pathlib import Path
from myrmia import Client

with Client("state") as client:
    run = client.submit_prompt(
        Path("prompt").read_bytes().decode(),
        worker="local",
        project="inputs" if Path("inputs").exists() else None,
        sole_model=True,
    )
    print(run.id, flush=True)
    run.wait(only=True)
    print(run.status, flush=True)
