"""Reproduce the packaged lexical veto from the NLTK WordNet 3.0 archive.

Run with the path to an existing wordnet.zip and an output directory.
The archive is only a build input. This command never downloads a corpus.
"""

import hashlib
from pathlib import Path
import sys
from zipfile import ZipFile


ARCHIVE_SHA256 = "cbda5ea6eef7f36a97a43d4a75f85e07fccbb4f23657d27b4ccbc93e2646ab59"


def derive(path, output):
    with path.open("rb") as stream:
        if hashlib.sha256(stream.read()).hexdigest() != ARCHIVE_SHA256:
            raise ValueError("Expected the pinned WordNet 3.0 archive")
        with ZipFile(stream) as corpus:
            words = {
                line.split()[0]
                for pos in ("adj", "adv")
                for line in corpus.read(f"wordnet/index.{pos}").splitlines()
                if line and line[:1].isalpha() and line.split()[0].isalpha()
            }
            license_text = corpus.read("wordnet/LICENSE").decode()
    output.mkdir(exist_ok=True, parents=True)
    (output / "WORDNET-LICENSE.txt").write_bytes(
        ("\n".join(line.rstrip() for line in license_text.splitlines()).strip() + "\n").encode()
    )
    data = b"\n".join(sorted(words)) + b"\n"
    (output / "wordnet-modifiers.txt").write_bytes(data)
    print(len(words), hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    derive(Path(sys.argv[1]), Path(sys.argv[2]))
