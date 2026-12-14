"""Rebuild named modules from a review. Preserve the original page and all unedited parts."""

import argparse
import hashlib
import json
from pathlib import Path

from myrmia import Client
from myrmia.artifacts import apply_edits
from myrmia.workers.openai_compat import OpenAICompatWorker, local_chat_model
from .briefs import SPECS
from .studio import assemble, fragment, request


def revise(name, folder, model, notes, parent="team", version="revision", patch=False):
    _, roles = SPECS[name]
    for key in (version, parent):
        if not key.isidentifier() or key in roles or key == "solo":
            raise ValueError("Use a unique version name")
    if version == "team" or any(folder.glob(version + ".*")):
        raise ValueError("Choose a new version name for each attempt")
    if (
        not isinstance(notes, dict)
        or not notes
        or set(notes) - set(roles)
        or not all(isinstance(n, str) and n.strip() for n in notes.values())
    ):
        raise ValueError("Select existing roles for revision")
    origins = (
        dict.fromkeys(roles, "team")
        if parent == "team"
        else json.loads((folder / f"{parent}.manifest.json").read_text())["origins"]
    )

    if set(origins) != set(roles) or not all(v.isidentifier() for v in origins.values()):
        raise ValueError("Invalid parent manifest")

    def path(role, label):
        return folder / ((label + "." if label != "team" else "") + role + ".json")

    def part(r):
        doc = json.loads(path(r, origins[r]).read_text())
        return fragment(doc["text"], r == "layout")

    before = assemble(name, {r: part(r) for r in roles})
    if before.encode() != (folder / f"{parent}.html").read_bytes():
        raise ValueError("Parent does not match the recorded modules")
    prompts = {}
    for role, note in notes.items():
        original = json.loads(path(role, "team").read_text())["prompt"]
        prompts[role] = (
            original
            + "\n\nRepair only your module. Preserve working behavior and interfaces. Earlier source:\n"
            + part(role)
            + "\n\nReview findings:\n"
            + note
            + "\nReturn the entire corrected module only."
        )

        if patch:
            prompts[role] = (
                "You are the maintenance agent for the "
                + role
                + " module. Make a minimal patch to the original. "
                'Return ONLY a strict JSON array of objects like [{"before":"old substring","after":"new substring"}]. '
                "Each before must occur EXACTLY ONCE in the original. Use the shortest unique substrings. "
                "Do not overlap changes, return code fences, or write a full file.\n"
                + part(role)
                + "\nREVIEW FINDINGS\n"
                + note
            )

    def revise_one(req):
        role = req.meta["task_id"].split(":")[-1]
        out = path(role, version)
        if patch:
            reply = request(model, prompts[role], out.with_suffix(".edits.json"), 2400)
            source = apply_edits(part(role), reply)
            record = json.loads(out.with_suffix(".edits.json").read_text())
            with out.open("x", encoding="utf-8") as stream:
                json.dump(dict(record, text=source, edits=reply), stream, ensure_ascii=False)
            return source
        source = request(model, prompts[role], out, 6500)
        return fragment(source, role == "layout")

    def relink(req):
        parts = {r: part(r) for r in roles}
        for role in notes:
            (file,) = Path(req.workspace).glob(f"child-*__{role}-0.txt")
            parts[role] = file.read_text()
        return assemble(name, parts)

    with Client(folder / "state", max_workers=1, task_attempt_limit=1) as client:
        worker = client.scripted("revision", revise_one)
        owner = client.scripted("relink", relink)
        plan = dict(
            root=dict(
                id="page",
                goal="Reassemble with the revised modules",
                worker=owner,
                children=list(notes),
            ),
            tasks=[dict(id=r, goal=prompts[r], worker=worker) for r in notes],
        )
        run = client.submit_plan(
            "Review " + name, plan, max_calls=len(notes) + 1, deadline="45m"
        ).wait(only=True)
        if run.status != "completed":
            raise RuntimeError(run.snapshot()["run"]["error"])
        with (folder / f"{version}.html").open("xb") as file:
            file.write(run.artifacts()[0].read_bytes())
    origins.update(dict.fromkeys(notes, version))
    manifest = dict(
        parent=parent,
        sha256=hashlib.sha256(before.encode()).hexdigest(),
        notes=notes,
        origins=origins,
    )
    with (folder / f"{version}.manifest.json").open("x", encoding="utf-8") as stream:
        json.dump(manifest, stream, indent=2)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("name", choices=SPECS)
    p.add_argument("folder", type=Path)
    p.add_argument("notes", type=Path)
    p.add_argument("--model", required=True)
    p.add_argument("--parent", default="team")
    p.add_argument("--version", default="revision")
    p.add_argument("--patch", action="store_true")
    args = p.parse_args()
    if not local_chat_model(args.model):
        p.error("Choose a local LM Studio model")
    revise(
        args.name,
        args.folder,
        OpenAICompatWorker("local", model=args.model),
        json.loads(args.notes.read_text()),
        args.parent,
        args.version,
        args.patch,
    )
