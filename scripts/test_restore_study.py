"""Exercise selective study restores without a network or the historical data."""
from pathlib import Path
import runpy
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

restore = runpy.run_path(str(Path(__file__).with_name("restore-study.py")))["restore"]


class RestoreStudy(unittest.TestCase):
    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, text=True).strip()

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.git("init", "-q")
        for path in ("light/swiftui/sub/frame.png", "dark/swiftui/A.png", "nested/dark/swiftui/B.png"):
            dest = self.root / "evidence" / path
            dest.parent.mkdir(parents=True)
            dest.write_bytes(b"original")
        self.git("add", "-f", "evidence")
        tree = self.git("write-tree")
        self.git("read-tree", "--empty")
        (self.root / "evidence").rename(self.root / "old")
        revision = patch.dict(restore.__globals__, REVISION=tree)
        revision.start()
        self.addCleanup(revision.stop)

    def test_glob_matches_one_level_and_preserves_index(self):
        paths = ["evidence/*/swiftui/"]
        self.assertEqual(restore(paths, root=self.root), 2)
        self.assertEqual(restore(paths, root=self.root), 0)
        self.assertFalse((self.root / "evidence/nested").exists())
        self.assertEqual(self.git("ls-files"), "")

    def test_preserve_local_changes_and_reject_traversal(self):
        name = "evidence/dark/swiftui/A.png"
        self.assertEqual(restore([name], root=self.root), 1)
        (self.root / name).write_bytes(b"modified")
        with self.assertRaisesRegex(ValueError, "overwrite"):
            restore(["evidence/dark"], root=self.root)
        self.assertEqual((self.root / name).read_bytes(), b"modified")
        for paths in ([], ["outside"], ["evidence/../outside"]):
            with self.assertRaises(ValueError):
                restore(paths, root=self.root)

    def test_unavailable_archive_requires_explicit_fetch(self):
        with patch.dict(restore.__globals__, REVISION="0" * 40):
            with self.assertRaisesRegex(ValueError, "--fetch"):
                restore(["evidence/dark"], root=self.root)
