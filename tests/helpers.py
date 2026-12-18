"""Shared test helpers: build a store + controller with controllable scripted workers."""

import os
import shutil
import tempfile

from myrmia.controller import Controller
from myrmia.store import Store
from myrmia.workers.base import WorkerResult


class Scenario:
    """A test fixture holding a state dir, store, controller, and a scripted
    worker whose responses are driven by a callable the test supplies."""

    def __init__(
        self, responder=None, cloud_budget=0.0, max_calls=8, max_workers=4, service_slots=1
    ):
        self.state_dir = tempfile.mkdtemp()
        self.store = Store(self.state_dir)
        self.store.service_slots = service_slots
        self.responder = responder or (lambda req: WorkerResult(ok=True, content=""))
        self.calls = []  # every WorkerRequest the scripted worker received

        def _recordingResponder(request):
            self.calls.append(request)
            out = self.responder(request)
            if isinstance(out, str):
                out = WorkerResult(ok=True, content=out)
            return out

        self.store.upsert_worker(
            "w-script",
            "scripted",
            "scripted",
            tier=1,
            enabled=True,
            model="csv-demo",
            est_cost_per_call=0.0,
        )
        # Per-controller responder: no global registry leakage between tests.
        self.controller = Controller(
            self.store,
            scripted_responders={"csv-demo": _recordingResponder},
            max_workers=max_workers,
        )

    def task_workspace(self, task_id):
        task = self.store.get_task(task_id)
        return task["workspace"] if task else None

    def close(self):
        self.controller.close()
        self.store.close()
        shutil.rmtree(self.state_dir, ignore_errors=True)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


def write(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(content)


def read(path):
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return f.read()
