"""Failure paths must never leave a half-installed renderer or overwrite an app."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

INSTALL = Path(__file__).resolve().with_name("install")


class Installer(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.dest = self.root / "My App"
        self.bad = self.root / "bad archive"
        self.bad.write_bytes(b"untrusted bytes")

    def reject(self, platform, message):
        env = dict(os.environ, GLASS_GPUI_ARCHIVE=str(self.bad), GLASS_ZED_ARCHIVE=str(self.bad))
        # Simulate a Git Bash installation where only the selected Python
        # interpreter works. A second lookup of "python3" fails before hashing.
        if os.name != "nt":
            alias = self.root / "python3"
            alias.write_text("#!/bin/sh\nexit 91\n")
            alias.chmod(0o755)
            env["PATH"] = str(self.root) + os.pathsep + env["PATH"]
        before = set(self.root.iterdir())
        result = subprocess.run([sys.executable, INSTALL, "--platform", platform, self.dest], cwd=self.root,
                                env=env, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(message, result.stderr)
        self.assertEqual(before, set(self.root.iterdir()))

    def test_existing_directory(self):
        self.dest.mkdir()
        marker = self.dest / "Cargo.toml"
        marker.write_text("my application")
        self.reject("macos", "destination already exists")
        self.assertEqual(marker.read_text(), "my application")

    def test_dangling_link(self):
        self.dest.symlink_to(self.root / "missing")
        self.reject("linux", "destination already exists")
        self.assertTrue(self.dest.is_symlink())

    def test_bad_desktop_archive(self):
        for platform in ("macos", "windows"):
            with self.subTest(platform=platform):
                self.reject(platform, "GPUI archive checksum mismatch")

    def test_bad_linux_archive(self):
        self.reject("linux", "Zed archive checksum mismatch")

    def test_unsupported_backend(self):
        self.reject("web", "invalid choice")
