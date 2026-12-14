"""Build a comparison with isolated module owners and independently replayable checks."""

import argparse
import json
import re
import time
from pathlib import Path

from myrmia import Client, WorkerRequest
from myrmia.artifacts import html_document
from myrmia.workers.openai_compat import OpenAICompatWorker, local_chat_model
from .briefs import BRIEFS, SPECS


def attach(name, html):
    """Supply the same external input to every version, outside inference."""
    if name != "atlas":
        return html
    data = (Path(__file__).parents[1] / "data/ridgecrest.json").read_text()
    script = "<script>window.eventsData=" + data.replace("<", "\\u003c") + "</script>"
    marker = re.search(r"<(?:head\b[^>]*>|script\b)", html, flags=re.I)
    pos = marker.end() if marker and marker[0].lower().startswith("<head") else 0
    if not pos:
        start = re.match(r"\s*<!doctype html>", html, re.I)
        pos = start.end() if start else 0
    return html[:pos] + script + html[pos:]


def fragment(text, layout):
    blocks = re.findall(r"```(?:html|javascript|js|css)?\s*\n(.*?)\n```", text, re.S | re.I)
    if len(blocks) == 1:
        text = blocks[0]
    if layout:
        return re.sub(r"<!doctype[^>]*>|</?(?:html|head|body)\b[^>]*>", "", text, flags=re.I)
    return re.sub(r"^\s*<script>|</script>\s*$", "", text, flags=re.I)


def assemble(name, parts):
    _, roles = SPECS[name]
    scripts = "\n".join("<script>\n" + parts[r] + "\n</script>" for r in roles[1:])
    return attach(
        name,
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1"><title>'
        + BRIEFS[name].split(",")[0].removeprefix("Build ")
        + "</title></head><body>"
        + parts["layout"]
        + "\n"
        + scripts
        + "</body></html>",
    )


def request(model, prompt, output, limit=16000):
    if output.exists():
        raise FileExistsError(output)
    start = time.monotonic()
    answer = model.run(
        WorkerRequest(prompt=prompt, max_output_tokens=limit, temperature=0.2, timeout_s=650)
    )
    record = dict(
        prompt=prompt,
        model=model.model,
        seconds=time.monotonic() - start,
        usage=answer.usage,
        error=answer.error,
        text=answer.content,
    )
    with output.open("x", encoding="utf-8") as stream:
        json.dump(record, stream, ensure_ascii=False)
    print(output, record["seconds"], answer.usage, answer.error, flush=True)
    if not answer.ok:
        raise RuntimeError(answer.error)
    return answer.content


def build(name, folder, model, team_only=False):
    brief = BRIEFS[name]
    api, roles = SPECS[name]
    folder.mkdir(parents=True, exist_ok=team_only)
    if (folder / "team.html").exists():
        raise FileExistsError(folder / "team.html")
    if not team_only:
        try:
            raw = request(model, brief, folder / "solo.json")
            page = attach(name, html_document(raw))
        except (RuntimeError, ValueError) as exc:
            print("Direct response unavailable", exc, flush=True)
        else:
            (folder / "solo.html").write_text(page, encoding="utf-8")
    prompts = {
        r: brief
        + "\n\n"
        + api
        + f"\n\nYOUR ASSIGNMENT: {r} only. Deliver production-ready code for that part. Return ONLY the fragment, no fences or commentary. Stay under 3500 tokens."
        for r in roles
    }

    def implement(req):
        role = req.meta["task_id"].split(":")[-1]
        checkpoint = folder / (role + ".json")
        if checkpoint.exists():
            prior = json.loads(checkpoint.read_text())
            if prior["prompt"] != prompts[role] or prior["model"] != model.model or prior["error"]:
                raise ValueError(f"Invalid checkpoint for {role}")
            raw = prior["text"]
        else:
            raw = request(model, prompts[role], checkpoint, 5600)
        return fragment(raw, role == "layout")

    def integrate(req):
        parts = {}
        for role in roles:
            (path,) = Path(req.workspace).glob(f"child-*__{role}-0.txt")
            parts[role] = path.read_text()
        return assemble(name, parts)

    with Client(folder / "state", max_workers=1, task_attempt_limit=1) as client:
        worker = client.scripted("specialist", implement)
        owner = client.scripted("link", integrate)
        plan = dict(
            root=dict(id="page", goal=brief, worker=owner, children=list(roles)),
            tasks=[dict(id=r, goal=prompts[r], worker=worker) for r in roles],
        )
        run = client.submit_plan(brief, plan, max_calls=len(roles) + 1, deadline="45m").wait(
            only=True
        )
        if run.status != "completed":
            raise RuntimeError(run.snapshot()["run"]["error"])
        with (folder / "team.html").open("xb") as file:
            file.write(run.artifacts()[0].read_bytes())
    print("assembled", name, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=BRIEFS)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--model", required=True)
    parser.add_argument("--team-only", action="store_true")
    args = parser.parse_args()
    if not local_chat_model(args.model):
        parser.error("Choose a local LM Studio model")
    build(args.name, args.folder, OpenAICompatWorker("local", model=args.model), args.team_only)
