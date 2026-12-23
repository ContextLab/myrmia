"""Additional checks for the live A/P/D planning allocation study."""

import os
from contextlib import ExitStack, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks import queued_trial as trial
from benchmarks.single_return import gate
from myrmia import admission
from myrmia.admission import NotSent, Pool

from . import observe, study
from .reader import checked


class Accounting(observe.Wire):
    """Copy numeric usage before envelope checks, even on a quarantined reply."""

    def __init__(self):
        super().__init__()
        self.counts = []
        self.first_fault = None
        post = self.post

        def account(*args, **kwargs):
            raw = post(*args, **kwargs)
            usage = raw.get("usage") if isinstance(raw, dict) else None
            if isinstance(usage, dict):
                known = {
                    k: v
                    for k, v in usage.items()
                    if k
                    in ("prompt_tokens", "completion_tokens", "total_tokens", "reasoning_tokens")
                    and type(v) is int
                }
                for k, field in (
                    ("completion_tokens_details", "reasoning_tokens"),
                    ("prompt_tokens_details", "cached_tokens"),
                ):
                    details = usage.get(k)
                    if isinstance(details, dict) and type(details.get(field)) is int:
                        known[k] = {field: details[field]}
                self.counts.append(known)
            return raw

        self.post = account

    def watch(self, operation, phase=None):
        def observed(*args, **kwargs):
            if self.failed:
                raise ValueError("Earlier observation failed")
            try:
                value = operation(*args, **kwargs)
                if phase == "metadata":
                    [model] = value["models"]
                    assert model["name"] == trial.MODEL and model["digest"] == trial.DIGEST
                    assert model["context_length"] == 262144
                return value
            except NotSent:
                raise
            except BaseException as exc:
                self.failed = True
                if self.first_fault is None:
                    self.first_fault = {"phase": phase or self.phase, "error": type(exc).__name__}
                raise

        return observed

    def __call__(self, *args, **kwargs):
        return self.watch(super().__call__)(*args, **kwargs)

    @contextmanager
    def monitor(self):
        # A watchdog can expire while its transport thread is still running.
        with (
            patch.object(admission, "transmit", self.watch(admission.transmit, "transport")),
            patch.object(admission, "metadata", self.watch(admission.metadata, "metadata")),
        ):
            yield

    def check(self, trace):
        validate_windows(trace)
        return super().check(trace)


def validate_windows(trace):
    for event in trace["events"]:
        if event["kind"] == "window":
            assert event["data"] == {"source": "Ollama", "window": 262144}


def lanes(home):
    base = home / ".cache/myrmia/service"
    prefix = trial.digest(trial.ENDPOINT.encode()) + "."
    return {base / (prefix + "0")} | {
        path for path in base.glob(prefix + "*") if path.suffix[1:].isdigit()
    }


@contextmanager
def service_lanes():
    """Hold existing lanes and reject new ones at each resource observation."""
    locked = lanes(Path.home())
    with ExitStack() as stack:
        for path in sorted(locked):
            if os.fstat(stack.enter_context(Pool(path).reserve())).st_size:
                raise ValueError("Unresolved service lease")
        yield locked


def check_lanes(locked, folder):
    assert lanes(Path.home()) == locked
    assert not any(path.stat().st_size for path in locked)
    # A worker's fresh profile is separate. Its own leases must be idle on exit.
    for path in lanes(folder / "home"):
        if path.exists():
            with Pool(path).reserve() as fd:
                assert not os.fstat(fd).st_size
    return sorted(path.suffix for path in locked)


def closure_files(case):
    return {
        name: trial.digest((case / name).read_bytes())
        for name in (
            "start.json",
            "before.json",
            "input.json",
            "worker-start.json",
            "capture.json",
            "after.json",
        )
    }


def validate_closures(folder, terminal):
    assert list(terminal["captures"]) == list(terminal["closures"])
    for key, sig in terminal["closures"].items():
        case = folder / key
        closed = checked(case / "closed.json", sig)
        assert closed["files"] == closure_files(case)
        assert closed["digest"] == terminal["captures"][key] == closed["files"]["capture.json"]
        if not key.endswith("-D"):
            validate_windows(checked(case / "capture.json", closed["digest"])["trace"])
        for name in ("before.json", "after.json"):
            snapshot = checked(case / name, closed["files"][name])
            gate.validate(snapshot, before=True)
            trial.loaded(snapshot)
            assert snapshot["idle_lanes"] and ".0" in snapshot["idle_lanes"]


def rehearse(plan=study.ALLOCATION):
    from .run import invoke

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        packages = root / "packages"
        frozen = study.build(packages, plan)
        for arm in "ALD" if plan == study.PASSAGE_TRIAL else "APD":
            folder = root / arm
            folder.mkdir()
            module = (
                "tests.test_format_trial"
                if plan == study.FORMAT_TRIAL
                else "tests.test_live_planning"
            )
            if plan == study.PASSAGE_TRIAL:
                module = "tests.test_passage_trial"
            invoke(folder, packages, arm, "-m", module)
        assert study.packages(packages, plan) == frozen
