"""Collect, replay and display a frozen single-attachment development task."""

from dataclasses import dataclass
import json
from types import SimpleNamespace

from . import capacity_report, paper_series as series, study
from .capacity_trial import read, require, service, settings, trial

ORDER = "ADP"


@dataclass(frozen=True)
class WorkRequest:
    name: str
    product: str
    title: str
    exercise: str
    request_label: str

    @property
    def public(self):
        return study.ROOT / "plans/allocation" / self.name

    def assignment(self):
        files = {
            name: (self.public / name).read_bytes()
            for name in ("prompt.txt", "paper.txt", "key.md", "plan.md")
        }
        packet = SimpleNamespace(
            prompt=files["prompt.txt"].decode().removesuffix("\n"), text=files["paper.txt"].decode()
        )
        return dict(
            paper=self.name,
            order=ORDER,
            model=trial.MODEL,
            digest=trial.DIGEST,
            product=self.product,
            settings={k: settings(k) for k in ORDER},
            inputs={k: trial.digest(v) for k, v in files.items()},
        ), packet

    def run(self, root):
        require(not trial.command("git", "status", "--porcelain"), "Use a clean checkout")
        require(trial.command("git", "rev-parse", "HEAD:myrmia") == self.product, "Product changed")
        item = self.assignment()
        root.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        require(not root.exists(), "Attempt exists")
        service.headroom(service.resources(root.parent), loading=True)
        root.mkdir(mode=0o700)
        series.execute(root / "series", trial.command("git", "rev-parse", "HEAD"), [item])

    def prepare(self, root):
        item = self.assignment()
        replayed = series.replay_assignments(root, [item])
        _, source = item
        results = replayed[0][2] if replayed else {}
        replies = {
            trial.digest(answer.encode()): answer
            for _, answer in results.values()
            if answer is not None
        }
        packet = dict(
            prompt=source.prompt,
            attachment=source.text,
            key=(self.public / "key.md").read_text(),
            replies=dict(sorted(replies.items())),
        )
        return results, packet

    def walkthrough(self, root, results):
        """Use the existing step reader. Adapt only the script after the escaped recording."""
        _, source = self.assignment()
        grades = {k: dict(eligible=text is not None) for k, (_, text) in results.items()}
        html = capacity_report.reading(root / "0", source, results, grades, index=0)
        head, marker, script = html.rpartition("const arms = ")
        require(marker and "row.score.malformed" in script, "Missing paper template")
        start = script.index("row.score.malformed")
        end = script.index("\n  );", start)
        script = (
            script[:start]
            + f"""row.score.eligible
      ? "Eligible for independent review. See the {self.name} report."
      : "No eligible reply. See the recorded outcome above.","""
            + script[end:]
        )
        for old, new in (
            (
                'if (d.trace.run?.error) literal(result, d.trace.run.error, "prompt");',
                """const cause = d.trace.run?.error || (!d.trace.run && named(d.trace.events, "error").at(-1)?.message);
    if (cause) literal(result, cause, "prompt");""",
            ),
            ('" free · "', '" unused · "'),
            ("QASPER training", self.exercise),
            ('"Paper " + (Number(key.split("-")[0]) + 1)', json.dumps(self.title)),
            ("Benchmark question and format", self.request_label),
            (
                "Benchmark request with its required answer format. The recorded run used no operator assistance. Grading took place afterwards.",
                "Original request and attachment. No operator supplied a plan or answered questions.",
            ),
            ("Full paper", "Full packet"),
            ("The paper follows", "The packet follows"),
            ("including the paper", "including the packet"),
            ("No paper passage", "No packet passage"),
            ("Native scores and automatic checks", "Eligibility"),
            ("Recorded costs and scoring", "Recorded costs and eligibility"),
        ):
            require(old in script, "Changed template: " + old)
            script = script.replace(old, new)
        return head + marker + script

    def report(self, root):
        results, packet = self.prepare(root)
        blind = root.parent / "blind.json"
        if not blind.exists():
            trial.save(blind, packet)
        require(read(blind) == packet, "Changed review copy")
        if results:
            (root.parent / "walkthrough.html").write_text(self.walkthrough(root, results))
        rows = {}
        failure = root / "0/failure.json"
        stop = read(failure) if failure.exists() else {}
        for arm in ORDER:
            folder = root / "0" / arm
            if arm not in results:
                if arm in stop.get("attempted", []):
                    state = "interrupted"
                elif arm in stop.get("opened", []):
                    state = "setup_interrupted"
                else:
                    state = "unstarted"
                rows[arm] = dict(state=state)
                continue
            info, answer = results[arm]
            entry = dict(
                info,
                state="closed",
                reply=None if answer is None else trial.digest(answer.encode()),
                seal=trial.digest((root / "0" / (arm + ".json")).read_bytes()),
            )
            if arm != "D":
                events = read(folder / "capture.json")["trace"]["events"]
                for kind in ("draft", "assignment"):
                    entry[kind] = [
                        len((e["data"]["fields"] or {}).get("subtasks") or [])
                        for e in events
                        if e["kind"] == kind
                    ]
            rows[arm] = entry
        stopped = (root / "stop.json").exists()
        return dict(
            commit=read(root / "freeze.json")["commit"],
            stopped=stopped,
            terminal=trial.digest(
                (root / ("stop.json" if stopped else "complete.json")).read_bytes()
            ),
            review=trial.digest(blind.read_bytes()),
            arms=rows,
        )
