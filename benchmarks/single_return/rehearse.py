"""Unrelated rehearsals only. Replace transport at the installed client boundary."""

from pathlib import Path
from unittest.mock import patch
import json
import runpy
import sys


def offline(event, args):
    if event == "socket.connect":
        raise RuntimeError("No network in the rehearsal caller")


sys.addaudithook(offline)

model = "qwen4:35b-a3b-dflash2-nvfp4"
ps = {"models": [dict(name=model, context_length=262144)]}
case = Path.cwd().name
if case == "3":
    sys.argv[0] = "myrmia"
    runpy.run_module("myrmia", run_name="__main__")
    sys.exit()
assert Path("prompt").read_text().startswith("Write rehearsal.txt ")
responses = iter(
    [
        json.dumps(
            dict(title="Test", instructions="Write the note.", check="Check the note.", subtasks=[])
        ),
        "Museum entrance\nUse the red door.",
        'PASS "Use the red door."' if case == "1" else 'PASS "## rehearsal.txt"',
    ]
)


def post(url, payload, *args, **kwargs):
    message = dict(role="assistant", content=next(responses))
    if payload["reasoning_effort"] == "medium":
        message["reasoning"] = "private"
    return dict(
        model=model,
        choices=[dict(message=message, finish_reason="stop")],
        usage=dict(prompt_tokens=170, completion_tokens=61, total_tokens=231),
    )


with (
    patch("myrmia.documents._get_json", return_value=ps),
    patch("myrmia.workers.openai_compat._get_json", return_value=ps),
    patch("myrmia.workers.openai_compat._post_json", side_effect=post),
):
    runpy.run_path("captures/request.py")
