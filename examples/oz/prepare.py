"""Rebuild the offline corpus from local UTF-8 editions listed in README.md."""

import re
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

EDITIONS = [
    # Source ID, number of chapters in reading order
    (55, 24),
    (54, 24),
    (486, 21),
    (420, 20),
    (485, 24),
    (517, 30),
    (955, 28),
    (956, 25),
    (957, 24),
    (958, 24),
    (959, 26),
    (960, 24),
    (419, 23),
    (961, 24),
]


def chapters(text, edition, count):
    text = text.split("*** END OF")[0]
    text = re.split(r"\n(?:The Wonderful Oz Books|THE FAMOUS OZ BOOKS)", text)[0]
    text = re.sub(r"(?m)^\[Illustration: image\d+\]$", "", text)
    if edition == 54:
        titles = text.split("LIST OF CHAPTERS")[1].strip().split("\n\n")[0].splitlines()
        titles[0] = "Tip Manufactures a Pumpkinhead"
        pattern = "(?m)^(" + "|".join(re.escape(t.strip()) for t in titles) + ")$"
    elif edition in (486, 420, 485, 517, 419):
        pattern = r"(?m)^\d+\. +(.+)$"
    else:
        pattern = r"(?m)^(?:Chapter|CHAPTER) .+\n\n?(.+)$"
    headings = list(re.finditer(pattern, text))
    if len(headings) != count:
        raise ValueError(f"Unexpected chapter count for edition {edition}: {len(headings)}")
    for i, match in enumerate(headings, 1):
        end = headings[i].start() if i < count else len(text)
        body = text[match.end() : end].strip()
        if len(body) < 100 or "Gutenberg" in body:
            raise ValueError(f"Check edition {edition}, chapter {i}")
        # Join hard-wrapped lines while retaining paragraph boundaries.
        body = "\n\n".join(" ".join(p.split()) for p in re.split(r"\n\s*\n", body))
        yield f"Chapter {i}\n{match[1]}\n\n{body}\n"


def build(folder):
    entries = {}
    for number, (edition, count) in enumerate(EDITIONS, 1):
        text = (folder / f"pg{edition}.txt").read_text(encoding="utf-8-sig")
        title = re.search(r"(?m)^Title: (.+)$", text)[1].strip()
        name = f"{number:02} {title}.txt"
        entries[name] = "\n".join(chapters(text, edition, count)).encode()
    with ZipFile(Path(__file__).with_name("oz.zip"), "w") as archive:
        for name, contents in entries.items():
            archive.writestr(ZipInfo(name), contents, compress_type=ZIP_DEFLATED, compresslevel=9)


if __name__ == "__main__":
    build(Path(sys.argv[1]))
