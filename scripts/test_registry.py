"""Failures that a successful build of a single backend would not detect."""
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import tomllib
import unittest
from unittest.mock import patch

check = runpy.run_path(str(Path(__file__).with_name("check-registry")))
desktop = check["RENDERER"]
core = check["LINUX_CORE"]
linux = check["LINUX_PLATFORM"]
names = ["glassloom", desktop, core, linux]
index = "file:///example/index"


def package(name):
    return dict(name=name, version="0.1.0", source="registry+" + index)


class RegistryTests(unittest.TestCase):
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
