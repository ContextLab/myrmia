"""Build a matched pair of offline applications with a supplied two-worker plan."""

import argparse
import json
from html.parser import HTMLParser
from pathlib import Path

from myrmia import Client, WorkerRequest, webplan
from myrmia.artifacts import html_document
from myrmia.workers.openai_compat import OpenAICompatWorker, local_chat_model

from .studio import fragment, request

BRIEFS = {
    "print": """Create a single offline HTML page called Afterimage, an exquisite interactive generative print studio. A museum-quality edition of kinetic op-art posters, not a basic spiral or random dots. The portrait 4:5 canvas shows an enormous rippling silk torus knot on near-black navy woven from hundreds of razor-fine luminous vermilion, apricot and pale yellow elliptical thread rings, overlapping in 3D. Frame it with fine registration marks and a tiny edition number. Warm bone paper background, Swiss editorial typography, oversized black wordmark, precise numbered controls and tactile color swatches. The artwork must dominate the screen, visible in full on both desktop and phone.
Use deterministic seeded geometry and real-time redraw. Three sliders with labels and readouts: Twist #twist from 1 to 9 default 3, Weave #weave from 50 to 400 default 240, Phase #phase from 0 to 360 default 0. Three palette buttons Ember, Glacier and Iris. Next seed changes the geometry. Undo restores the prior edition including its controls and seed. Reset restores the exact original pixels. Export PNG saves the current artwork as afterimage.png exactly 1600×2000 with identical framing. All assets inline, vanilla JS. No network. Return HTML only.""",
    "rail": """Build Meridian, a single offline HTML page for planning a journey during service disruptions on a fictional seaside metro. A professional transit control display with a beautiful huge schematic map on dark midnight blue, cobalt water cutting diagonally through town, a delicate street grid, luminous colored rails, white interchange rings, clear station labels and route highlighting. Accessible, tight typography. Fit on desktop and phone.
Lines list consecutive stations. Numbers are minutes on each edge, undirected. Amber: Port 4 Market 5 Garden 6 North. Coral: Port 3 Museum 4 Opera 3 East. Mint: Garden 3 Opera 4 Beach. Violet: North 5 Ridge 4 East 3 Beach. Blue: Market 4 Civic 5 Beach. Show all stations and a key. Find the fastest open route including a 3 minute penalty per line change. Display elapsed minutes alone in #minutes, the ordered stops and transfer instructions in #route. From #from and To #to are native selects default Port to Beach. Swap reverses endpoints. A checkbox per line labeled with its color closes that entire line when checked. Recompute and redraw immediately on every control change. Indicate a disconnected trip with 'No route' and clear stale details. Reset restores the initial state. Download the active itinerary as meridian.json with keys from,to,minutes,stops (ordered array of station names). Disable export when disconnected. All assets inline, vanilla JS, no network. Return HTML only.""",
}

CONTRACTS = {
    "print": (
        "function draw(canvas, state)",
        """Use canvas.width and canvas.height in a normalized 800×1000 drawing space. Set transform at start, fully overwrite the opaque artwork. state is {twist,weave,phase,seed,palette}, all numbers except palette string 'Ember', 'Glacier' or 'Iris'. seed starts at 1. All helpers nested. Draw STATIC artwork only. Use an oblique 3D torus knot with a tubular surface made of many ellipses along the path, dramatic glowing edges, smooth gradients, subtle depth attenuation and real negative space. Vary the path by seed. Frame the full object to fill about 85 percent of width. Use the same transform for every render. No DOM.""",
        """Provide one canvas with intrinsic width 1600 height 2000. Use CSS to fit the full print to the available width AND height. Call draw(canvas,state) directly each time, including initial load. The function takes {twist,weave,phase,seed,palette}; all numeric except palette string 'Ember', 'Glacier' or 'Iris'. seed starts at 1. Export that same canvas. Use a striking editorial two-column composition. No filler panels. All controls clearly grouped on the paper next to the framed print with a single broad black export button. Stack on mobile. Keep undo snapshots across all operations.""",
    ),
    "rail": (
        "function fastest(from, to, closed)",
        """Arguments are station name strings and a Set of title-cased line names. Return null when disconnected, otherwise {minutes:number, stops:string[], lines:string[]} where lines[i] connects stops[i] to stops[i+1]. Use Dijkstra over station AND incoming line with transfer costs and no initial penalty. Same station means 0 min, one stop, lines empty. No DOM or globals. Include edge data locally inside this function.""",
        """The provided function fastest(from,to,closed) takes station name strings and a Set of title-cased line names. Returns null if unreachable, otherwise {minutes:number, stops:string[], lines:string[]} where lines[i] connects stops[i] to stops[i+1]. Use it directly. Draw your own detailed SVG network using these suggested coordinates in a 620×550 viewBox: Port(70,320), Market(170,220), Garden(305,155), North(395,65), Museum(165,415), Opera(310,330), East(475,330), Beach(520,455), Civic(370,235), Ridge(510,150). Draw labels carefully separated from lines. The route glows, other lines remain visible, closed lines dim. Provide explicit text labels and checkbox ids Amber, Coral, Mint, Violet, Blue. Use a clean dark instrument panel with a left-hand trip planner, giant yellow minutes, bold narrow sans title and fine monospaced information. Fit SVG to width with no clipping. Wrap labels on mobile.""",
    ),
}


