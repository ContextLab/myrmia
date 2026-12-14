"""Follow the Tin Woodman's unfinished story through L. Frank Baum's Oz novels."""

import argparse
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from myrmia import LM_STUDIO, OLLAMA, Client, DocumentOptions, Job

CORPUS = Path(__file__).with_name("oz") / "oz.zip"
NO_CLUE = "No matching relationship clue."
OPTIONS = DocumentOptions(
    context=4096, section_bytes=2000, overlap_bytes=200, summary_bytes=400, fanout=2
)


def novels(full=False):
    """Load the chapter text of books 1 and 12, or all fourteen, in publication order."""
    with ZipFile(CORPUS) as archive:
        return {
            name: archive.read(name).decode()
            for name in archive.namelist()
            if full or name.startswith(("01 ", "12 "))
        }


def summarize(request):
    """Keep relationship clues, dropping names at collection scale."""
    source = request.prompt.split("<source>\n", 1)[1].rsplit("\n</source>", 1)[0]
    if "collection" in request.meta["document_scopes"]:
        # Keep the shared subject, leaving names and outcomes in the branches.
        return re.search(r"\b\w+ girl(?=: waiting)", source)[0]
    if "section" not in request.meta["document_scopes"]:
        notes = dict.fromkeys(line for line in source.splitlines() if line and line != NO_CLUE)
        return "\n".join(notes) or NO_CLUE

    notes = []
    for match in re.finditer(r"Munchkin girl named [A-Z]\w+ [A-Z]\w+", source):
        notes.append(match[0])
    if match := re.search(r"(Munchkin girl)[^.]{0,90}\. [^.]*?(waiting for me to come)", source):
        notes.append(f"{match[1]}: {match[2]}")
    # Keep the speaker, leaving the identity of her husband in the original.
    for match in re.finditer(r'interrupted ([A-Z]\w+ [A-Z]\w+),[^\n]+\s+"Your husband!"', source):
        notes.append(f"{match[1]} mentions her husband")
    return "\n".join(notes) or NO_CLUE


def girl_name(identity):
    return identity["text"].split(" named ")[1].splitlines()[0]


def evidence(lookup, subject):
    """Use each clue to select the next chapter or passage."""

    def chapter(phrase):
        return lookup(phrase, kind="summary", scope="chapter", limit=1)[0]

    first = chapter(subject + ": waiting")
    identity = chapter(subject + " named")
    name = girl_name(identity)
    scene = chapter(name + " mentions her husband")
    # "I married" occurs in more than one book. Check the speaker's chapter.
    passage = next(
        row
        for row in lookup("I married")
        if (row["file"], row["chapter"]) == (scene["file"], scene["chapter"])
        and re.search(r"I married [A-Z]", row["text"])
    )
    return first, identity, scene, passage


def investigate(request):
    if request.meta["section"]:
        return summarize(request)

    (digest,) = Path(request.workspace).glob("child-*.txt")
    subject = digest.read_text().strip()

    first, identity, _, passage = evidence(request.lookup, subject)
    name = girl_name(identity)
    spouse = re.search(r"I married ([A-Z]\w+)", passage["text"])[1]
    citations = [f"{row['file']} · {row['chapter']}" for row in (first, identity, passage)]
    report = "\n".join(citations + [f"The {subject} was {name}. She married {spouse}."])
    Path(request.workspace, "connection.txt").write_text(report)
    return report


def study(client, full=False):
    job = Job(
        "Who was the Munchkin girl the Tin Woodman thought was waiting for him? "
        "Whom did she marry? Cite the three chapters.",
        client.scripted("oz", investigate),
        title="The Tin Woodman’s unanswered question",
        files=novels(full),
        documents=OPTIONS,
        filename="connection.txt",
        check=(
            "01 The Wonderful Wizard of Oz.txt · Chapter 5\n"
            "12 The Tin Woodman of Oz.txt · Chapter 18\n"
            "12 The Tin Woodman of Oz.txt · Chapter 22\n"
            "The Munchkin girl was Nimmie Amee. She married Chopfyt."
        ),
        max_calls=6000,
        deadline="30m",
    )
    run = client.submit(job).wait(1800)
    if run.status != "completed":
        raise RuntimeError(run.snapshot()["run"]["error"])
    return run


def check_names(client, run, worker):
    """Give a local model only the three relevant excerpts and check its answer."""
    subject = run.lookup(kind="summary", scope="collection")[0]["text"].strip()
    first, identity, _, passage = evidence(run.lookup, subject)
    excerpts = [passage]
    for scene, phrase in [(first, "waiting for me to come"), (identity, subject + " named")]:
        row = next(
            r
            for r in run.lookup(phrase)
            if (r["file"], r["chapter"]) == (scene["file"], scene["chapter"])
        )
        excerpts.append(row)
    files = {f"{Path(r['file']).stem} {r['chapter']}.txt": r["text"] for r in excerpts}
    job = Job(
        f"Find the two missing names from these sources. Copy the name directly after the words "
        f"{subject} named, then copy the name directly after the words I married in {passage['chapter']}. "
        "Return only the two names in that order, separated by a comma and a space. No period.",
        worker,
        "Nimmie Amee, Chopfyt",
        filename="names.txt",
        files=files,
        documents=DocumentOptions(context=8192),
        max_calls=1,
    )
    result = client.submit(job).wait(180)
    if result.status != "completed":
        raise RuntimeError("The model's answer did not pass the name check.")
    return result.artifacts()[0].read_text().strip()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="read all fourteen Oz novels")
    local = parser.add_mutually_exclusive_group()
    local.add_argument("--lm-studio", metavar="MODEL")
    local.add_argument("--ollama", metavar="MODEL")
    args = parser.parse_args()
    with TemporaryDirectory() as folder, Client(folder, max_workers=8) as client:
        run = study(client, args.full)
        print(run.artifacts()[0].read_text())
        if args.lm_studio or args.ollama:
            endpoint = LM_STUDIO if args.lm_studio else OLLAMA
            worker = client.add_worker(args.lm_studio or args.ollama, endpoint=endpoint)
            print(check_names(client, run, worker))
