"""Offline collision check on published replies, draft snapshots and downloads."""

import json
import re
from collections import Counter

from myrmia import decisions

from . import (
    assignment_report,
    handoff_report,
    line_report,
    permission_report,
    reopened_report,
    route_report,
)

REPORTS = (
    assignment_report,
    route_report,
    permission_report,
    reopened_report,
    line_report,
    handoff_report,
)


def audit():
    if not __debug__:
        raise RuntimeError("Run with assertions enabled for the archive checks.")
    total = Counter()
    for report in REPORTS:
        data = report.record()
        report.verify(data)
        for row in data["records"].values():
            trace = row["trace"]
            total["runs"] += 1
            examples = bool(re.search(r"\bMYRMIA\b", trace["request"]["goal"]))
            for field in ("drafts", "files"):
                for text in row.get(field, {}).values():
                    total[field] += 1
                    if decisions.mixed_reply(text, examples):
                        total["artifact_collisions"] += 1
            for event in trace["events"]:
                if event["kind"] != "receive":
                    continue
                total["replies"] += 1
                reply = event["data"]
                if reply["role"]["kind"] not in ("solve", "repair", "integrate"):
                    continue
                total["writers"] += 1
                text = (reply["content"] or "").strip()
                if not decisions.mixed_reply(text, examples):
                    continue
                if re.match(r"^MYRMIA\s+\{", text):
                    try:
                        json.loads(text[7:])
                    except ValueError:
                        total["leading_malformed"] += 1
                    else:
                        total["leading_object"] += 1
                    continue
                # Use the actual failure on the same attempt. Avoid simulating
                # hypothetical approvals, retries or interventions.
                failed = [
                    json.loads(e["detail"])
                    for e in trace["run_events"]
                    if e["type"] == "attempt_failed" and e["task_id"] == reply["role"]["task"]
                ]
                if any(
                    v["attempt"] == reply["role"]["attempt"]
                    and v["error"] == "A decision must be a standalone command"
                    for v in failed
                ):
                    total["already_rejected"] += 1
                else:
                    total["inspect"] += 1
    return total


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2, sort_keys=True))
