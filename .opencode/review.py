"""Ask the local LM Studio instance for a fresh review of selected text files."""

import argparse
import json
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
ENDPOINT = "http://127.0.0.1:1234/api/v1/chat"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path, help="Implementation and test files")
    parser.add_argument("--checks", type=Path, help="Observed test output to share with Qwen")
    args = parser.parse_args()
    files = [ROOT / "README.md", ROOT / ".opencode/context/issue-1.md", *args.files]
    sections = [f"File: {path.name}\n{path.read_text()}" for path in files]
    if args.checks:
        sections.append("Observed checks:\n" + args.checks.read_text())
    sections.append(
        "Review the supplied implementation for the scripted CSV milestone. Trace repair, "
        "exhaustion, late completion after halt, and replay after dispatch. Distinguish "
        "reproducible defects from future work. Treat user-supplied check output as evidence. "
        "Say whether the implementation passes this milestone and give concise findings."
    )
    config = json.loads((ROOT / "opencode.json").read_text())
    provider, model = config["model"].split("/", 1)
    if provider != "lmstudio":
        parser.error("Select an LM Studio model in opencode.json.")
    payload = {
        "model": model,
        "input": "\n\n".join(sections),
        "reasoning": "off",
        "store": False,
        "max_output_tokens": 2000,
    }
    request = Request(ENDPOINT, json.dumps(payload).encode(), {"Content-Type": "application/json"})
    with build_opener(ProxyHandler({})).open(request, timeout=900) as response:
        result = json.load(response)
    messages = [entry["content"] for entry in result["output"] if entry["type"] == "message"]
    if not messages:
        raise SystemExit("Qwen returned no review.")
    print("\n".join(messages))


if __name__ == "__main__":
    main()
