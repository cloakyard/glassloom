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
        env = dict(os.environ, GLASS_GPUI_ARCHIVE=str(self.bad))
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
        self.reject("linux", "GPUI archive checksum mismatch")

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
        self.assertIn("tab-search", installer["STARTERS"])
        self.assertIn("aperture", installer["STARTERS"])
        def stub(path, target):
            (path / "gpui").mkdir(parents=True)
            (path / "gpui/Cargo.lock").write_text("fixture")

        for starter in installer["STARTERS"]:
            for platform in ("macos", "windows", "linux"):
                dest = self.root / platform / starter
                dest.parent.mkdir(exist_ok=True)
                with self.subTest(starter=starter, platform=platform), patch.dict(
                        app.__globals__, install_library=stub):
                    app(dest, platform, starter)
                    manifest = tomllib.loads((dest / "Cargo.toml").read_text())
                    self.assertNotIn("gpui_linux", manifest["dependencies"])
                    self.assertEqual("async-channel" in manifest["dependencies"], starter == "lightbox")
                    self.assertEqual("windows-glass" in manifest.get("features", {}), platform == "windows")
                    src = dest / "src"
                    self.assertTrue((src / "main.rs").is_file())
                    self.assertEqual((dest / "Cargo.lock").read_text(), "fixture")
                    self.assertIn("glassloom::gpui_platform::", (src / "main.rs").read_text())
                    self.assertEqual("gpui" in manifest["dependencies"], starter in ("library", "lightbox"))
                    photos = {p.relative_to(src).as_posix() for p in src.rglob("*.jpg")}
                    expected = {"glass-studio": {"fieldwork/coast.jpg", "fieldwork/river.jpg"},
                                "aperture": {"fieldwork/coast.jpg", "fieldwork/river.jpg", "aperture/prism.jpg"},
                                "fieldwork": {"fieldwork/coast.jpg", "fieldwork/river.jpg"},
                                "tab-search": {"fieldwork/coast.jpg", "fieldwork/river.jpg"},
                                "lightbox": {"fieldwork/river.jpg"}}.get(starter, set())
                    self.assertEqual(photos, expected)
                    self.assertEqual("image" in manifest["dependencies"], bool(expected))
                    if expected:
                        self.assertEqual(manifest["dependencies"]["image"]["features"], ["jpeg"])
                    for photo in photos:
                        original = INSTALL.parents[1] / "crates/glassloom/examples" / photo
                        self.assertEqual((src / photo).read_bytes(), original.read_bytes())
                    for path in src.rglob("*.rs"):
                        code = path.read_text(encoding="utf-8")
                        self.assertNotIn("gpui_accesskit", code)
                        files = re.findall(r'(?:#\[path\s*=\s*|include(?:_str|_bytes)?!\(\s*)"([^"]+)"', code)
                        for relative in files:
                            # Report every missing module even when several
                            # were added to a single starter in the same change.
                            with self.subTest(source=path.relative_to(src), dependency=relative):
                                dependency = (path.parent / relative).resolve()
                                self.assertTrue(dependency.is_relative_to(src.resolve()))
                                self.assertTrue(dependency.is_file(), relative)

    def test_export_refuses_to_replace_existing_directory(self):
        self.dest.mkdir()
        marker = self.dest / "library"
        marker.write_bytes(b"user build")
        result = subprocess.run([sys.executable, INSTALL.with_name("check-starters"),
                                 "--export-bins", self.dest], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("new directory", result.stderr)
        self.assertEqual(marker.read_bytes(), b"user build")

    def test_starter_checks_reject_stale_or_unbundled_dependencies(self):
        import runpy
        import tomllib

        tools = runpy.run_path(str(INSTALL.with_name("check-starters")))
        vendor = self.dest / "vendor/glassloom"
        (vendor / "gpui/crates/gpui").mkdir(parents=True)
        gpui = vendor / "gpui/crates/gpui/Cargo.toml"
        gpui.write_text('[package]\nversion="0.0.0"\n')
        manifest = vendor / "Cargo.toml"
        version = tomllib.loads((INSTALL.parents[1] / "crates/glassloom/Cargo.toml").read_text())["package"]["version"]
        for actual in ("0.0.0", version):
            manifest.write_text(f'[package]\nname="glassloom"\nversion="{actual}"\n[dependencies.gpui]\npath="gpui/crates/gpui"\n')
            if actual != version:
                with self.assertRaisesRegex(ValueError, "version"):
                    tools["check_vendor"](self.dest, "windows")
        with self.assertRaisesRegex(ValueError, "needs GPUI"):
            tools["check_vendor"](self.dest, "windows")
        gpui.write_text('[package]\nversion="0.3.0"\n')
        self.assertEqual(tools["check_vendor"](self.dest, "windows"), vendor)
        check = tools["check_dependencies"]
        dep = dict(name="glassloom", path=str(vendor))
        package = dict(dependencies=[dep], features={})
        check(package, vendor, "linux")
        package["dependencies"].append(dict(name="gpui", path=str(vendor)))
        with self.assertRaisesRegex(ValueError, "bundled gpui"):
            check(package, vendor, "linux")
        package["dependencies"].pop()
        with self.assertRaisesRegex(ValueError, "windows-glass"):
            check(package, vendor, "windows")
        package["features"]["windows-glass"] = ["glassloom/windows-glass"]
        check(package, vendor, "windows")
        dep["path"] = None
        with self.assertRaisesRegex(ValueError, "bundled glassloom"):
            check(package, vendor, "macos")

    def test_export_selects_the_matching_cargo_product(self):
        import json
        import runpy
        from unittest.mock import patch

        build = runpy.run_path(str(INSTALL.with_name("check-starters")))["build"]
        self.dest.mkdir()
        binary = self.root / "glassloom-app.exe"
        binary.write_bytes(b"built")
        artifact = dict(target=dict(name="glassloom-app"), executable=str(binary))
        data = b"".join(json.dumps(item).encode() + b"\n" for item in (
            dict(target=dict(name="build-script-build"), executable=str(self.bad)),
            dict(target=dict(name="glassloom-app"), executable=None), artifact))
        with patch("subprocess.check_output", return_value=data) as cargo:
            build(self.root, "glass-studio", self.dest, glass=True)
            self.assertIn("windows-glass", cargo.call_args.args[0])
        self.assertEqual((self.dest / "glass_studio_d3d11.exe").read_bytes(), b"built")
