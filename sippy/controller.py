"""Controller: owns the task tree, budget reservations, dispatch, checks, and
terminal state for a run. One controller per state directory (enforced by a
lockfile); worker calls execute on a thread pool.

Lifecycle promises (issue #1 design review):
- Reservations are atomic across siblings (single IMMEDIATE transaction).
- Charges are idempotent per attempt; crash-replay converges to the same spend.
- Halt closes the subtree to new work; late results are recorded, never merged.
- A task is only 'done' after its acceptance check passes; otherwise it is
  blocked with a report of what was tried.
"""
import json
import os
import shutil
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import store as st
from .workers import instantiate


def parse_duration(s):
    """Parse '10m', '90s', '1h', or plain seconds into seconds."""
    if s is None:
        return None
    s = str(s).strip().lower()
    if not s:
        return None
    units = {"s": 1, "m": 60, "h": 3600, "d": 86400}
    total = 0.0
    num = ""
    for ch in s:
        if ch.isdigit() or ch == ".":
            num += ch
        elif ch in units:
            total += float(num or 0) * units[ch]
            num = ""
        else:
            raise ValueError(f"cannot parse duration: {s!r}")
    if num:
        total += float(num)  # trailing bare number = seconds
    return total or None


def copy_inputs(inputs, workspace):
    """Copy input files into a task workspace."""
    if not inputs:
        return
    os.makedirs(workspace, exist_ok=True)
    for path in inputs:
        src = os.path.abspath(path)
        if not os.path.isfile(src):
            raise FileNotFoundError(f"input not found: {path}")
        dst = os.path.join(workspace, os.path.basename(src))
        if os.path.abspath(dst) != src:
            shutil.copyfile(src, dst)


def create_planned_tree(store, run_id, plan, run_dir):
    """Create a task tree from a plan dict.

    plan = {"root": {id?, title, goal, check_cmd?, worker?, children?},
            "tasks": [{id?, title, goal, check_cmd?, worker?, inputs?, tier?}]}
    """
    tasks_spec = {t.get("id") or t["title"]: t for t in plan.get("tasks", [])}
    created = {}

    def make(spec, parent_id):
        tid = spec.get("id") or spec["title"]
        ws = os.path.join(run_dir, "tasks", tid)
        os.makedirs(ws, exist_ok=True)
        copy_inputs(spec.get("inputs"), ws)
        task_id = store.create_task(
            run_id, spec.get("title", tid), spec["goal"], parent_id=parent_id,
            check_spec=spec.get("check"), check_cmd=spec.get("check_cmd"),
            worker_id=spec.get("worker"), tier=spec.get("tier"),
            task_id=f"{run_id}:{tid}", workspace=ws)
        created[tid] = task_id
        return task_id

    root_spec = plan.get("root")
    if root_spec:
        child_ids = root_spec.get("children", [])
        root_tid = make(root_spec, None)
        for cid in child_ids:
            spec = tasks_spec.get(cid)
            if spec is None:
                raise ValueError(f"plan references unknown child task: {cid}")
            make(spec, root_tid)
    else:
        for spec in plan.get("tasks", []):
            parent = spec.get("parent")
            parent_tid = created.get(parent) if parent else None
            make(spec, parent_tid)


def create_run_tree(store, goal, check_spec=None, check_cmd=None, cloud_budget=0.0,
                    max_calls=8, deadline_s=None, inputs=None, plan=None, run_id=None,
                    worker_id=None):
    """Create a run and its task tree. Lock-free: safe while a controller runs.

    worker_id pins the root task (and every task in a non-plan run) to a
    specific worker — the explicit escape hatch when a hard cash cap excludes
    workers of unknown cost.
    """
    rid = store.create_run(goal, check_spec=check_spec, check_cmd=check_cmd,
                           cloud_budget=cloud_budget, max_calls=max_calls,
                           deadline_s=deadline_s, run_id=run_id)
    run_dir = os.path.join(store.state_dir, "runs", rid)
    os.makedirs(run_dir, exist_ok=True)
    if plan:
        create_planned_tree(store, rid, plan, run_dir)
    else:
        root_ws = os.path.join(run_dir, "tasks", "root")
        os.makedirs(root_ws, exist_ok=True)
        copy_inputs(inputs, root_ws)
        store.create_task(rid, "root", goal, check_spec=check_spec,
                          check_cmd=check_cmd, worker_id=worker_id,
                          workspace=root_ws)
    return rid


