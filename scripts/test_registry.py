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
core = check["CORE"]
platform = check["PLATFORM"]
hosts = ("aarch64-apple-darwin", "x86_64-unknown-linux-gnu", "aarch64-pc-windows-msvc")
names = sorted(set.union(*(check["runtime_packages"](host) for host in hosts)))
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

    def graph(self, *deps, host=hosts[0]):
        app = dict(name="consumer", source=None, dependencies=[dict(name="glassloom")])
        packages = [app, package("glassloom"), *deps]
        return check["validate_graph"](packages, "consumer", host, index, "0.1.0", names)

    def test_packaging_excludes_checkout_examples_but_preserves_platform_tables(self):
        source = (check["LIB"] / "Cargo.toml").read_text()
        expected = tomllib.loads(source)
        self.assertIn("serde_json", expected.pop("dev-dependencies"))
        for target in expected["target"].values():
            target.pop("dev-dependencies", None)
        self.assertEqual(tomllib.loads(check["package_manifest"](source)), expected)
        self.assertEqual(check["package_manifest"]("[package]\n[dev-dependencies]\n"), "[package]\n")

    @patch.object(sys, "path", [str(Path(__file__).resolve().parent), *sys.path])
    def test_staged_renderers_share_their_platform_tables_with_the_native_adapters(self):
        source = (check["LIB"] / "Cargo.toml").read_text().replace("../../.deps/gpui", "gpui")
        manifest = check["target_manifest"](check["package_manifest"](source), "0.3.0")
        parsed = tomllib.loads(manifest)
        for name, package in (("gpui", core), ("gpui_platform", platform)):
            dep = parsed["dependencies"][name]
            self.assertEqual(dep["package"], package)
            self.assertEqual(dep["version"], "=0.3.0")
        features = parsed["dependencies"]["gpui_platform"]["features"]
        self.assertTrue({"font-kit", "runtime_shaders", "x11", "wayland"} <= set(features))
        for feature in ("font-kit", "x11", "wayland", "runtime_shaders"):
            with self.subTest(feature=feature), self.assertRaisesRegex(ValueError, "Desktop selector"):
                check["target_manifest"](source.replace(f'"{feature}"', '"missing"'), "0.3.0")
        for target, spec in parsed["target"].items():
            self.assertFalse(any(name.startswith("gpui") for name in spec["dependencies"]))
            self.assertEqual("ashpd" in spec["dependencies"], target == 'cfg(target_os = "linux")')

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
            self.assertFalse((candidate / "src/bin/surface_0_2.rs").exists())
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
            self.assertIn("glassloom::gpui_platform::", (examples / "slider.rs").read_text())
            self.assertIn("glassloom::gpui_platform::", (examples / "tab_search.rs").read_text())
            self.assertIn("glassloom::gpui_platform::linux(", (examples / "library.rs").read_text())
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
            self.assertIn("glassloom::gpui_platform::", (examples / "aperture.rs").read_text())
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

    def test_consumer_uses_only_installed_sources(self):
        with tempfile.TemporaryDirectory() as temp:
            app = Path(temp)
            (app / "src").mkdir()
            readme, starter = app / "current.md", app / "current.rs"
            readme.write_text("Installed guide")
            starter.write_text("fn main() {}")
            check["prepare_examples"](app, readme, starter)
            self.assertEqual((app / "README.md").read_bytes(), readme.read_bytes())
            self.assertEqual((app / "src/main.rs").read_bytes(), starter.read_bytes())
            self.assertFalse((app / "src/bin").exists())

    def test_each_target_gets_one_shared_core_and_its_own_backend(self):
        for host in hosts:
            with self.subTest(host=host):
                selected = check["runtime_packages"](host)
                self.assertIn(core, selected)
                self.assertIn(platform, selected)
                packages = [package(name) for name in selected - {"glassloom"}]
                self.assertEqual(self.graph(*packages, host=host), 5)
                for extra in (package(core), package("gpui"), package("gpui_platform"),
                              package("gpui_renderer_wgpu"), dict(name="local", source=None),
                              package(next(name for name in names if name not in selected))):
                    with self.assertRaises(ValueError):
                        self.graph(*packages, extra, host=host)
                with self.assertRaises(ValueError):
                    self.graph(*packages[:-1], host=host)

    def test_no_renderer_substitution(self):
        others = [package(name) for name in check["runtime_packages"](hosts[0]) - {"glassloom", core}]
        for field, value in (("source", "registry+file:///another"), ("version", "0.1.1")):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "Wrong version or source"):
                self.graph({**package(core), field: value}, *others)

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
                                      for alias, name, target in (("gpui", core, None),
                                                                  ("gpui_platform", platform, None))]

    def test_windows_opt_in_changes_only_the_library(self):
        packages = check["runtime_packages"](hosts[-1])
        tree = "\n".join(f"{name} v0.3.0|" for name in sorted(packages))
        glass = tree.replace("glassloom v0.3.0|", "glassloom v0.3.0|windows-glass")
        with patch.dict("os.environ", {"GLASSLOOM_CHECK_WINDOWS": "0"}), patch(
                "subprocess.check_output", side_effect=[tree, glass, tree, tree]):
            check["check_windows"](Path("."), names)
            with self.assertRaisesRegex(ValueError, "feature selection"):
                check["check_windows"](Path("."), names)
