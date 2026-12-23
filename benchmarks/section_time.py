"""Offline comparisons using recorded durations and a delayed synthetic transport."""

import functools
import json
import math
import operator
import time
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from myrmia import Client, admission, resources
from tests.test_models import reply

TIMING = Path("plans/allocation/section-time.json")


def sizing():
    row = json.loads(TIMING.read_bytes())
    samples = row["service_s"]
    durations = functools.reduce(operator.iadd, samples.values(), [])
    assert len(durations) == 22
    floor = row["floors"][0]
    assert (
        floor
        == resources.profile({"test": [(n, True) for n in samples["paper-B"]]})["test"][
            "conservative"
        ]
    )
    spare = row["remaining"] - row["save"] - sum(row["floors"])
    for factor in (0, 0.10, 0.25, 1):
        window = floor + min(floor * factor, spare / 100)
        print(
            f"{factor:.0%}",
            round(window, 3),
            sum(x < window - 0.003 for x in durations),
            "of",
            len(durations),
        )
    return resources.service_windows(
        row["remaining"], row["floors"], weights=row["weights"], protected=row["save"], section=True
    )


def pressure(seconds, *, use_extra):
    """Consume the whole active share, then update the profile before the next read."""
    history = [(5.0, True)] * 3
    extra = 0
    for n in range(5, 0, -1):
        price = resources.profile({"read": history})["read"]["conservative"]
        windows = resources.service_windows(
            seconds, [price] * n + [0, 0], protected=1, section=use_extra
        )
        extra += windows[0] - price
        history.append((windows[0], True))
        seconds -= windows[0]
    return {"lent": extra, "final_read": history[-1][0], "left_after_save": seconds - 1}


def timed(enabled, delay, *, tool=False):
    """Use real controller clocks but a local test double in place of a model."""
    waits = []
    effective = []
    policy = resources.service_windows

    def allocate(*args, **kwargs):
        if not enabled:
            kwargs["section"] = False
        return policy(*args, **kwargs)

    def post(url, payload, headers=None, timeout=None):
        waits.append(admission.before_post(timeout))
        if len(waits) <= 3:
            time.sleep(0.4)
        elif len(waits) == 4:
            [interval] = client._store.active_sends.values()
            assert isinstance(interval, resources.ExtendedSection) == enabled
            effective.append(interval[1] - interval[0])
            time.sleep(delay)
            if tool:
                return dict(reply('MYRMIA {"list":0}'), model="mock")
        text = payload["messages"][0]["content"]
        answer = 'PASS "Blue" "15"' if "acceptance checker" in text.lower() else "Blue 15"
        return dict(reply(answer), model="mock")

    with TemporaryDirectory() as folder, Client(folder) as client:
        worker = client.add_worker("mock", endpoint="http://127.0.0.1:18999/v1")
        with (
            patch.object(client._store, "transport_slot", return_value=nullcontext()),
            patch(
                "myrmia.documents._get_json",
                return_value={
                    "model_alias": "mock",
                    "default_generation_settings": {"n_ctx": 262144},
                },
            ),
            patch.object(resources, "service_windows", allocate),
            patch("myrmia.workers.openai_compat._post_json", side_effect=post),
        ):
            run = client.submit_prompt(
                "Report the Blue count.",
                files={"input.txt": "Blue 15 units.\n" * 3720},
                worker=worker,
                sole_model=True,
                plan=False,
                max_calls=16,
                deadline=60,
            ).wait(10)
            trace = run.submission_trace()
            assert not client._store.active_sends
            events = trace["events"]

            def rows(kind):
                return [e["data"] for e in events if e["kind"] == kind]

            record = rows("allowance")[3]
            assert 0 < waits[3] <= effective[0] <= record["seconds"]
            assert all(not w["floors"][0] for w in rows("allowance")[:3])
            assert record["floors"][0] > 0
            assert math.isclose(
                record.get("section_extra_s", 0),
                record["floors"][0] * resources.SECTION_HEADROOM if enabled else 0,
            )
            balance = trace["balance"]
            assert not balance["discrepancies"] and not balance["held"]
            assert balance["dispatched"] == len(waits) == len(rows("service"))
            if run.status == "completed":
                assert len(waits) == 8 + tool and not balance["without_reply"]
                if tool:
                    assert rows("service")[3]["service_class"] == "tool"
                    assert rows("allowance")[4]["floors"][0] == record["floors"][0]
                else:
                    assert (
                        rows("allowance")[4]["floors"][0]
                        == max(e["elapsed_s"] for e in rows("service")[:4])
                        * resources.SERVICE_MARGIN
                    )
                assert rows("send")[-1]["role"]["kind"] == "verify"
                assert [p.read_text() for p in run.artifacts()] == ["Blue 15"]
            else:
                assert run.status == "failed" and len(waits) == 4 and balance["without_reply"] == 1
                assert rows("transport_error")[0]["call"] == rows("send")[3]["call"]
                assert rows("service")[-1]["turn"] == "timeout"
                assert not run.artifacts()
                # Allow the late test double to finish before starting another condition.
                time.sleep(max(0, delay - waits[-1]) + 0.05)
                assert run.submission_trace() == trace
            return {
                "floor": record["floors"][0],
                "extra": record.get("section_extra_s", 0),
                "nominal": record["seconds"],
                "at_service_start": effective[0],
                "timeout": waits[3],
                "status": run.status,
                "calls": len(waits),
                "left": balance["uncommitted"],
            }


def original_trial():
    if not __debug__:
        raise RuntimeError("Enable verification")
    windows = sizing()
    print("Nominal windows", windows)
    assert [round(w, 3) for w in windows] == [9.293, 7.434, 218.960, 172.297, 172.297]
    for enabled in (False, True):
        print("Pressure", enabled, pressure(100, use_extra=enabled))
        try:
            tight = pressure(55, use_extra=enabled)
        except ValueError as exc:
            assert enabled and str(exc) == resources.MANDATORY_MISS
            print("Tight", enabled, str(exc))
        else:
            assert not enabled and round(tight["left_after_save"], 3) == 2.706
            print("Tight", enabled, tight)
        for delay, complete in ((0.45, True), (0.56, enabled), (0.75, False)):
            result = timed(enabled, delay)
            print(enabled, delay, result, flush=True)
            if (result["timeout"] > delay) != complete:
                raise RuntimeError(
                    "Inconclusive timing. The measured window missed the test range."
                )
            assert result["status"] == ("completed" if complete else "failed")
    tool = timed(True, 0.45, tool=True)
    print("Tool", tool)
    assert tool["status"] == "completed"


if __name__ == "__main__":
    # Preserve the first study's rule when replaying its predictions.
    with patch.object(resources, "SECTION_HEADROOM", 0.25):
        original_trial()