def halt_run(store, run_id):
    """Close a run to new work. Lock-free: the running controller's tick loop
    observes the status change and stops dispatching; late results from
    in-flight calls are recorded but never merged."""
    run = store.get_run(run_id)
    if run is None:
        raise KeyError(f"no such run: {run_id}")
    if run["status"] == st.RUN_ACTIVE:
        store.set_run_status(run_id, st.RUN_HALTED, "halt requested by user")
    for task in store.list_tasks(run_id=run_id):
        if task["status"] not in st.TERMINAL_TASK:
            store.set_task_status(task["id"], st.TASK_HALTED,
                                  "halt: subtree closed to new work")
    store.log_event(run_id, None, "halt", {"run_id": run_id})


def poll_until_settled(store, run_id, timeout=3600, poll_interval=0.05):
    """Wait (without driving) until a run leaves the active state."""
    started = time.time()
    while True:
        run = store.get_run(run_id)
        if run is None:
            raise KeyError(f"no such run: {run_id}")
        if run["status"] != st.RUN_ACTIVE:
            return run
        if timeout and time.time() - started > timeout:
            return store.get_run(run_id)
        time.sleep(poll_interval)


class Controller:
    def __init__(self, store, scripted_responders=None, max_workers=4,
                 repair_limit=2, task_attempt_limit=3):
        self.store = store
        self.scripted_responders = scripted_responders or {}
        self.max_workers = max_workers
        self.repair_limit = repair_limit
        self.task_attempt_limit = task_attempt_limit
        self._executor = ThreadPoolExecutor(max_workers=max_workers,
                                            thread_name_prefix="sippy-worker")
        self._inflight = {}          # attempt_id -> Future
        self._inflight_lock = threading.Lock()
        self._integrating = set()    # task_ids with an integration dispatch in flight
        self._integrating_lock = threading.Lock()
        self._lockfile_path = os.path.join(store.state_dir, ".controller.lock")
        self._acquire_lock()
        self.startup_reconcile()

    def _acquire_lock(self):
        import fcntl
        self._lock_fd = open(self._lockfile_path, "w")
        try:
            fcntl.flock(self._lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self._lock_fd.close()
            raise RuntimeError(
                f"another controller holds {self._lockfile_path}; "
                "only one controller per state dir")

    def close(self):
        self._executor.shutdown(wait=True, cancel_futures=False)
        try:
            import fcntl
            fcntl.flock(self._lock_fd, fcntl.LOCK_UN)
            self._lock_fd.close()
        except Exception:
            pass

    # -- startup reconciliation ------------------------------------------------
    def startup_reconcile(self):
        """Recover from a crash.

        Two orphan states are possible for an attempt left 'dispatched' in the
        database:
        (a) no receipt: the call is lost; mark it failed and requeue the task.
        (b) a receipt exists: the work completed but was never charged. Charge
            it once and continue the pipeline from the receipt, so a replay
            converges to the same spend as the happy path.
        """
        for att in self.store.list_attempts():
            if att["status"] != st.ATTEMPT_DISPATCHED:
                continue
            receipt = self.store.get_receipt(att["id"])
            if receipt is not None:
                self._process_receipt(att)
            else:
                self.store.mark_attempt_failed(
                    att["id"], "lost dispatch (reconciled on restart)")
        # Tasks stuck 'running' with no live attempt go back to ready if the run
        # is still active; the tick loop will re-plan them.
        for run in self.store.list_runs():
            if run["status"] != st.RUN_ACTIVE:
                continue
            for task in self.store.list_tasks(run_id=run["id"]):
                if task["status"] == st.TASK_RUNNING:
                    self.store.set_task_status(task["id"], st.TASK_READY)

    def _process_receipt(self, att):
        """Continue the pipeline from a stored receipt (reconciliation path)."""
        run = self.store.get_run(att["run_id"])
        task = self.store.get_task(att["task_id"])
        if run is None or task is None:
            return
        receipt = self.store.get_receipt(att["id"])
        if receipt is None:
            return
        if run["status"] != st.RUN_ACTIVE:
            # Terminal run: the spend is real, the result is never merged.
            self.store.charge(att["id"], self._attempt_cost(att))
            return
        self._process_success(att, task, run, receipt, self._attempt_cost(att))

    def _attempt_cost(self, att):
        """Cost to charge for an attempt: worker estimate, or 0 for unknown."""
        worker = self.store.get_worker(att["worker_id"]) if att["worker_id"] else None
        if worker is None:
            return att["est_cost"] or 0.0
        if worker["est_cost_per_call"] is None:
            return 0.0  # unknown exposure: never invent a charge
        return float(worker["est_cost_per_call"])

    # -- run lifecycle ------------------------------------------------------------
    def submit(self, goal, check_spec=None, check_cmd=None, cloud_budget=0.0,
               max_calls=8, deadline_s=None, inputs=None, plan=None, run_id=None,
               worker_id=None):
        rid = create_run_tree(self.store, goal, check_spec=check_spec,
                              check_cmd=check_cmd, cloud_budget=cloud_budget,
                              max_calls=max_calls, deadline_s=deadline_s,
                              inputs=inputs, plan=plan, run_id=run_id,
                              worker_id=worker_id)
        self.store.log_event(rid, None, "submitted", {"run_id": rid})
        return rid

    def halt(self, run_id):
        halt_run(self.store, run_id)

    def _run_dir(self, run_id):
        return os.path.join(self.store.state_dir, "runs", run_id)

    # -- dispatch -------------------------------------------------------------------
    def _select_worker(self, task, run):
        workers = self.store.list_workers(enabled_only=True)
        if task["worker_id"]:
            for w in workers:
                if w["id"] == task["worker_id"]:
                    return w
            raise RuntimeError(f"task {task['id']} pins unknown/disabled worker "
                               f"{task['worker_id']!r}")
        cloud_budget = run["cloud_budget"]
        candidates = []
        for w in workers:
            cost = w["est_cost_per_call"]
            if cost is None and cloud_budget is not None:
                # A finite hard cash cap rules out workers whose maximum
                # charge is unknown. They remain reachable by explicit pinning.
                continue
            candidates.append((w["tier"], cost if cost is not None else float("inf"),
                               w["name"], w))
        if not candidates:
            return None
        candidates.sort(key=lambda c: (c[0], c[1], c[2]))
        return candidates[0][3]

    def _build_prompt(self, task, run, extra=""):
        parts = [f"# Goal\n{task['goal']}"]
        if task["check_spec"] or task["check_cmd"]:
            parts.append("# Acceptance check\n" + (task["check_spec"] or task["check_cmd"]))
        notes = self.store.list_guidance(run["id"], unacked_only=True)
        if notes:
            parts.append("# Guidance from the user\n" +
                         "\n".join(f"- (rev {n['revision']}) {n['note']}" for n in notes))
        if task["workspace"] and os.path.isdir(task["workspace"]):
            files = sorted(os.listdir(task["workspace"]))
            if files:
                listing = []
                for name in files:
                    path = os.path.join(task["workspace"], name)
                    if os.path.isfile(path) and os.path.getsize(path) < 8192:
                        try:
                            with open(path) as f:
                                listing.append(f"## {name}\n{f.read()}")
                        except OSError:
                            listing.append(f"## {name}\n<unreadable>")
                    else:
                        listing.append(f"## {name}\n<binary or large>")
                parts.append("# Workspace files\n" + "\n\n".join(listing))
        if extra:
            parts.append(extra)
        parts.append(f"Work in this directory and write results as files: {task['workspace']}")
        return "\n\n".join(parts)

    def _dispatch(self, task, run, kind, extra_prompt="", worker_row=None):
        """Reserve budget, dispatch one attempt, return attempt_id or None."""
        if isinstance(run, str):
            run = self.store.get_run(run)
        if run["status"] != st.RUN_ACTIVE:
            return None
        try:
            worker_row = worker_row or self._select_worker(task, run)
        except RuntimeError as exc:
            self._block(task, run, str(exc))
            return None
        if worker_row is None:
            self._block(task, run, "no eligible worker available")
            return None
        est = 0.0
        if worker_row["est_cost_per_call"] is not None:
            est = float(worker_row["est_cost_per_call"])
        attempt_id = st.new_id("att")
        if not self.store.reserve(run["id"], task["id"], attempt_id,
                                  worker_row["id"], kind, est):
            self._block(task, run, f"budget exhausted before {kind} attempt")
            return None
        self.store.mark_dispatched(attempt_id)
        self.store.set_task_status(task["id"], st.TASK_RUNNING)
        prompt = self._build_prompt(task, run, extra=extra_prompt)
        from .workers import WorkerRequest
        req = WorkerRequest(prompt=prompt, workspace=task["workspace"],
                            timeout_s=self._worker_timeout(run),
                            meta={"task_id": task["id"], "run_id": run["id"],
                                  "kind": kind,
                                  "use_tools": worker_row["kind"] == "openai"})
        future = self._executor.submit(self._run_worker, worker_row, req, attempt_id)
        with self._inflight_lock:
            self._inflight[attempt_id] = future
        future.add_done_callback(lambda f, aid=attempt_id: self._on_attempt_done(aid, f))
        return attempt_id

    def _worker_timeout(self, run):
        if run["deadline"]:
            remaining = run["deadline"] - time.time()
            return max(5.0, min(remaining, 600.0))
        return 300.0

    def _run_worker(self, worker_row, req, attempt_id):
        from .workers import worker_from_row
        worker = worker_from_row(worker_row, self.scripted_responders)
        return worker.run(req)

    def _on_attempt_done(self, attempt_id, future):
        with self._inflight_lock:
            self._inflight.pop(attempt_id, None)
        try:
            result = future.result()
        except Exception as exc:
            self._attempt_crashed(attempt_id, f"{type(exc).__name__}: {exc}")
            return
        try:
            self._handle_result(attempt_id, result)
        except Exception as exc:
            self.store.log_event(None, None, "controller_error",
                                 {"attempt": attempt_id,
                                  "error": f"{type(exc).__name__}: {exc}"})
            self._attempt_crashed(attempt_id, str(exc))

    def _attempt_crashed(self, attempt_id, error):
        att = self.store.get_attempt(attempt_id)
        if att is None:
            return
        self.store.mark_attempt_failed(attempt_id, error)
        task = self.store.get_task(att["task_id"])
        run = self.store.get_run(att["run_id"])
        if task and run and run["status"] == st.RUN_ACTIVE:
            self._maybe_retry_or_block(task, run, error)

    # -- result handling ---------------------------------------------------------
    def _handle_result(self, attempt_id, result):
        att = self.store.get_attempt(attempt_id)
        if att is None:
            return
        run = self.store.get_run(att["run_id"])
        task = self.store.get_task(att["task_id"])
        if run is None or task is None:
            return

        if run["status"] != st.RUN_ACTIVE:
            # Terminal run (halted/failed): a late return is real spend but is
            # never merged into the run.
            self.store.store_receipt(attempt_id, task["id"], run["id"],
                                     result.content if result and result.ok else "")
            att_now = self.store.get_attempt(attempt_id)
            if att_now and att_now["status"] == st.ATTEMPT_DISPATCHED:
                self.store.mark_late(attempt_id)
                if result and result.ok:
                    self.store.charge(attempt_id, result.cost_usd)
            return

        if result is None or not result.ok:
            error = result.error if result else "worker produced no result"
            self.store.mark_attempt_failed(attempt_id, error)
            self._maybe_retry_or_block(task, run, error)
            return

        # Success: charge once, store the receipt, then verify.
        self._process_success(att, task, run, result.content, result.cost_usd)

    def _process_success(self, att, task, run, content, cost):
        """Shared success path: receipt, charge-once, acceptance check, publish.

        Used both for live results and for reconciliation of receipts that
        arrived before a crash, so replay converges to the same spend.
        """
        self.store.store_receipt(att["id"], task["id"], run["id"], content)
        self.store.charge(att["id"], cost)
        self._ack_guidance_for(run["id"], task["id"])
        self.store.set_task_status(task["id"], st.TASK_CHECKING)
        passed, evidence = self._evaluate_check(task, run, content)
        self._record_check(task, run, passed, evidence, att["id"])
        if passed:
            self._on_task_passed(task, run)
        else:
            self._on_task_failed_check(task, run, evidence, att["id"])

    def _evaluate_check(self, task, run, content):
        """Run the task's acceptance check. Returns (passed, evidence)."""
        if task["check_cmd"]:
            return self._run_command_check(task)
        if task["check_spec"]:
            return self._run_rubric_check(task, run, content)
        return True, "no acceptance check defined; result accepted unverified"

    def _run_command_check(self, task):
        ws = task["workspace"] or self.store.state_dir
        try:
            proc = subprocess.run(task["check_cmd"], shell=True, cwd=ws,
                                  capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired:
            return False, "check command timed out after 60s"
        except OSError as exc:
            return False, f"check command failed to run: {exc}"
        out = (proc.stdout or "") + (proc.stderr or "")
        return proc.returncode == 0, out.strip()[:2000] or f"exit code {proc.returncode}"

    def _run_rubric_check(self, task, run, content):
        """Ask a verifier worker to judge the output against the rubric.

        The verification call is a real worker call: it goes through the
        ledger (reserve -> dispatch -> charge) like any other attempt.
        """
        verifier = self._select_verifier(task, run)
        if verifier is None:
            return False, "rubric check defined but no verifier worker available"
        from .workers import WorkerRequest
        prompt = (
            "You are an acceptance checker. Judge whether the OUTPUT satisfies the "
            "ACCEPTANCE CRITERION. Reply with a line starting PASS or FAIL, then one "
            f"short sentence.\n\nACCEPTANCE CRITERION:\n{task['check_spec']}\n\n"
            f"OUTPUT:\n{content[:8000]}"
        )
        req = WorkerRequest(prompt=prompt, max_output_tokens=256, timeout_s=120)
        est = float(verifier["est_cost_per_call"]) if verifier["est_cost_per_call"] is not None else 0.0
        attempt_id = st.new_id("att")
        if not self.store.reserve(run["id"], task["id"], attempt_id,
                                  verifier["id"], "verify", est):
            return False, "budget exhausted before verification"
        self.store.mark_dispatched(attempt_id)
        result = self._run_worker(verifier, req, attempt_id)
        if result is None or not result.ok:
            error = result.error if result else "no result"
            self.store.mark_attempt_failed(attempt_id, error)
            return False, f"verifier failed: {error}"
        self.store.store_receipt(attempt_id, task["id"], run["id"], result.content)
        self.store.charge(attempt_id, result.cost_usd)
        text = (result.content or "").strip()
        upper = text.upper()
        if upper.startswith("PASS") or "\nPASS" in upper:
            return True, text
        if upper.startswith("FAIL") or "\nFAIL" in upper:
            return False, text
        return False, f"verifier verdict unclear: {text[:500]}"

    def _select_verifier(self, task, run):
        workers = self.store.list_workers(enabled_only=True)
        if not workers:
            return None
        # Prefer a worker from a tier at or above the task's tier; else any.
        tier = task["tier"] if task["tier"] is not None else 99
        above = [w for w in workers if w["tier"] <= tier]
        pool = above or workers
        pool = sorted(pool, key=lambda w: (w["tier"], w["name"]))
        return pool[0]

    def _record_check(self, task, run, passed, evidence, attempt_id):
        self.store.log_event(run["id"], task["id"], "check",
                             {"passed": passed, "evidence": evidence[:2000],
                              "attempt": attempt_id})
        check_dir = os.path.join(self._run_dir(run["id"]), "checks")
        os.makedirs(check_dir, exist_ok=True)
        path = os.path.join(check_dir, f"{task['id'].replace(':', '__')}-attempt-"
                            f"{attempt_id.split('-')[-1]}.txt")
        with open(path, "w") as f:
            f.write(("PASS" if passed else "FAIL") + "\n" + (evidence or ""))

    def _on_task_passed(self, task, run):
        self.store.set_task_status(task["id"], st.TASK_DONE)
        with self._integrating_lock:
            self._integrating.discard(task["id"])
        self._publish_output(task, run)
        self._copy_output_to_parent(task, run)
        parent = task["parent_id"]
        if parent:
            self._maybe_integrate_parent(parent, run)

    def _copy_output_to_parent(self, task, run):
        """Give the parent task real files to integrate: copy this task's
        charged receipt into the parent workspace as child-<id>.txt."""
        parent = task["parent_id"]
        if not parent or not task["workspace"]:
            return
        parent_task = self.store.get_task(parent)
        if parent_task is None or not parent_task["workspace"]:
            return
        for att in self.store.list_attempts(task_id=task["id"]):
            if att["status"] == st.ATTEMPT_CHARGED:
                content = self.store.get_receipt(att["id"])
                if content is None:
                    continue
                safe = task["id"].replace(":", "__")
                path = os.path.join(parent_task["workspace"], f"child-{safe}.txt")
                with open(path, "w") as f:
                    f.write(content)
                self.store.log_event(run["id"], parent, "child_output_copied",
                                     {"from": task["id"], "path": path})
                break

    def _publish_output(self, task, run):
        """Copy the task's receipt into the run's artifacts directory."""
        atts = self.store.list_attempts(task_id=task["id"])
        content = None
        for att in atts:
            if att["status"] == st.ATTEMPT_CHARGED:
                content = self.store.get_receipt(att["id"])
                if content is not None:
                    break
        if content is None:
            return
        art_dir = os.path.join(self._run_dir(run["id"]), "artifacts")
        os.makedirs(art_dir, exist_ok=True)
        suffix = att["id"].split("-")[-1] if atts else "0"
        path = os.path.join(art_dir, f"{task['id'].replace(':', '__')}-{suffix}.txt")
        with open(path, "w") as f:
            f.write(content)
        self.store.log_event(run["id"], task["id"], "artifact_published", {"path": path})

    def _maybe_integrate_parent(self, parent_id, run):
        parent = self.store.get_task(parent_id)
        if parent is None or parent["status"] in st.TERMINAL_TASK:
            return
        children = self.store.list_tasks(run_id=run["id"], parent_id=parent_id)
        if not children:
            return
        states = [c["status"] for c in children]
        if any(s in (st.TASK_BLOCKED, st.TASK_FAILED) for s in states):
            failed = [c["id"] for c in children
                      if c["status"] in (st.TASK_BLOCKED, st.TASK_FAILED)]
            self._block(parent, run, f"child task(s) failed: {', '.join(failed)}")
            return
        if all(s == st.TASK_DONE for s in states):
            # Gate: at most one integration dispatch per parent at a time.
            with self._integrating_lock:
                if parent_id in self._integrating:
                    return
                self._integrating.add(parent_id)
            self._dispatch(parent, run, "integrate")

    def _on_task_failed_check(self, task, run, evidence, attempt_id):
        """Check failed: repair within limits, else block with a report."""
        atts = self.store.list_attempts(task_id=task["id"])
        repairs = [a for a in atts if a["kind"] == "repair"]
        if len(repairs) < self.repair_limit and run["status"] == st.RUN_ACTIVE:
            extra = (f"Your previous output FAILED the acceptance check.\n"
                     f"Evidence:\n{evidence[:2000]}\n\n"
                     f"Fix the output and write it again. This is repair attempt "
                     f"{len(repairs) + 1} of {self.repair_limit}.")
            self._dispatch(task, run, "repair", extra_prompt=extra)
        else:
            self._block(task, run, f"acceptance check failed after {len(repairs)} "
                                   f"repair attempt(s): {evidence[:500]}")

    def _maybe_retry_or_block(self, task, run, error):
        atts = self.store.list_attempts(task_id=task["id"])
        if len(atts) < self.task_attempt_limit and run["status"] == st.RUN_ACTIVE:
            # Requeue for the tick loop; the atomic claim there prevents a
            # second dispatcher from racing this one.
            self.store.set_task_status(task["id"], st.TASK_READY,
                                       f"requeue after failure: {error[:300]}")
        else:
            self._block(task, run, f"repeated worker failure: {error[:500]}")

    def _block(self, task, run, reason):
        self.store.set_task_status(task["id"], st.TASK_BLOCKED, reason)
        with self._integrating_lock:
            self._integrating.discard(task["id"])
        blocker_dir = os.path.join(self._run_dir(run["id"]), "blockers")
        os.makedirs(blocker_dir, exist_ok=True)
        path = os.path.join(blocker_dir, f"{task['id'].replace(':', '__')}.json")
        with open(path, "w") as f:
            json.dump({"task_id": task["id"], "run_id": run["id"],
                       "reason": reason, "ts": time.time()}, f, indent=2)
        self.store.log_event(run["id"], task["id"], "blocked", {"reason": reason})
        parent = task["parent_id"]
        if parent:
            self._maybe_integrate_parent(parent, run)

    def _ack_guidance_for(self, run_id, task_id):
        for note in self.store.list_guidance(run_id, unacked_only=True):
            if note["task_id"] is None or note["task_id"] == task_id:
                self.store.ack_guidance(note["id"])

    # -- main loop -------------------------------------------------------------------
    def tick(self):
        """One pass: process ready tasks, enforce deadlines, requeue guided work."""
        progressed = False
        for run in self.store.list_runs():
            if run["status"] != st.RUN_ACTIVE:
                continue
            if run["deadline"] and time.time() > run["deadline"]:
                self.store.set_run_status(run["id"], st.RUN_FAILED,
                                          "deadline exceeded")
                continue
            for task in self.store.list_tasks(run_id=run["id"]):
                # Re-fetch: the snapshot above may be stale by now.
                task = self.store.get_task(task["id"])
                if task is None:
                    continue
                # Guidance notes targeting a finished task requeue it for a recheck.
                if task["status"] == st.TASK_DONE:
                    notes = [n for n in self.store.list_guidance(run["id"], True)
                             if n["task_id"] == task["id"]]
                    if notes:
                        self.store.set_task_status(task["id"], st.TASK_READY)
                        task = self.store.get_task(task["id"])
                if task["status"] != st.TASK_READY:
                    continue
                # Atomic claim: exactly one dispatcher acts on a ready task.
                if not self.store.claim_task(task["id"], st.TASK_READY,
                                             st.TASK_RUNNING):
                    continue
                try:
                    if self._process_ready_task(task, run):
                        progressed = True
                except Exception as exc:
                    self.store.log_event(run["id"], task["id"], "tick_error",
                                         {"error": f"{type(exc).__name__}: {exc}"})
                    self._block(task, self.store.get_run(run["id"]), str(exc))
            self._settle_run(run["id"])
        return progressed

    def _settle_run(self, run_id):
        """Finalize an active run once every task is terminal and nothing is
        in flight. Mirrors the logic in run_until_complete so serve mode and
        CLI mode agree on run status."""
        run = self.store.get_run(run_id)
        if run is None or run["status"] != st.RUN_ACTIVE:
            return
        with self._inflight_lock:
            live = any(not f.done() for aid, f in self._inflight.items()
                       if (att := self.store.get_attempt(aid)) and att["run_id"] == run_id)
        if live:
            return
        tasks = self.store.list_tasks(run_id=run_id)
        if not tasks or not all(t["status"] in st.TERMINAL_TASK for t in tasks):
            return
        root = self.store.get_task(run["root_task_id"]) if run["root_task_id"] else None
        if root and root["status"] == st.TASK_DONE:
            self.store.set_run_status(run_id, st.RUN_COMPLETED)
        else:
            reasons = [t["error"] for t in tasks
                       if t["status"] in (st.TASK_BLOCKED, st.TASK_FAILED)]
            self.store.set_run_status(
                run_id, st.RUN_FAILED,
                "; ".join(dict.fromkeys(r for r in reasons if r)) or
                "run settled with incomplete tasks")

    def _process_ready_task(self, task, run):
        """Dispatch work for a ready task. Returns True if progress was made."""
        run = self.store.get_run(run["id"]) if isinstance(run, str) else run
        if run["status"] != st.RUN_ACTIVE:
            return False
        children = self.store.list_tasks(run_id=run["id"], parent_id=task["id"])
        if children:
            self.store.set_task_status(task["id"], st.TASK_RUNNING)
            made = False
            for child in children:
                if child["status"] == st.TASK_READY:
                    if self._process_ready_task(child, run):
                        made = True
            return made
        attempt_id = self._dispatch(task, run, "solve")
        return attempt_id is not None

    def _run_settled(self, run_id):
        """True when no in-flight attempt remains and every task is terminal."""
        with self._inflight_lock:
            live_run_ids = set()
            for aid, f in self._inflight.items():
                if not f.done():
                    att = self.store.get_attempt(aid)
                    if att:
                        live_run_ids.add(att["run_id"])
        if run_id in live_run_ids:
            return False
        run = self.store.get_run(run_id)
        if run is None:
            return True
        tasks = self.store.list_tasks(run_id=run_id)
        return all(t["status"] in st.TERMINAL_TASK for t in tasks)

    def run_until_complete(self, run_id, poll_interval=0.05, timeout=None,
                            stall_rounds=200):
        """Drive the controller until the run settles or times out.

        A run that makes no progress with nothing in flight is declared failed
        after `stall_rounds` consecutive idle rounds instead of hanging forever.
        """
        started = time.time()
        idle = 0
        while True:
            progressed = self.tick()
            run = self.store.get_run(run_id)
            if run is None:
                raise KeyError(f"no such run: {run_id}")
            if run["status"] != st.RUN_ACTIVE:
                return run
            if self._run_settled(run_id):
                # All tasks terminal but the run is still active: derive its fate.
                tasks = self.store.list_tasks(run_id=run_id)
                root = self.store.get_task(run["root_task_id"]) if run["root_task_id"] else None
                if root and root["status"] == st.TASK_DONE:
                    self.store.set_run_status(run_id, st.RUN_COMPLETED)
                else:
                    reasons = [t["error"] for t in tasks
                               if t["status"] in (st.TASK_BLOCKED, st.TASK_FAILED)]
                    self.store.set_run_status(
                        run_id, st.RUN_FAILED,
                        "; ".join(dict.fromkeys(r for r in reasons if r)) or
                        "run settled with incomplete tasks")
                return self.store.get_run(run_id)
            with self._inflight_lock:
                futures = list(self._inflight.values())
            if futures:
                idle = 0
                for f in futures:
                    try:
                        f.result(timeout=max(1.0, (timeout or 3600) -
                                             (time.time() - started)))
                    except Exception:
                        pass  # the done callback handles failures; keep looping
            else:
                idle = 0 if progressed else idle + 1
                time.sleep(poll_interval)
            if idle > stall_rounds:
                self.store.set_run_status(run_id, st.RUN_FAILED,
                                          "no progress: tasks stuck without in-flight attempts")
                return self.store.get_run(run_id)
            if timeout and time.time() - started > timeout:
                run = self.store.get_run(run_id)
                if run and run["status"] == st.RUN_ACTIVE:
                    self.store.set_run_status(run_id, st.RUN_FAILED,
                                              "controller timeout")
                return self.store.get_run(run_id)