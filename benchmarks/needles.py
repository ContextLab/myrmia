"""One-pass, locally scored retrieval benchmark over Baum's fourteen Oz novels."""

from benchmarks import study_gate
import argparse
import json
import re
import time
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from examples.books import OPTIONS, novels
from myrmia import LM_STUDIO, OLLAMA, Client, Job, WorkerRequest
from myrmia.workers import OpenAICompatWorker


# Quoted anchors are in the questions. Answers and coordinates go only to the scorer.
@dataclass(frozen=True)
class Case:
    question: str
    answers: tuple[str, ...]
    citations: tuple[str, ...]


CASES = [
    Case('Who is the "rich Munchkin himself" who serves Dorothy supper?', ("Boq",), ("1.3",)),
    Case(
        'When Mombi talks about Tip, what does she say his "whole name was"?',
        ("Tippetarius",),
        ("2.1",),
    ),
    Case(
        'What did the farm boy call the "only yellow chicken" before she grew up?',
        ("Bill",),
        ("3.2",),
    ),
    Case(
        'What full first name does the speaker give before saying "folks just call me" Zeb?',
        ("Zebediah",),
        ("4.1",),
    ),
    Case(
        'What is the "lucky number for little girls" named Dorothy? Spell it out.',
        ("Seven",),
        ("5.1",),
    ),
    Case(
        'In which city could they "sell them in" order to pay off Uncle Henry’s mortgage?',
        ("Topeka",),
        ("6.26",),
    ),
    Case(
        'Who identifies herself just after saying "some a patchwork quilt"?', ("Scraps",), ("7.16",)
    ),
    Case(
        'What is the name of the "table d\'hote fruit" borne by Hotel Trees?',
        ("Three-Course Nuts",),
        ("8.22",),
    ),
    Case(
        'What name does the man give before saying he is "called the Observer"?',
        ("Pessim",),
        ("9.5",),
    ),
    Case(
        'When Kaliko blew a note that "echoed through every part" of the cave, what metal was his whistle?',
        ("gold",),
        ("10.18",),
    ),
    Case(
        'What three-word object comes after a "small rubber ball" in the pocket inventory? Omit the article.',
        ("golden peach pit",),
        ("11.24",),
    ),
    Case(
        'On which finger did the Tin Woodman recognize "two warts"? Give its two-word name.',
        ("little finger",),
        ("12.22",),
    ),
    Case(
        'Who is famous for making "fine huckleberry pies"? Give her full name.',
        ("Mopsi Aru",),
        ("13.1",),
    ),
    Case(
        'Who used the "syllables of her name" for the magic words? Keep the hyphens.',
        ("Coo-ee-oh",),
        ("14.23",),
    ),
    Case(
        'Compare the "lucky number for hens" and the "lucky number for little girls" named Dorothy. Spell out both in order.',
        ("thirteen", "seven"),
        ("3.2", "5.1"),
    ),
    Case(
        'Which metals are the whistles made of, first when the "Tin Woodman blew a shrill note" and then when Kaliko’s note "echoed through every part"?',
        ("silver", "gold"),
        ("2.14", "10.18"),
    ),
]
MODES = ("digest", "agent", "guided", "attached")


def summarize(request):
    """Build a query-independent extractive digest without using the test questions."""
    study_gate.legacy_entry("needles.summarize")
    if not request.meta["section"]:
        Path(request.workspace, "index.txt").write_text("Index ready")
        return "Index ready"
    text = request.prompt.split("<source>\n", 1)[1].rsplit("\n</source>", 1)[0]
    # Preserve the beginning and end of each subtree, leaving room for a separator.
    text = " ".join(text.split())
    raw = text.encode()
    if len(raw) <= OPTIONS.summary_bytes:
        return text
    return raw[:195].decode(errors="ignore") + " … " + raw[-195:].decode(errors="ignore")


def index(client, files):
    study_gate.legacy_entry("needles.index")
    job = Job(
        "Preserve the beginning and end of each passage.",
        client.scripted("index", summarize),
        "Index ready",
        filename="index.txt",
        files=files,
        documents=OPTIONS,
        max_calls=5000,
        deadline="30m",
    )
    run = client.submit(job).wait(1800)
    if run.status != "completed":
        raise RuntimeError(run.snapshot()["run"]["error"])
    return run


def normalize(text):
    return " ".join(text.lower().strip(" .!?\n").split())


def location(row):
    return f"{int(row['file'][:2])}.{row['chapter'].split()[1]}"


def positions(files, case):
    """Locate each unique anchor in the concatenated, normalized UTF-8 books."""
    corpus = "".join(files.values()).encode().lower()
    result = []
    for term in re.findall('"([^"]+)"', case.question):
        needle = term.encode().lower()
        if corpus.count(needle) != 1:
            raise ValueError(f"Expected one occurrence of {term}")
        result.append(round(100 * corpus.index(needle) / len(corpus), 2))
    return result


