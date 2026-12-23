"""Exercise the installed callers on unrelated data, with network disabled."""

import json
import runpy
import sys
from pathlib import Path
from unittest.mock import patch


def offline(event, args):
    if event == "socket.connect":
        raise RuntimeError("No network in the rehearsal caller")


def post(url, payload, **kw):
    text = str(payload["messages"])
    content = "Maple"
    if "acceptance checker" in text.lower():
        content = 'PASS "Maple"' if Path.cwd().name != "4" else "FAIL Wrong species"
    elif "subtasks" in text:
        content = json.dumps(
            {
                "title": "Species",
                "instructions": "Use the text",
                "check": "Check species",
                "subtasks": [],
            }
        )
    return {
        "model": MODEL,
        "choices": [
            {"message": {"role": "assistant", "content": content}, "finish_reason": "stop"}
        ],
        "usage": {"prompt_tokens": 200, "completion_tokens": 10, "total_tokens": 210},
    }


if __name__ == "__main__":
    if len(sys.argv) > 1:
        sys.addaudithook(offline)
        assert Path("prompt").read_text().startswith("Write trees.txt")
        MODEL = "qwen4:35b-a3b-dflash2-nvfp4"
        ps = {"models": [{"name": MODEL, "context_length": 262144}]}
        with (
            patch("myrmia.documents._get_json", return_value=ps),
            patch("myrmia.workers.openai_compat._get_json", return_value=ps),
            patch("myrmia.workers.openai_compat._post_json", side_effect=post),
        ):
            sys.argv = sys.argv[1:]
            if sys.argv[0] == "myrmia":
                runpy.run_module("myrmia", run_name="__main__")
            else:
                sys.argv = sys.argv[1:]
                runpy.run_path(sys.argv[0])
    else:
        import tempfile

        from .freeze import freeze
        from .run import run

        directory = Path(tempfile.mkdtemp()).resolve()
        print(directory, flush=True)
        inline = {"prompt": "Write trees.txt with the word Maple.", "inputs": {}}
        short = {
            "prompt": "Write trees.txt with the species from species.txt.",
            "inputs": {"species.txt": "Maple"},
        }
        long = {"prompt": short["prompt"], "inputs": {"species.txt": ("Maple\n" * 16000)[:88901]}}
        freeze(directory, [inline, short, long, short, long, inline])
        run("start", directory)
        run("recover", directory)
