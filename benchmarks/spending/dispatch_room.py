"""Offline sensitivity to a delay just before a simulated fifth send."""

import json
import time
from unittest.mock import patch

from myrmia import admission, resources
from tests.test_autonomous_access import Trial, measured_access, sim, study


def observe(delay, borrowing):
    test = Trial("test_writer_limit")
    test.setUp()
    try:
        obs, _ = test.observe(
            True, [sim.DRAFT] + ['MYRMIA {"read":0,"find":"room %d"}' % i for i in range(22)]
        )
        transmit = admission.transmit
        windows = resources.service_windows
        before = []

        def delayed(operation, cutoff, *args, **kwargs):
            if len(obs.sent) == 4:
                before.append(cutoff - time.monotonic())
                time.sleep(delay)
            return transmit(operation, cutoff, *args, **kwargs)

        def policy(*args, **kwargs):
            if not borrowing:
                kwargs["dispatch"] = False
            return windows(*args, **kwargs)

        with (
            measured_access.metadata(test.server),
            patch.object(admission, "transmit", delayed),
            patch.object(resources, "service_windows", policy),
        ):
            case = study.control.workflow(obs, None, None, None)
        trace = case["trace"]

        def rows(kind):
            return [e["data"] for e in trace["events"] if e["kind"] == kind]

        b = trace["balance"]
        assert not b["discrepancies"] and not b["held"]
        assert len(obs.sent) == b["dispatched"] == 16 - b["uncommitted"]
        assert len(before) == 1 and rows("allowance")[4]["service_class"] == "tool"
        if b["cancelled"]:
            (cancelled,) = rows("not_sent")
            assert cancelled["call"] == rows("send")[-1]["call"]
            assert len(obs.sent) == 4
            for kind in ("service", "receive"):
                assert len(rows(kind)) == 4 and not any(
                    r["call"] == cancelled["call"] for r in rows(kind)
                )
            assert trace["run"]["error"] == "Stopped before send at the dispatch deadline"
        else:
            assert len(obs.sent) == 14 and len(rows("workspace")) == 13
            assert trace["run"]["error"] == "Tool loop stopped by run limits"
            study.verify(case, obs)
        return dict(
            delay=delay,
            borrowing=borrowing,
            window=rows("allowance")[4]["seconds"],
            remaining=before[0],
            dispatched=len(obs.sent),
            uncommitted=b["uncommitted"],
            cancelled=b["cancelled"],
        )
    finally:
        test.doCleanups()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions for the audit")
    for delay in (0, 0.06, 0.13, 0.18, 0.3):
        for borrowing in (False, True):
            print(json.dumps(observe(delay, borrowing)), flush=True)
