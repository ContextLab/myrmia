"""Full-size invented passages for the layout, dispatch and review controls."""

import sys
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile, ZIP_DEFLATED


def install(test, oz, folder):
    from examples import books

    archive = folder / "library.zip"
    size = 3404273
    specs = []
    with ZipFile(archive, "w", ZIP_DEFLATED) as out:
        for i, count in enumerate(oz.CHAPTERS, 1):
            text = ""
            for j in range(1, count + 1):
                text += (
                    f"Chapter {j}\n\nA lane in village {i} flooded. Kari called a friend. "
                    "They built a bridge across the water. The new bridge opened in May.\n\n"
                    + "The path led to a little hill above the lake. " * 200
                    + "\n\n"
                )
            size -= len(text)
            if i == 14:
                assert size > 0
                text += " " * size
            out.writestr(f"{i:02} Village {i}.txt", text)
            specs.append(
                (
                    (1, 1, 1, f"Lane {i} flooded", f"Flood in village {i}"),
                    (count, 1, 1, f"Bridge {i} opened", f"Crossing in village {i}"),
                )
            )

    def use(mock):
        mock.start()
        test.addCleanup(mock.stop)

    use(patch.object(books, "CORPUS", archive))
    use(patch.multiple(oz, CORPUS=archive, ARCHIVE=oz.checksum(archive)))
    use(patch.dict(sys.modules, {"benchmarks.oz_events": SimpleNamespace(EVENTS=specs)}))
    # Exercise the actual source manifest against a temporary source tree,
    # including a forbidden key file which must never enter the manifest.
    for path in (
        "benchmarks/oz_evidence.py",
        "benchmarks/hotpot_v2_backend.py",
        "benchmarks/oz_events.py",
        "examples/books.py",
        "myrmia/example.py",
    ):
        file = folder / path
        file.parent.mkdir(exist_ok=True)
        file.write_text("# synthetic")
    use(patch.multiple(oz, ROOT=folder, __file__=str(folder / "benchmarks/oz_evidence.py")))
    books, files = oz.inventory()
    events = oz.anchors(books, files)
    use(patch.object(oz, "KEY", oz.digest(oz.canonical(events))))
    return books, files, events
