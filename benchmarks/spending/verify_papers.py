"""Build a local sample manifest and probe the pinned native evaluator on copies."""

import hashlib
import importlib.util
import json
from pathlib import Path

if __package__:
    from .qasper import pilot, prediction, render, TRAIN, DEV
else:
    from qasper import pilot, prediction, render, TRAIN, DEV


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_evaluator(native):
    packet = render(
        dict(
            title="Example",
            abstract="First",
            full_text=[],
            figures_and_tables=[dict(caption="Table 1")],
        ),
        "Question?",
    )
    output = []
    for mode in [True, False]:
        for label, expected, ids, score in [
            ("known", ["First"], ["E1"], 1.0),
            ("invented", ["First"], ["E1", "bad"], 2 / 3),
            ("duplicate", ["First"], ["E1", "E1"], 2 / 3),
            ("unanswerable", [], ["bad"], 0.0),
            ("empty", [], [], 1.0),
            ("figure", [] if mode else ["FLOAT SELECTED: Table 1"], ["E2"], 1.0),
            ("missing", [], None, 0.0),
        ]:
            answer = "Yes" if expected else "Unanswerable"
            gold = {
                "id": [
                    dict(answer=answer, evidence=expected, type="boolean" if expected else "none")
                ]
            }
            result = prediction(
                packet, "id", json.dumps(dict(answer=answer, evidence=ids)), text_only=mode
            )
            predictions = (
                {}
                if result is None
                else {
                    "id": dict(
                        answer=result["predicted_answer"], evidence=result["predicted_evidence"]
                    )
                }
            )
            scores = native.evaluate(gold, predictions)
            assert scores["Evidence F1"] == score and scores["Answer F1"] == int(ids is not None)
            output.append(dict(case=label, text_only=mode, scores=scores))
    return output


def manifest(root):
    spec = importlib.util.spec_from_file_location("official", root / "evaluator.py")
    native = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(native)
    rows = []
    train = json.loads((root / TRAIN).read_bytes())
    for pid, qid, packet in pilot(root):
        answers = native.get_answers_and_evidence({pid: train[pid]}, False)[qid]
        evidence = {v for a in answers for v in a["evidence"]}
        missing = evidence - set(packet.references.values())
        rows.append(
            dict(
                paper=pid,
                question=qid,
                bytes=len(packet.text.encode()),
                addresses=len(packet.references),
                captions=len(packet.figures),
                evidence=len(evidence),
                unmapped=len(missing),
                prompt_hash=hashlib.sha256(packet.prompt.encode()).hexdigest(),
                file_hash=hashlib.sha256(packet.text.encode()).hexdigest(),
            )
        )
    return dict(
        hashes={
            f: sha(root / f) for f in [TRAIN, DEV, "qasper.tgz", "evaluator.py", "eval-license"]
        },
        evaluator=json.loads((root / "evaluator-version.json").read_bytes())["sha"],
        sample=rows,
        probes=test_evaluator(native),
    )


if __name__ == "__main__":
    print(json.dumps(manifest(Path.cwd()), indent=2))
