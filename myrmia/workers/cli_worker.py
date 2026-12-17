"""Headless coding-CLI worker adapter (claude, codex, agy).

The CLI owns its own tool loop, workspace, and permission system. Myrmia gives
it a scoped job through a command template and collects stdout/exit status.
Templates are user-editable so each adapter can use the account modes and
workflows its provider permits.
"""

import os
import shlex
import subprocess
import time

from .base import Worker, WorkerResult

DEFAULT_TEMPLATES = {
    "claude": "claude -p {prompt} --output-format text --permission-mode acceptEdits",
    "codex": "codex exec --sandbox workspace-write {prompt}",
    "agy": "agy --print {prompt} --output-format text --mode auto",
}


def default_template(kind):
    return DEFAULT_TEMPLATES.get(kind)


class CLIWorker(Worker):
    kind = "cli"

    def __init__(
        self,
        worker_id,
        name="",
        cmd_template=None,
        cli_kind="claude",
        est_cost_per_call=None,
        **config,
    ):
        super().__init__(
            worker_id, name=name, cli_kind=cli_kind, est_cost_per_call=est_cost_per_call, **config
        )
        self.cli_kind = cli_kind
        self.cmd_template = cmd_template or default_template(cli_kind)
        if not self.cmd_template:
            raise ValueError(f"no default template for CLI kind '{cli_kind}'; supply cmd_template")
        # None means "unknown": the provider bills through the user's account,
        # so maximum exposure cannot be bounded. Such workers are ineligible
        # under a hard cash cap.
        self.est_cost_per_call = est_cost_per_call

    def capabilities(self):
        return {"cli-tool-loop", "workspace", f"cli:{self.cli_kind}"}

    def estimate_cost(self, request):
        return self.est_cost_per_call if self.est_cost_per_call is not None else None

    def _build_argv(self, request):
        prompt_file = None
        if request.workspace:
            os.makedirs(request.workspace, exist_ok=True)
            prompt_file = os.path.join(request.workspace, ".myrmia-prompt.txt")
            with open(prompt_file, "w") as f:
                f.write(request.prompt)
        template = self.cmd_template
        if "{prompt}" in template:
            template = template.replace("{prompt}", shlex.quote(request.prompt))
        if "{prompt_file}" in template:
            template = template.replace("{prompt_file}", shlex.quote(prompt_file or ""))
        template = template.replace("{workspace}", shlex.quote(request.workspace or os.getcwd()))
        return shlex.split(template)

    def run(self, request):
        started = time.time()
        try:
            argv = self._build_argv(request)
        except ValueError as exc:
            return WorkerResult(ok=False, error=str(exc), latency_s=round(time.time() - started, 3))
        cwd = request.workspace or os.getcwd()
        try:
            proc = subprocess.run(
                argv,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=request.timeout_s,
                env={**os.environ, "MYRMIA_WORKSPACE": cwd},
            )
        except subprocess.TimeoutExpired:
            return WorkerResult(
                ok=False,
                error=f"timeout after {request.timeout_s}s",
                latency_s=round(time.time() - started, 3),
            )
        except OSError as exc:
            return WorkerResult(
                ok=False,
                error=f"{type(exc).__name__}: {exc}",
                latency_s=round(time.time() - started, 3),
            )
        latency = round(time.time() - started, 3)
        ok = proc.returncode == 0
        content = proc.stdout if ok else (proc.stdout + "\n" + proc.stderr)
        return WorkerResult(
            ok=ok,
            cost_usd=self.est_cost_per_call or 0.0,
            content=content if ok else content.strip(),
            error="" if ok else proc.stderr.strip()[:1000],
            latency_s=latency,
            meta={"returncode": proc.returncode, "cli": self.cli_kind},
        )
