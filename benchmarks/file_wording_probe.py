"""Replay the four pre-implementation probes on the *baseline* code only.

Run from the current checkout with python -m benchmarks.file_wording_probe.
No independent questions, model calls or production changes.
"""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import re
from unittest.mock import patch


def probe(groups):
    from myrmia import allocation as a
    from benchmarks import intent

    assert Path(a.__file__).resolve().is_relative_to(Path.cwd())
    base = a._IN_FILE.pattern
    nouns = (
        "recommendation|proposal|analysis|comparison|assessment|decision|recap|digest|overview|plan|"
        "guide|how-to|update|notice|announcement|advisory|message|email|invitation|reminder|bulletin|"
        "newsletter|statement|response|answer|review|briefing|checklist|schedule|itinerary|agenda|"
        "instructions|minutes|transcript|abstract|outline|draft|manual|script|blurb|description|explanation|write-up"
    )
    mod = (
        "action|event|delivery|internal|executive|staff|customer|customer-facing|public|public-facing|"
        "written|one-page|one-paragraph|plain-text|plain-language|concise|polished|weekly|daily|morning|"
        "evening|formal|friendly|technical|budget|safety|incident|project|board|progress|handover|shift|"
        "opening|closing|vendor|training|press|launch|research|status|purchase"
    )
    verbs = "write|save|create|produce|generate|output"

    def variant(n, m, v):
        return re.compile(
            base.replace("handoff|file)", f"handoff|file|{n})")
            .replace("separate|detailed)", f"separate|detailed|{m})")
            .replace(verbs, v)
        )

    nouns = "|".join(sorted(nouns.split("|")))
    methods = {
        "original": a._IN_FILE,
        "any": variant(r"[\w-]+", r"[\w-]+", verbs),
        "named": variant(nouns, mod, verbs),
        "phrases": variant(
            nouns, mod, verbs + "|draft|prepare|compose|make|deliver|provide|return"
        ),
    }
    for name, rows in groups.items():
        for method, rx in methods.items():
            with patch.object(a, "_IN_FILE", rx):
                pred = [intent.current(r["goal"], r["inputs"]) for r in rows]
            pairs = list(zip(rows, pred, strict=True))
            print(
                name,
                method,
                "exact",
                sum(r["outputs"] == p for r, p in pairs),
                "extra",
                sum(len(set(p) - set(r["outputs"])) for r, p in pairs),
            )


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "--worker":
        sys.path.insert(0, str(Path.cwd()))
        probe(json.load(sys.stdin))
    else:
        from .file_wording import prior, BASE

        with TemporaryDirectory() as tmp:
            src = subprocess.check_output(["git", "archive", BASE, "myrmia", "benchmarks"])
            subprocess.run(["tar", "-xf", "-", "-C", tmp], input=src, check=True)
            subprocess.run(
                [sys.executable, "-IB", Path(__file__).resolve(), "--worker"],
                input=json.dumps(prior()).encode(),
                cwd=tmp,
                check=True,
            )
