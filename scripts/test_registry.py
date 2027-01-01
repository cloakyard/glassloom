"""Failures that a successful build of a single backend would not detect."""
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch
from zipfile import ZipFile

check = runpy.run_path(str(Path(__file__).with_name("check-registry")))
desktop = check["RENDERER"]
core = check["LINUX_CORE"]
linux = check["LINUX_PLATFORM"]
names = ["glassloom", desktop, core, linux]
index = "file:///example/index"


def package(name):
    return dict(name=name, version="0.1.0", source="registry+" + index)


class RegistryTests(unittest.TestCase):
    def test_consumer_is_isolated_under_checkout_target(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            manifest = root / "Cargo.toml"
            original = '[workspace]\nmembers = []\n'
            manifest.write_text(original)
            app = check["init_consumer"](root / "target", "registry-app")
            metadata = json.loads(subprocess.check_output(
                ["cargo", "metadata", "--offline", "--no-deps", "--format-version=1"], cwd=app))
            self.assertEqual(Path(metadata["workspace_root"]), app)
            self.assertEqual(manifest.read_text(), original)
            self.assertFalse((root / "Cargo.lock").exists())

    def test_source_identity_matches_both_locked_workspaces(self):
        root = check["ROOT"]
        source = tomllib.loads((check["LIB"] / "Cargo.toml").read_text())["package"]["version"]
        for folder, names in [(root, {"glassloom", "glassloom-probe"}), (root / "ports/linux", {"glassloom"})]:
            manifest = tomllib.loads((folder / "Cargo.toml").read_text())
            self.assertEqual(manifest["package"]["version"], source)
            lock = tomllib.loads((folder / "Cargo.lock").read_text())
            versions = {p["name"]: p["version"] for p in lock["package"] if p["name"] in names and "source" not in p}
            self.assertEqual(versions, dict.fromkeys(names, source))

    def test_registry_selection_for_stable_and_prerelease_consumers(self):
        args = check["dependency_args"]
        self.assertEqual(args("0.2.0", True), ["glassloom@=0.2.0"])
        self.assertEqual(args("0.3.0", False), ["glassloom", "--registry", "rehearsal"])
        self.assertEqual(args("1.2.3-rc.1", False), ["glassloom@=1.2.3-rc.1", "--registry", "rehearsal"])

    def test_prerelease_web_packages_are_always_content_addressed(self):
        package_web = runpy.run_path(str(Path(__file__).with_name("package-web")))["package"]

        def build(command, *, text):
            folder = command[-1] / "glassloom-source"
            folder.mkdir(parents=True)
            (folder / "glass.wgsl").write_bytes(b"fixture")
            return folder.name

        with tempfile.TemporaryDirectory() as tmp, patch("subprocess.check_output", side_effect=build):
            root = Path(tmp)
            package_web.__globals__["ROOT"] = root
            (root / "crates/glassloom").mkdir(parents=True)
            (root / "reference/fixtures/web").mkdir(parents=True)
            (root / "reference/fixtures/web/consumer.json").write_text(json.dumps(
                dict(version="glassloom-source", sha256=hashlib.sha256(b"fixture").hexdigest())))
            for version, preview in [("1.2.3-rc.1", False), ("0.3.0", False), ("0.3.0", True)]:
                (root / "crates/glassloom/Cargo.toml").write_text(f'[package]\nversion = "{version}"\n')
                dest = root / f"{version}-{preview}"
                package_web(dest, preview=preview)
                archive, = dest.glob("*.zip")
                digest = hashlib.sha256(archive.read_bytes()).hexdigest()
                expected = "0.3.0" if version == "0.3.0" and not preview else f"dev-{digest[:12]}"
                self.assertEqual(archive.name, f"Glassloom-Web-{expected}.zip")
                with ZipFile(archive) as bundle:
                    heading = bundle.read("glassloom-web/README.md").decode().splitlines()[0]
                    suffix = " development preview" if expected.startswith("dev-") else ""
                    self.assertEqual(heading, f"# Glassloom Web {version}{suffix}")

    def graph(self, *deps, on_linux=False):
        app = dict(name="consumer", source=None, dependencies=[dict(name="glassloom")])
        packages = [app, package("glassloom"), *deps]
        return check["validate_graph"](packages, "consumer", "test-host", index, "0.1.0", names, on_linux)

    def test_packaging_excludes_checkout_examples_but_preserves_platform_tables(self):
        source = (check["LIB"] / "Cargo.toml").read_text()
        expected = tomllib.loads(source)
        self.assertIn("serde_json", expected.pop("dev-dependencies"))
        self.assertEqual(tomllib.loads(check["package_manifest"](source)), expected)
        self.assertEqual(check["package_manifest"]("[package]\n[dev-dependencies]\n"), "[package]\n")

    @patch.object(sys, "path", [str(Path(__file__).resolve().parent), *sys.path])
    def test_staged_renderers_share_their_platform_tables_with_the_native_adapters(self):
        source = (check["LIB"] / "Cargo.toml").read_text().replace("../../.deps/gpui", "gpui")
        port = (check["ROOT"] / "ports/linux/Cargo.toml").read_text()
        manifest = check["target_manifest"](check["package_manifest"](source), port, "0.1.0")
        parsed = tomllib.loads(manifest)
        self.assertNotIn("gpui", parsed["dependencies"])
        mac_win = parsed["target"][check["DESKTOP_TARGET"]]["dependencies"]
        self.assertIn("raw-window-handle", mac_win)
        self.assertEqual(mac_win["gpui"]["package"], desktop)
        self.assertNotIn("ashpd", mac_win)
        linux_deps = parsed["target"][check["LINUX_TARGET"]]["dependencies"]
        self.assertEqual(linux_deps["raw-window-handle"], mac_win["raw-window-handle"])
        self.assertEqual(linux_deps["ashpd"], tomllib.loads(port)["dependencies"]["ashpd"])
        self.assertEqual(linux_deps["gpui_modern"]["package"], core)

    @unittest.skipUnless(shutil.which("cargo"), "requires Cargo")
    def test_development_resolves_new_compatible_crates_without_changing_release(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "src").mkdir()
            (root / "src/lib.rs").touch()
            # Keep the consumer independent when TMPDIR is under target/.
            (root / "Cargo.toml").write_text(
                '[workspace]\n[package]\nname = "consumer"\nversion = "0.1.0"\nedition = "2021"\n'
                '[dependencies]\nlens = "1"\n')
            # Use a local directory registry so real Cargo resolution runs offline.
            (root / ".cargo").mkdir()
            (root / ".cargo/config.toml").write_text(
                '[source.crates-io]\nreplace-with = "local"\n[source.local]\ndirectory = "vendor"\n')

            def add_version(version):
                crate = root / "vendor" / ("lens-" + version)
                (crate / "src").mkdir(parents=True)
                (crate / "src/lib.rs").touch()
                (crate / "Cargo.toml").write_text(f'[package]\nname = "lens"\nversion = "{version}"\n')
                (crate / ".cargo-checksum.json").write_text('{"files": {}, "package": null}')

            lock = root / "Cargo.lock"
            reviewed = root / "reviewed.lock"
            add_version("1.0.0")
            check["prepare_lock"](root, reviewed, False)
            lock.rename(reviewed)
            original = reviewed.read_bytes()
            add_version("1.1.0")
            add_version("2.0.0")
            for development, expected in [(True, "1.1.0"), (False, "1.0.0")]:
                check["prepare_lock"](root, reviewed, development)
                packages = tomllib.loads(lock.read_text())["package"]
                self.assertEqual([p["version"] for p in packages if p["name"] == "lens"], [expected])
                self.assertEqual(reviewed.read_bytes(), original)

    def test_installed_actions_exclude_factories_and_device_policy(self):
        with tempfile.TemporaryDirectory() as temp:
            pages = Path(temp)
            commands = pages / "commands"
            commands.mkdir()
            surfaces = {
                pages / "struct.GlassButton.html": ("new",),
                pages / "struct.GlassFieldClipboard.html": ("text", "has_text"),
                pages / "struct.GlassDocumentGroup.html": ("new", "open"),
                commands / "struct.GlassCommandGroup.html": ("new", "item", "sidebar"),
                commands / "struct.GlassCommandMenu.html": ("view", "place"),
                commands / "struct.GlassCommand.html": ("new", "shortcut"),
            }
            for path, methods in surfaces.items():
                path.write_text("".join(f'<section id="method.{m}"></section>' for m in methods))
            verify = check["verify_shared_actions"]
            verify(pages)
            for owner, method in (("GlassFieldClipboard", "paste_button"),
                                  ("GlassDocumentGroup", "new_document_button"),
                                  ("GlassCommandGroup", "inspector"),
                                  ("GlassCommandGroup", "toolbar"),
                                  ("GlassCommandGroup", "import_from_devices")):
                path = next(pages.rglob(f"struct.{owner}.html"))
                original = path.read_text()
                path.write_text(original + f'<section id="method.{method}"></section>')
                with self.subTest(method=method), self.assertRaisesRegex(ValueError, owner + "::" + method):
                    verify(pages)
                path.write_text(original)
            for action in ("TakePhoto", "ScanDocument", "AddSketch"):
                path = commands / f"struct.{action}.html"
                path.touch()
                with self.subTest(action=action), self.assertRaisesRegex(ValueError, action):
                    verify(pages)
                path.unlink()
            (commands / "struct.GlassCommandMenu.html").unlink()
            with self.assertRaisesRegex(ValueError, "GlassCommandMenu::view"):
                verify(pages)

    def test_windows_surface_matches_the_source_even_before_the_version_bump(self):
        with tempfile.TemporaryDirectory() as temp:
            public, candidate = Path(temp) / "public", Path(temp) / "candidate"
            for app in (public, candidate):
                (app / "src").mkdir(parents=True)
                check["prepare_checks"](app, "0.2.0", public=app == public, windows=True)
            old = public / "src/bin/surface.rs"
            self.assertEqual(old.read_bytes(), (check["ROOT"] / "release/0.2.0/surface.rs").read_bytes())
            self.assertEqual([old], list(old.parent.glob("*.rs")))
            self.assertFalse((public / "tests/api_dev.rs").exists())
            self.assertTrue((candidate / "tests/api_dev.rs").is_file())
            self.assertEqual((public / "tests/api_0_2.rs").read_bytes(),
                             (check["ROOT"] / "release/0.2.0/api_0_2.rs").read_bytes())
            self.assertFalse((candidate / "tests/api_0_2.rs").exists())
            self.assertTrue((candidate / "tests/api_0_3.rs").is_file())
            self.assertFalse((public / "tests/api_0_3.rs").exists())
            self.assertEqual(old.read_bytes(), (candidate / "src/bin/surface_0_2.rs").read_bytes())
            self.assertEqual((candidate / "src/bin/surface.rs").read_bytes(),
                             (check["LIB"] / "examples/surface.rs").read_bytes())

    def test_registry_examples_include_the_installer_inventory_and_keep_the_old_slider(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            starters = runpy.run_path(str(check["ROOT"] / "scripts/install"))["STARTERS"]
            examples = root / "examples"
            examples.mkdir()
            release = root / "0.2.0"
            release.mkdir()
            (release / "slider.rs").write_text("fn main() {}")
            check["stage_starters"](examples, release, development=False)
            self.assertEqual(list(examples.iterdir()), [examples / "slider.rs"])
            self.assertEqual((examples / "slider.rs").read_text(), "fn main() {}")
            check["stage_starters"](examples, release, development=True)
            self.assertIn("glassloom::gpui_linux::current_platform(", (examples / "slider.rs").read_text())
            self.assertIn("glassloom::gpui_linux::current_platform(", (examples / "tab_search.rs").read_text())
            self.assertIn("glassloom::gpui_linux::linux_platform(", (examples / "library.rs").read_text())
            for path in examples.rglob("*.rs"):
                code = path.read_text(encoding="utf-8")
                self.assertNotIn("gpui_accesskit", code)
                self.assertNotIn("glassloom::glassloom::", code)
            package = {"targets": [{"kind": ["example"], "name": name.replace("-", "_")}
                                   for name in starters]}
            names = check["installed_starters"](package, root)
            self.assertEqual(names, sorted(path.stem for path in examples.glob("*.rs")))
            self.assertEqual(names, sorted(name.replace("-", "_") for name in starters))
            self.assertIn("aperture", names)
            self.assertIn("glassloom::gpui_linux::current_platform(", (examples / "aperture.rs").read_text())
            for path in ("aperture/symbols.rs", "aperture/prism.jpg"):
                self.assertEqual((examples / path).read_bytes(), (check["LIB"] / "examples" / path).read_bytes())
            # These paths come from the Rust entry points. Checking against
            # STARTERS alone would let staging and verification omit the same file.
            for path in ("adaptive_toolbar/overflow.rs", "forms/study.rs", "forms/trip.rs",
                         "lightbox/verify.rs", "fieldwork/river.jpg"):
                with self.subTest(path=path):
                    asset = examples / path
                    data = asset.read_bytes()
                    if asset.suffix == ".jpg":
                        self.assertEqual(data, (check["LIB"] / "examples" / path).read_bytes())
                    asset.unlink()
                    with self.assertRaisesRegex(ValueError, path):
                        check["installed_starters"](package, root)
                    asset.write_bytes(data)
            package["targets"].pop()
            with self.assertRaisesRegex(ValueError, "starter mismatch"):
                check["installed_starters"](package, root)

    def test_jpeg_is_only_an_example_dependency(self):
        doc = tomllib.loads(check["package_manifest"]((check["LIB"] / "Cargo.toml").read_text())
                            + check["EXAMPLE_DEPS"])
        self.assertEqual(doc["dev-dependencies"],
                         {"async-channel": "2.5",
                          "image": {"version": "0.25", "default-features": False, "features": ["jpeg"]}})
        self.assertNotIn("jpeg", doc["dependencies"]["image"].get("features", []))

    @unittest.skipUnless(shutil.which("cargo"), "requires Cargo")
    def test_updated_examples_cannot_hide_a_broken_upgrade(self):
        with tempfile.TemporaryDirectory() as temp:
            app = Path(temp)
            (app / "src").mkdir()
            (app / "Cargo.toml").write_text('[workspace]\n[package]\nname="app"\nversion="0.3.0"\nedition="2024"\n')
            current, starter = app / "current.md", app / "current.rs"
            current.write_text("```rust\nassert!(true);\n```\n")
            starter.write_text("fn main() {}")
            baseline = app / "published"
            baseline.mkdir()
            (baseline / "slider.rs").write_text("fn main() { removed_slider(); }")
            (baseline / "crate-README.md").write_text("```rust\nremoved_surface();\n```\n")
            check["prepare_examples"](app, current, starter, baseline)
            for flags, symbol in [(("check", "--bins"), "removed_slider"),
                                  (("test", "--doc"), "removed_surface")]:
                with self.subTest(symbol=symbol):
                    result = subprocess.run(["cargo", *flags, "--offline", "--target-dir", app / "target"], cwd=app,
                                            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(symbol, result.stdout)
            self.assertEqual((app / "src/main.rs").read_bytes(), starter.read_bytes())

    def test_each_target_gets_one_gpui_revision(self):
        self.assertEqual(self.graph(package(desktop)), 2)
        self.assertEqual(self.graph(package(core), package(linux), on_linux=True), 3)
        for extra in (package(core), package(desktop), package("gpui"), dict(name="local", source=None)):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                self.graph(package(desktop), extra)
        with self.assertRaises(ValueError):
            self.graph(package(core), on_linux=True)

    def test_no_renderer_substitution(self):
        for field, value in (("source", "registry+file:///another"), ("version", "0.1.1")):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "Wrong version or source"):
                self.graph({**package(desktop), field: value})

    def test_reject_bad_archive_target_or_version_before_creating_index(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            entry = root / "index/gl/as/glassloom"
            entry.parent.mkdir(parents=True)
            (root / "glassloom-0.1.0.crate").write_bytes(b"test archive")
            record = dict(name="glassloom", vers="0.1.0", cksum="incorrect", deps=[])
            for error in ("Unexpected package", "Unexpected target selection", "exact packaged dependency"):
                entry.write_text(json.dumps(record))
                with self.assertRaisesRegex(ValueError, error):
                    check["make_index"](root, "0.1.0", names)
                self.assertFalse((root / "index/.git").exists())
                if error == "Unexpected package":
                    record["cksum"] = hashlib.sha256(b"test archive").hexdigest()
                else:
                    record["deps"] = [dict(name=alias, package=name, target=target, req="^0.1")
                                      for alias, name, target in (("gpui", desktop, check["DESKTOP_TARGET"]),
                                                                  ("gpui_linux", linux, check["LINUX_TARGET"]),
                                                                  ("gpui_modern", core, check["LINUX_TARGET"]))]

    def test_windows_opt_in_must_reach_renderer(self):
        tree = f"glassloom v0.1.0|\n{desktop} v0.1.0|default,runtime_shaders"
        with patch.dict("os.environ", {"GLASSLOOM_CHECK_WINDOWS": "0"}), patch(
                "subprocess.check_output", side_effect=[tree, tree.replace("0|\n", "0|windows-glass\n")]):
            with self.assertRaisesRegex(ValueError, "feature selection"):
                check["check_windows"](Path("."), names)
