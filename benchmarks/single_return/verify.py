"""Compare captures without changing records or invoking Myrmia."""

from pathlib import Path
import json

out = Path("captures")


def read(p):
    return json.loads(p.read_text())


first = out / "first"
trace = read(first / "trace.json")
pub = trace["result_manifest"]["publication"]
items = pub["files"] if pub and pub["current"] else []
assert read(out / "other.stdout") == trace
assert read(out / "listing.stdout") == {
    k: v for k, v in trace["result_manifest"].items() if k != "candidates"
}
for source in Path("inputs").glob("*"):
    if source.name in read(first / "absent.json"):
        continue
    assert (first / source.name).read_bytes() == source.read_bytes()
for w in ("1280", "390"):
    after = out / ("after" + w)
    assert read(after / "trace.json") == trace
    for source in Path("inputs").glob("*"):
        if source.name in read(first / "absent.json"):
            continue
        assert (after / source.name).read_bytes() == source.read_bytes()
    board = out / w
    downloads = read(board / "index.json")

    assert len(downloads) == len(items) + 3 and len(set(d["folder"] for d in downloads)) == len(
        downloads
    )

    def downloaded(d):
        return (board / d["folder"] / d["filename"]).read_bytes()

    assert json.loads(downloaded(downloads[0])) == trace
    assert json.loads(downloaded(downloads.pop())) == trace
    assert json.loads(downloaded(downloads.pop())) == trace
    assert sorted(d["label"] for d in downloads[1:]) == sorted(items)
    for i, name in enumerate(items):
        [entry] = [x for x in downloads[1:] if x["label"] == name]
        assert entry["filename"] == Path(name).name
        assert (
            downloaded(entry)
            == (first / f"file{i}").read_bytes()
            == (after / f"file{i}").read_bytes()
        )
print("Both restart and download comparisons passed", trace["id"], items)
