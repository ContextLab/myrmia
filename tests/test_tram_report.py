"""The offline tram walkthrough must quote the frozen run and its actual handoffs."""

import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "plans/small-worker/ten"


class TramReport(unittest.TestCase):
    def test_embedded_trace(self):
        page = (FOLDER / "tram.html").read_text(encoding="utf-8")
        trace = page.split('<script id="trace" type="application/json">', 1)[1]
        data = json.loads(trace.split("</script>", 1)[0])
        cases = json.loads((ROOT / "benchmarks/worker_ten_b.json").read_text(encoding="utf-8"))
        case = next(q for q in cases if q["id"] == "four-tram-stops")
        self.assertEqual(data["question"], case)
        self.assertEqual([json.loads(s) for s in data["files"][1:]], [f[1] for f in case["files"]])
        for arm in ("exact", "direct", "baseline", "revised"):
            filename = "baseline" if arm == "direct" else arm
            model = "python" if arm == "exact" else "qwen35b"
            with (FOLDER / f"{filename}.jsonl").open(encoding="utf-8") as stream:
                row = next(
                    r
                    for r in map(json.loads, stream)
                    if r.get("case") == case["id"] and r["arm"] == arm and r["model"] == model
                )
            self.assertEqual(data[arm], row)
            if arm in ("direct", "exact"):
                continue
            replay = data[arm + "Replay"]
            self.assertEqual(replay["notes"], [])
            nodes = replay["nodes"]
            self.assertEqual(len(nodes), 9)
            for a in row["attempts"]:
                node = nodes[a["node"] - 1]
                self.assertEqual(node["assignment"], row["prompts"][a["begin"]].split("\n", 1)[1])
                self.assertEqual(node["result"], a["accepted"])
                self.assertEqual(node["status"], a["ended"])
            for h in row["handoffs"]:
                node = nodes[2 * h["step"]]
                self.assertEqual(node["status"], "checked")
                self.assertEqual(node["result"], h["result"])
