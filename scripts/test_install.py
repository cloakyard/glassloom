"""Failure paths must never leave a half-installed renderer or overwrite an app."""
import os
from pathlib import Path
import re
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

    def test_starter_cannot_be_combined_with_library_or_a_path(self):
        for args in (["--starter", "slider", "--library-only"], ["--starter", "../slider"]):
            result = subprocess.run([sys.executable, INSTALL, *args, self.dest], cwd=self.root,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertFalse(self.dest.exists())

    def test_all_starters_are_self_contained_on_each_desktop(self):
        import runpy
        import tomllib
        from unittest.mock import patch

        installer = runpy.run_path(str(INSTALL))
        app = installer["install_app"]
        for starter in installer["STARTERS"]:
            for platform in ("macos", "windows", "linux"):
                dest = self.root / platform / starter
                dest.parent.mkdir(exist_ok=True)
                with self.subTest(starter=starter, platform=platform), patch.dict(
                        app.__globals__, install_library=lambda path, target: path.mkdir()):
                    app(dest, platform, starter)
                    manifest = tomllib.loads((dest / "Cargo.toml").read_text())
                    self.assertEqual("gpui_linux" in manifest["dependencies"], platform == "linux")
                    self.assertEqual("windows-glass" in manifest.get("features", {}), platform == "windows")
                    src = dest / "src"
                    self.assertTrue((src / "main.rs").is_file())
                    for path in src.rglob("*.rs"):
                        code = path.read_text(encoding="utf-8")
                        self.assertNotIn("gpui_accesskit", code)
                        for relative in re.findall(r'(?:path = |include_str!\()"([^"]+)"', code):
                            dependency = (path.parent / relative).resolve()
                            self.assertTrue(dependency.is_relative_to(src.resolve()))
                            self.assertTrue(dependency.is_file(), relative)
