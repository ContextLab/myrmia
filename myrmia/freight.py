"""Offline reading example. Only the eight supplied clauses have defined semantics."""

import re
import time

from .documents import DocumentOptions
from .workers import register_scripted_responder

WORKER = "freight-reader"


def freight(category="B"):
    clauses = [
        "East ships chilled food. Approve East only if all of Parts 3, 4 and 5 pass and Part 6 allows the load.",
        "West ships chilled food. Approve West only if all of Parts 3, 4 and 5 pass and Part 7 allows the load.",
        "The inspection passed at both depots.",
        "Temperature checks passed at both depots.",
        "Permits are valid. Both depots pass the permit check.",
        "East accepts class A only. See the glossary in Part 8.",
        "West accepts class B only. See the glossary in Part 8.",
        f"Glossary. Chilled food is class {category}. Use this classification at both depots.",
    ]
    return {
        f"part-{i}.txt": f"Part {i}. {clause}\n"
        + "\n".join(
            f"Log {i}.{j}. The archive copy is filed in cabinet {i}. This filing note has no effect on approval."
            for j in range(5)
        )
        for i, clause in enumerate(clauses, 1)
    }


def decide(depot, category):
    return (
        f"{depot} can ship chilled food. Both depots passed inspection, temperature and permit checks "
        f"(parts 3–5). Part 8 puts the load in class {category}. Only {depot} accepts that class (parts 6–7)."
    )


def read(req):
    """Extract only rules in evidence. Missing or inconsistent premises block approval."""
    text = req.prompt.partition("<source>\n")[2].partition("\n</source>")[0]
    facts = []
    for clause, fact in (
        (
            "Approve East only if all of Parts 3, 4 and 5 pass and Part 6 allows the load.",
            "East needs parts 3–6.",
        ),
        (
            "Approve West only if all of Parts 3, 4 and 5 pass and Part 7 allows the load.",
            "West needs parts 3–5 and 7.",
        ),
        ("The inspection passed at both depots.", "Both passed inspection."),
        ("Temperature checks passed at both depots.", "Both passed temperature checks."),
        ("Permits are valid. Both depots pass the permit check.", "Both have valid permits."),
    ):
        if clause in text or fact in text:
            facts.append(fact)
    accepts = set(re.findall(r"(East|West) accepts class ([AB]) only\.", text))
    classes = set(re.findall(r"Chilled food is class ([AB])\.", text))
    if req.meta["section"]:
        if "Reread the original" in req.prompt and not classes:
            for row in req.scan("Chilled food is class")["rows"]:
                classes.update(re.findall(r"Chilled food is class ([AB])\.", row["text"]))
        facts.extend(f"{name} accepts class {category} only." for name, category in sorted(accepts))
        facts.extend(f"Chilled food is class {category}." for category in sorted(classes))
        if not classes:
            facts.append("\nOpen question: Which class does part 8 specify?")
        return " ".join(facts)
    allowed = [name for name, category in accepts if category in classes]
    if (
        len(facts) != 5
        or len(classes) != 1
        or len(allowed) != 1
        or {n for n, c in accepts} != {"East", "West"}
    ):
        return "Unresolved. Check the missing or conflicting shipment rules."
    return decide(allowed[0], next(iter(classes)))


def paced_read(req):
    time.sleep(0.75)
    return read(req)


register_scripted_responder(WORKER, paced_read)


def submit(controller, category):
    from .board import submit as submit_job

    if category not in ("A", "B"):
        raise ValueError("Choose a classification of A or B")
    store = controller.store
    with store.atomic():
        prior = store.get_worker(WORKER)
        if prior and (prior["kind"], prior["model"]) != ("scripted", WORKER):
            raise ValueError("Freight demo worker ID is in use")
        store.upsert_worker(
            WORKER, "scripted", "Freight rules · Python", model=WORKER, est_cost_per_call=0
        )
        return submit_job(
            controller,
            dict(
                worker=WORKER,
                title=f"Shipping chilled food · class {category}",
                goal="Which depot can ship chilled food? Check the eight rules and explain the decision.",
                files=[dict(name=name, content=text) for name, text in freight(category).items()],
                check=decide({"A": "East", "B": "West"}[category], category),
                mode="exact",
                filename="decision.txt",
                max_calls=32,
            ),
            scripted=True,
            options=DocumentOptions(context=4096, evidence_fraction=0.6, summary_bytes=400),
        )