def assignments(key):
    """Only the interface owns page output. The engine sees the relevant context."""
    goal = BRIEFS[key]
    signature, algorithm, interface = CONTRACTS[key]
    if key == "print":
        context = goal[goal.index("The portrait") : goal.index("Warm bone")]
        controls = (
            "Put the three native range inputs directly in the HTML with exact lowercase IDs "
            "twist, weave and phase. Undo restores state before a slider interaction, palette "
            "change or seed change. Give the three swatch buttons accessible names Ember, "
            "Glacier and Iris. Use exact button labels."
        )
    else:
        context = goal[goal.index("Lines list") : goal.index("Display elapsed")]
        controls = (
            "In the HTML include native selects #from and #to, the #minutes and #route "
            "elements, and checkboxes with exact IDs Amber, Coral, Mint, Violet, Blue. "
            "Give the map special attention."
        )
    return {
        "engine": (
            f"Only JavaScript. Start with {signature} {{ and end with }}. No page, HTML, "
            f"explanation or code fences. {algorithm}\nContext for the algorithm only:\n"
            f"{context}\nReturn only the standalone {signature} with nested helpers."
        ),
        "interface": (
            f"{interface}\n\nOriginal brief:\n{goal}\n\nInterface contract:\n{interface}\n"
            f"{controls}\n{signature} is already supplied before your code. Call it directly. "
            "Do not define it. Return only the complete interface HTML ending with </html>. "
            "No network fonts or other external dependencies."
        ),
    }


class _Controls(HTMLParser):
    def __init__(self, page):
        super().__init__()
        self.ids = {}
        self.canvases = []
        self.feed(page)
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "canvas":
            self.canvases.append((attrs.get("width"), attrs.get("height")))
        if name := attrs.get("id"):
            kind = f"input:{(attrs.get('type') or '').lower()}" if tag == "input" else tag
            self.ids.setdefault(name, []).append(kind)


def validate(key, role, raw):
    signature = CONTRACTS[key][0].removeprefix("function ")
    if role == "engine":
        return webplan.function_source(fragment(raw, False), signature)
    page = html_document(raw)
    if not page.strip().lower().endswith("</html>"):
        raise ValueError("Return one complete HTML page ending with </html>.")
    if role == "solo":
        return page
    controls = _Controls(page)
    errors = webplan.integration_errors(page, {"functions": [{"signature": signature}]})
    if key == "print":
        required = dict.fromkeys(("twist", "weave", "phase"), "input:range")
        if controls.canvases != [("1600", "2000")]:
            errors.append("Provide one canvas with width=1600 height=2000 in the HTML.")
    else:
        required = dict.fromkeys(("Amber", "Coral", "Mint", "Violet", "Blue"), "input:checkbox")
        required.update({"from": "select", "to": "select", "minutes": "", "route": ""})
    for name, kind in required.items():
        matches = controls.ids.get(name, [])
        if len(matches) != 1 or (kind and matches[0] != kind):
            errors.append(f"Expected one {kind or 'element'} with id={name}.")
    if errors:
        raise ValueError(" ".join(errors))
    return page


