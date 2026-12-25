"""Small, domain-independent calls. Only the input requests change between examples."""

from pathlib import Path
import argparse

from examples.content.record import MODEL, Recorder, add
from myrmia import ContentReader, ContentTree, LocalChat
from myrmia.content_work import ContentWorker

CASES = {
    "work-code": (
        [],
        [
            "Write a Python function elapsed(start, end) for clock times in HH:MM format. "
            "Return elapsed minutes, allowing midnight to pass. Equal times mean zero. "
            "Return only the function, with no Markdown.",
            "Change just one convention. Equal times should now mean a full day. "
            "Keep the same function and output format.",
        ],
    ),
    "work-math": (
        [],
        [
            "My lab has a 50-minute session. Setup takes 8 minutes. Each trial lasts 25 seconds. "
            "We pause for two minutes after every 20 trials unless the session is over. "
            "What is the largest number we can finish? Show why one more would not fit.",
        ],
    ),
    "work-teaching": (
        [],
        [
            "Design one question to find out whether a new student thinks a larger denominator "
            "means a larger fraction. Give the correct answer and one different teaching move "
            "for each of two plausible wrong answers. Use at most 100 words.",
        ],
    ),
    "work-writing": (
        [("file", "Room booking", "Room 402 is booked for Tuesday's faculty meeting.")],
        [
            "Draft a warm invitation to a neighborhood seed swap on Sunday at noon in Pine Park. "
            "Make it clear that beginners can come without seeds. Use two sentences. Return just the invitation.",
        ],
    ),
    "work-data": (
        [("tool", "Pilot log", "Control: 12 completions in 20 attempts. Revised: 21 in 30.")],
        [
            "Report the change in completion rate in percentage points. Explain in one sentence "
            "why this pilot alone cannot establish that the revision caused the change.",
        ],
    ),
}


def record(folder, model):
    folder.mkdir(parents=True, exist_ok=True)
    for name, (sources, requests) in CASES.items():
        db = folder / (name + ".db")
        if db.exists() or db.with_suffix(".jsonl").exists():
            raise ValueError("Choose a fresh folder for these recordings.")
        rec = Recorder(folder, name)
        with ContentTree(db) as tree:
            for kind, label, value in sources:
                add(tree, rec, kind, label, value)
            worker = ContentWorker(
                ContentReader(tree, LocalChat(model), profile=model, window=16384, record=rec)
            )
            for request in requests:
                worker.turn(request)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--model", default=MODEL)
    args = parser.parse_args()
    record(args.folder, args.model)
