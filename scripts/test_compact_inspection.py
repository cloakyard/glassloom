"""Only disposable fixtures, never the checkout's saved captures."""
import base64
import errno
import fcntl
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location("compact", Path(__file__).with_name("compact-inspection.py"))
compact = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(compact)
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=")


@unittest.skipUnless(sys.platform == "darwin", "macOS APFS only")
class Compact(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.fd = os.open(self.root, compact.DIR)
        self.addCleanup(os.close, self.fd)
        self.session = self.root / "session-unit"
        self.first = self.session / "1/replay/initial.png"
        self.last = self.session / "2/cases/native/range/drag-far/replay/final.png"
        for p in (self.first, self.last):
            p.parent.mkdir(parents=True)
            self.write(p)
        os.utime(self.last, ns=(time.time_ns(), self.first.stat().st_mtime_ns - 987654321))
        self.future = time.time_ns() + 2 * compact.AGE_NS

    def write(self, path, data=PNG):
        path.write_bytes(data)
        path.chmod(0o600)

    def scan(self, apply=True):
        with patch.object(time, "time_ns", return_value=self.future):
            return compact.scan(self.fd, apply)

    def test_only_clones_old_independent_exact_duplicates(self):
        log = self.last.parent / "report.json"
        self.write(log, b"keep")
        old = self.last.stat()
        self.assertEqual(compact.scan(self.fd, True)["files"], 0)
        report = self.scan(False)
        self.assertEqual(report["candidates"], 1, report)
        self.assertEqual(self.last.stat().st_ino, old.st_ino)
        result = self.scan()
        self.assertEqual(result["cloned"], 1, result)
        after = self.last.stat()
        self.assertEqual(old.st_mtime_ns, after.st_mtime_ns)
        self.assertEqual(old.st_mode, after.st_mode)
        self.assertNotIn(after.st_ino, (old.st_ino, self.first.stat().st_ino))
        self.assertEqual(after.st_nlink, 1)
        self.assertEqual(self.last.read_bytes(), PNG)
        self.assertEqual(self.scan()["alreadyShared"], 1)
        self.last.write_bytes(b"independent")
        self.assertEqual(self.first.read_bytes(), PNG)
        self.assertEqual(log.read_bytes(), b"keep")

    def test_scope_links_and_busy_files(self):
        self.write(self.root / "outside.png")
        self.write(self.last.parent / "bad.png", b"invalid")
        self.write(self.session / "extra.png")
        os.link(self.last, self.root / "hard.png")
        self.last.with_name("link.png").symlink_to(self.first)
        (self.session / "3").symlink_to(self.session / "1")
        os.mkfifo(self.last.with_name("pipe.png"))
        result = self.scan()
        self.assertEqual(result["files"], 1, result)
        self.assertEqual(result["cloned"], 0)
        (self.root / "hard.png").unlink()
        with self.last.open("rb") as locked:
            fcntl.flock(locked, fcntl.LOCK_EX)
            self.assertEqual(self.scan()["busy"], 1)

    def test_active_generation(self):
        for directory in (self.session / "1", self.session / "2", self.last.parent.parent):
            log = directory / "diagnostics.log"
            with log.open("ab"):
                report = self.scan()
            self.assertEqual(report["busy"], 1)
            self.assertEqual(report["cloned"], 0)
            self.assertEqual(self.scan()["cloned"], 0)
            log.unlink()
        self.assertEqual(self.scan()["cloned"], 1)

    def test_no_fallback_or_partial_replacement(self):
        old = self.last.stat()
        with patch.object(compact.APFS, "clone", side_effect=OSError(errno.ENOTSUP, "unsupported")):
            with self.assertRaises(OSError):
                self.scan()
        self.assertEqual(self.last.stat().st_ino, old.st_ino)
        self.assertEqual(self.last.read_bytes(), PNG)
        self.assertEqual(list(self.last.parent.iterdir()), [self.last])

    def test_equal_digest_is_not_enough(self):
        changed = PNG[:24] + bytes([PNG[24] ^ 1]) + PNG[25:]
        self.write(self.last, changed)
        with patch.object(compact.hashlib, "sha256"):
            result = self.scan()
        self.assertEqual(result["bytes"], 1, result)
        self.assertEqual(self.last.read_bytes(), changed)
        self.assertEqual(list(self.last.parent.iterdir()), [self.last])

    def test_preserve_save_during_exchange(self):
        swap = compact.APFS.swap
        new = self.root / "new"
        self.write(new, b"edited")

        def race(fs, parent, temp, name):
            if new.exists():
                new.replace(self.last)
            swap(fs, parent, temp, name)

        with patch.object(compact.APFS, "swap", race):
            result = self.scan()
        self.assertEqual(result["changed"], 1, result)
        self.assertEqual(self.last.read_bytes(), b"edited")
        self.assertEqual(list(self.last.parent.iterdir()), [self.last])


if __name__ == "__main__":
    unittest.main()
