"""Compare prompt versions offline on the seven verified W replies."""

import json
from unittest.mock import patch

from myrmia import submission
from . import capacity_trial as cap, reader_capacity as controls

rows = controls.rows


def replay(packet, answers, version):
    intake = submission.intake

    def configured(*args, **kwargs):
        # Restore the previous request option only for the old comparison.
        if version == 8:
            kwargs["communication_version"] = 8
        return intake(*args, **kwargs)

    with patch.object(submission, "intake", configured):
        trace, error = controls.simulate(
            packet, answers, True, size=96000, labels=False, expected_return=answers[4]
        )
    assert not error and trace["request"]["options"]["communication_version"] == version
    assert trace["run"]["status"] == "completed"
    assert [r["content"] for r in rows(trace, "receive")] == answers
    assert not rows(trace, "note")
    assert trace["balance"]["uncommitted"] == 9
    sends = rows(trace, "send")
    assert [s["role"]["kind"] for s in sends] == [
        "draft",
        "draft",
        "solve",
        "integrate",
        "repair",
        "verify",
        "verify",
    ]
    assert [s["balance"]["optional"] for s in sends] == [12, 11, 11, 11, 10, 10, 9]
    for index in (1, 6):
        assert sends[index]["pool_parent"] == sends[index - 1]["call"]
    return trace


def check(old, new):
    # Compare entire payloads, including generation limits, against the old
    # recording with precisely the expected instruction edits on a copy.
    turns = {2: 11, 7: 9}
    for i, (a, b, was, now) in enumerate(
        zip(
            controls.normalized(old),
            controls.normalized(new),
            (13, 13, 11, 11, 10, 10, 10),
            (12, 12, 11, 11, 10, 10, 10),
            strict=True,
        ),
        1,
    ):
        expected = json.loads(a)
        messages = expected["messages"]
        first = next(m for m in messages if m["role"] == "user")
        hint = f"Shared optional calls now: {was}. Use only for missing evidence."
        assert first["content"].count(hint) == 1
        first["content"] = first["content"].replace(
            hint, f"~{now} shared spare calls after turn 1. Use only for known gaps."
        )
        if i in turns:
            messages[-1]["content"] += (
                f"\nEstimated shared spare calls after this turn: {turns[i]}."
            )
        assert json.loads(b) == expected, i


def main():
    manifest, packet, results = cap.replay()
    proof = json.loads((controls.PUBLIC / "results.json").read_bytes())
    assert manifest == proof["assignment"]
    assert cap.trial.digest((cap.SERIES / "W.json").read_bytes()) == proof["arms"]["W"]["receipt"]
    data = cap.read(cap.SERIES / "W" / "capture.json")
    original = data["trace"]
    answers = [r["content"] for r in rows(original, "receive")]
    assert answers[4] == results["W"][1] == data["returned"]
    old = replay(packet, answers, 8)
    new = replay(packet, answers, 9)
    assert controls.normalized(old) == controls.normalized(original)
    check(old, new)
    for trace in (old, new):
        assert [(r["command"], r["result"]) for r in rows(trace, "workspace")] == [
            (r["command"], r["result"]) for r in rows(original, "workspace")
        ]
    print("Seven calls each. Only the seven initial hints and two updates changed.")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable checks")
    main()