def score(case, response, passages):
    answer, _, refs = response.partition("|")
    correct = [normalize(x) for x in answer.split(",")] == [normalize(x) for x in case.answers]
    cited = [x.strip() for x in refs.split(",")] == list(case.citations)
    found = all(
        any(
            location(r) == ref
            and re.search(r"\b" + re.escape(normalize(ans)) + r"\b", normalize(r["text"]))
            for r in passages
        )
        for ans, ref in zip(case.answers, case.citations)
    )
    # A diagnostic for verbose or malformed answers. This is not a correctness score.
    mentioned = all(
        re.search(r"\b" + re.escape(normalize(ans)) + r"\b", normalize(answer))
        for ans in case.answers
    )
    return dict(
        answer=correct,
        citation=cited,
        retrieved=found,
        grounded=correct and cited and found,
        mentioned=mentioned,
    )


def trial(worker, run, digest, question, mode):
    """Keep the model blind to the scoring key. Record the text actually provided."""
    study_gate.legacy_entry("needles.trial")
    passages = []
    searches = []

    def lookup(query="", **kwargs):
        searches.append(query)
        # The benchmark compares access to the original passages only.
        if kwargs.get("kind", "source") != "source":
            return []
        found = run.lookup(query, **kwargs)
        passages.extend(found)
        return found

    start = time.monotonic()
    terms = re.findall('"([^"]+)"', question)
    count = len(terms)
    prompt = (
        "Answer a question about the Oz books. Reply on ONE line. "
        "Give the answer, then |, then book.chapter using numbers without leading zeros. "
        "For two answers, use commas on both sides in question order. "
        "Format examples: Paris | 2.6 or Paris, London | 2.6, 4.3. "
        "If unsure, make your best guess. Do not explain.\n"
        f"Collection digest: {digest}\nQuestion: {question}\n"
    )
    if mode == "agent":
        prompt += "Search the source for each quoted phrase separately using LOOKUP before answering. Do not search again if you have the passages.\n"
    elif mode in ("guided", "attached"):
        if mode == "attached":
            prompt = f"Collection digest: {digest}\n"
        sources = []
        for term in terms:
            rows = lookup(term, limit=2, size=864)
            chapters = {location(r) for r in rows}
            sources.append(next(iter(chapters)) if len(chapters) == 1 else "?")
            for hit in rows:
                prompt += f"\n{hit['source']}\n{hit['text']}\n"
        if mode == "attached":
            instruction = (
                "Give ONE answer only, copied exactly from the text. No commas."
                if count == 1
                else "Give exactly two answers in order, separated by a comma."
            )
            prompt += (
                f"Question: {question}\n{instruction} "
                "Output just the answer on one line. No explanation, labels or citations."
            )
    request = WorkerRequest(
        prompt=prompt,
        temperature=0,
        max_output_tokens=120,
        lookup=lookup if mode == "agent" else None,
        meta={"document_window": 8192, "lookups": count, "max_tool_rounds": count + 1},
    )
    calls = 1

    def next_round():
        nonlocal calls
        calls += 1
        return True

    request.meta["next_round"] = next_round
    result = worker.run(request)
    response = result.content
    if mode == "attached" and result.ok:
        response += " | " + ", ".join(sources)
    return (
        dict(
            response=response,
            raw=result.content,
            error=result.error,
            queries=searches,
            rounds=calls,
            seconds=round(time.monotonic() - start, 2),
            passages=[(location(r), r["bytes"]) for r in passages],
        ),
        passages,
    )


def main():
    study_gate.legacy_entry("needles.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lm-studio", metavar="MODEL")
    parser.add_argument("--ollama", metavar="MODEL")
    parser.add_argument("--output", type=Path, default=Path(".benchmarks/oz.jsonl"))
    parser.add_argument("--modes", nargs="+", choices=MODES, default=MODES)
    args = parser.parse_args()
    models = [
        (model, endpoint)
        for model, endpoint in [(args.ollama, OLLAMA), (args.lm_studio, LM_STUDIO)]
        if model
    ]
    if not models:
        parser.error("Choose a locally served --ollama or --lm-studio model.")
    args.output.parent.mkdir(exist_ok=True, parents=True)
    files = novels(True)
    with (
        args.output.open("x") as out,
        TemporaryDirectory() as folder,
        Client(folder, max_workers=8) as client,
    ):
        run = index(client, files)
        digest = run.lookup(kind="summary", scope="collection")[0]["text"]
        print("Digest:", digest, flush=True)
        for model, endpoint in models:
            worker = OpenAICompatWorker("local", model=model, endpoint=endpoint)
            for mode in args.modes:
                summary = []
                for i, case in enumerate(CASES, 1):
                    row, hits = trial(worker, run, digest, case.question, mode)
                    grades = score(case, row["response"], hits)
                    record = dict(
                        model=model,
                        endpoint=endpoint,
                        mode=mode,
                        case=i,
                        question=case.question,
                        depth_pct=positions(files, case),
                        **row,
                        **grades,
                    )
                    print(json.dumps(record, ensure_ascii=False), file=out, flush=True)
                    summary.append(grades)
                    print(model, mode, i, row["response"][:72], row["error"], flush=True)
                print(
                    "SCORES",
                    model,
                    mode,
                    {k: sum(g[k] for g in summary) for k in summary[0]},
                    flush=True,
                )


if __name__ == "__main__":
    study_gate.legacy_entry("needles.main")
    main()
