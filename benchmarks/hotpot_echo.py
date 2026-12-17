"""Preflight for a second, conditional HotpotQA analysis. No model generation."""

from benchmarks import study_gate
import argparse
import hashlib
from pathlib import Path
import json
from . import complete_hotpot as study
from myrmia.delivery import Llama, canonical, digest


def compare(rows, original, alternate):
    """Fail on even one tokenizer difference. Compare exact article and full prompt IDs."""

    study_gate.legacy_entry("hotpot_echo.compare")
    def models(port):
        return Llama(
            dict(
                endpoint=f"http://127.0.0.1:{port}/v1",
                slots=1,
                model=study.MODEL,
                context=study.LARGE,
            )
        )

    a, b = models(original), models(alternate)
    require_same(a.cfg["identity"], b.cfg["identity"])
    props = a.call("props")
    alternate_props = b.call("props")
    require_same(props["model_path"], alternate_props["model_path"])
    with Path(props["model_path"]).open("rb") as stream:
        weights = hashlib.file_digest(stream, "sha256").hexdigest()
    results = []
    for row in rows:
        docs = study.documents(row["context"])
        texts = ["".join(lines) for _, lines in docs]
        full = study.prompt(row["question"], "".join(texts))
        for text in [*texts, full]:
            first = a.prepare(text, 128)
            second = b.prepare(text, 128)
            require_same(first, second)
            results.append(
                dict(
                    qid=row["id"],
                    sha256=digest(text.encode()),
                    ids=digest(canonical(first["prompt"])),
                    tokens=len(first["prompt"]),
                )
            )
    return dict(
        backend=a.cfg["identity"],
        build=props.get("build_info"),
        weights=weights,
        comparisons=len(results),
        matched=results,
    )


def require_same(a, b):
    if a != b:
        raise ValueError("Model or tokenization mismatch")


if __name__ == "__main__":
    study_gate.legacy_entry("hotpot_echo.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--original", type=int, required=True)
    parser.add_argument("--alternate", type=int, required=True)
    args = parser.parse_args()
    result = compare(study.cases(args.dataset, 16), args.original, args.alternate)
    args.output.write_text(json.dumps(result, indent=2))
    print(result["comparisons"], "identical requests")
