"""Register the local worker before submitting any requests."""

import json
from pathlib import Path
from myrmia import Client

with Client("state") as client:
    if Path("../setting.txt").read_text().strip() == "medium-files":
        client.configure_worker("local", reasoning="medium-files")
    [row] = client.workers()
    assert row["id"] == "local" and row["enabled"] and row["est_cost_per_call"] == 0
    assert not row["provider"] and not row["credential_source"]
    assert row["reasoning"] == Path("../setting.txt").read_text().strip()
    print(json.dumps(row))
