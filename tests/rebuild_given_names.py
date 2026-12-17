"""Derive spelling eligibility for unanchored roles in the direct English grammar.

Only use the first-name strings in the pinned aggregate Census 2020 workbook.
https://www2.census.gov/topics/genealogy/2020surnames/Names2020_FirstNames_Sex.xlsx
Run with the local workbook and a destination directory. No runtime download.
"""

import hashlib
from pathlib import Path
import sys
from xml.etree import ElementTree
from zipfile import ZipFile


def derive(path, output):
    with path.open("rb") as stream:
        if hashlib.sha256(stream.read()).hexdigest() != (
            "b763374b9b0ea4a9496f8563721312e8572e5a45136d34244db9ffba666c3326"
        ):
            raise ValueError("Expected pinned Census 2020 first name table")
        with ZipFile(stream) as workbook:
            strings = ElementTree.fromstring(workbook.read("xl/sharedStrings.xml"))
    # This version's shared strings contain the name column followed by
    # the aggregate row and headings. Do not read any numeric attributes.
    names = set()
    for entry in strings:
        value = entry[0].text
        if value == "ALL OTHER NAMES":
            break
        if not (value.isascii() and value.isalpha() and value.isupper()):
            raise ValueError("Unexpected first name table format")
        names.add(value.lower())
    if len(names) != 53615:
        raise ValueError("Incomplete spelling list")
    data = ("\n".join(sorted(names)) + "\n").encode("ascii")
    output.mkdir(exist_ok=True, parents=True)
    (output / "given-names.txt").write_bytes(data)
    print(len(names), hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    derive(Path(sys.argv[1]), Path(sys.argv[2]))
