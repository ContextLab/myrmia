"""The historical program and the current checkout can legitimately differ."""

from hashlib import sha256
from io import BytesIO
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
from unittest import TestCase, main

from writing import verify_protocol


class Protocol(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.checkout = Path(tmp.name)
        self.folder = self.checkout / ".benchmarks" / "prior"
        self.folder.mkdir(parents=True)
        self.archive = self.folder / "protocol.tgz"
        self.data = self.folder / "input"
        self.data.write_bytes(b"original")
        self.manifest = self.folder / "frozen.sha256"
        self.script = "benchmarks/model.py"
        current = self.checkout / self.script
        current.parent.mkdir()
        current.write_bytes(b"new")
        self.prepare([b"old"])

    def prepare(self, versions):
        with tarfile.open(self.archive, "w:gz") as f:
            for v in versions:
                member = tarfile.TarInfo(self.script)
                member.size = len(v)
                f.addfile(member, BytesIO(v))
        entries = [(self.script, b"old")] + [
            (p.relative_to(self.checkout), p.read_bytes()) for p in (self.data, self.archive)
        ]
        self.manifest.write_text("".join(f"{sha256(v).hexdigest()}  {n}\n" for n, v in entries))

    def check(self):
        verify_protocol(self.checkout, self.folder)

    def test_old_source_still_verified(self):
        self.check()
        self.data.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.check()

    def test_changed_archive(self):
        with self.archive.open("ab") as f:
            f.write(b"extra")
        with self.assertRaises(ValueError):
            self.check()

    def test_no_archive_seal(self):
        self.manifest.write_text("\n".join(self.manifest.read_text().splitlines()[:-1]))
        with self.assertRaises(ValueError):
            self.check()

    def test_missing_or_ambiguous_source(self):
        for versions in ([], [b"new"], [b"old", b"old"]):
            with self.subTest(versions=versions), self.assertRaises(ValueError):
                self.prepare(versions)
                self.check()


if __name__ == "__main__":
    main()
