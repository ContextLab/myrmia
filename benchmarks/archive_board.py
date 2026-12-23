"""Reproduce the seven offline reports that predate withheld replies."""

import json
from pathlib import Path


def scripts(rows):
    # These templates require literal replies. New submissions use the board.
    for row in rows.values():
        trace = row["trace"]
        if "trace_text" in row and json.loads(row["trace_text"]) != trace:
            raise ValueError("Archived download differs from the trace")
        if any(e["kind"] == "receive" and e["data"].get("withheld") for e in trace["events"]):
            raise ValueError("Use the current board to display withheld replies")

    static = Path(__file__).resolve().parents[1] / "myrmia/static"
    history = (static / "call_history.js").read_text().replace("export function ", "function ")
    board = (static / "walkthrough.js").read_text().split("export function offerWalkthrough")[0]
    board = board.replace('import { historyFor, promptHints } from "./call_history.js";', "")
    before, rest = board.split("  // BEGIN WITHHELD\n")
    _, after = rest.split("  // END WITHHELD\n")
    return history, before + after
