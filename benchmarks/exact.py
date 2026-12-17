"""Exercise complete retrieval on Oz and out-of-context synthetic key/value pairs."""

from benchmarks import study_gate
import argparse
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from examples.books import novels
from myrmia import find_exact, extract_value
from myrmia.exact import BLOCK
from .needles import CASES


def main():
    study_gate.legacy_entry("exact.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mib", type=int, default=64)
    args = parser.parse_args()
    if args.mib < 1:
        parser.error("--mib must be positive")
    with TemporaryDirectory() as folder:
        paths = []
        for name, text in novels(full=True).items():
            path = Path(folder, name)
            path.write_bytes(text.encode())
            paths.append(path)
        anchors = 0
        for case in CASES:
            terms = re.findall('"([^"]+)"', case.question)
            if len(terms) != len(case.citations):
                raise ValueError(case.question)
            for term, citation in zip(terms, case.citations, strict=True):
                (hit,) = find_exact(paths, term, ignore_ascii_case=True)
                path = Path(hit["file"])
                raw = path.read_bytes()
                # Check coordinates independently against the original full book.
                if raw.lower().index(term.encode().lower()) != hit["start"]:
                    raise ValueError(term)
                chapter = len(re.findall(rb"(?im)^chapter [0-9]+\b", raw[: hit["start"]]))
                if f"{int(path.name[:2])}.{chapter}" != citation:
                    raise ValueError((term, chapter, citation))
                anchors += 1
        print(
            f"Oz · {anchors} quoted anchors in {len(CASES)} questions, all in the expected chapters"
        )
        size = args.mib * 1024**2
        data = Path(folder, "haystack.txt")
        with data.open("wb") as out:
            for _ in range(size // BLOCK):
                out.write(b"x" * BLOCK)
        positions = [0, BLOCK - 3, size // 2 - 1, size - 64]
        for i, pos in enumerate(positions):
            key = f"Record {i} = "
            value = f"🍎-{i * 2017 + 57}"
            with data.open("r+b") as out:
                out.seek(pos)
                out.write((key + value + "\n").encode())
            if extract_value(data, key) != value:
                raise ValueError(pos)
        if list(find_exact(data, "absent")):
            raise ValueError("Spurious match")
        print(
            f"{args.mib} MiB · {len(positions)} exact values, one confirmed absence, zero model calls"
        )


if __name__ == "__main__":
    main()