def generate(key, folder, worker, role, prompt):
    """Keep every attempt. Reuse a validated handoff or retry with its concrete error."""
    attempt = 1
    feedback = ""
    path = folder / f"{role}.json"
    while path.exists():
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            # An interruption during receipt writing must not destroy the earlier attempt.
            record = {}
        if not isinstance(record, dict):
            record = {}
        if record.get("model", worker.model) != worker.model:
            raise ValueError(f"Model mismatch in {path.name}")
        try:
            if record.get("error") or not isinstance(record.get("text"), str):
                raise ValueError("The previous model call failed.")
            return validate(key, role, record["text"])
        except ValueError as exc:
            feedback = str(exc)
        attempt += 1
        path = folder / f"{role}{attempt}.json"
    if feedback and role != "solo":
        prompt += "\nPrevious attempt rejected. " + feedback
    limit = {"engine": 4800, "interface": 6000, "solo": 9000}[role]
    return validate(key, role, request(worker, prompt, path, limit))


def team(key, folder, worker):
    prompts = assignments(key)
    goal = BRIEFS[key]

    def implement(req):
        name = req.meta["task_id"].split(":")[-1]
        return generate(key, folder, worker, name, prompts[name])

    def join(req):
        def part(name):
            (path,) = Path(req.workspace).glob(f"child-*__{name}-0.txt")
            return path.read_text()

        return webplan.link(part("interface"), [part("engine")])

    # One extra attempt per failed handoff. Keep retries visible in the task history.
    with Client(folder / "state", max_workers=1, task_attempt_limit=2) as client:
        agent = client.scripted("builder", implement)
        linker = client.scripted("assembler", join)
        plan = dict(
            root=dict(id="app", goal=goal, worker=linker, children=list(prompts)),
            tasks=[dict(id=k, goal=v, worker=agent) for k, v in prompts.items()],
        )
        run = client.submit_plan(goal, plan, max_calls=5, deadline="45m").wait(only=True)
        if run.status != "completed":
            raise RuntimeError(run.snapshot()["run"]["error"] or run.status)
        return run.artifacts()[0].read_bytes()


def build(key, folder, model, resume=False):
    goal = BRIEFS[key]
    proposal = folder / "proposal.json"
    if resume:
        previous = json.loads(proposal.read_text())
        if previous["prompt"] != goal or previous["model"] != model:
            raise ValueError("Resume requires the same brief and model.")
    else:
        folder.mkdir(parents=True, exist_ok=False)
    worker = OpenAICompatWorker("local", model=model)
    if not resume:
        # Record the ordinary planner separately from the supplied plan.
        answer = worker.run(
            WorkerRequest(
                system=webplan.SYSTEM,
                prompt=goal,
                temperature=0,
                max_output_tokens=2200,
                timeout_s=650,
            )
        )
        with proposal.open("x") as output:
            json.dump(
                dict(
                    text=answer.content,
                    usage=answer.usage,
                    error=answer.error,
                    model=model,
                    prompt=goal,
                ),
                output,
            )
        if not answer.ok:
            print("Planner proposal unavailable:", answer.error, flush=True)
    errors = []
    for branch in ("team", "solo"):
        output = folder / f"{branch}.html"
        if output.exists():
            continue
        try:
            if branch == "team":
                content = team(key, folder, worker)
            else:
                content = generate(key, folder, worker, "solo", goal).encode()
            with output.open("xb") as stream:
                stream.write(content)
        except (RuntimeError, ValueError, OSError) as exc:
            errors.append(f"{branch} failed: {exc}")
    if errors:
        raise RuntimeError("; ".join(errors) + ". Use --resume to retry missing outputs.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=BRIEFS)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--model", required=True)
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Recover missing outputs and reuse valid modules from a matching run",
    )
    args = parser.parse_args()
    if not local_chat_model(args.model):
        parser.error("Choose a local LM Studio model")
    build(args.name, args.folder, args.model, args.resume)
