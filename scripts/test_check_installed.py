"""Exercise the local audit using temporary lockfiles and mocked tool output."""
from contextlib import redirect_stdout
from importlib import metadata
import io
import json
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
with patch.object(sys, "path", [str(HERE), *sys.path]):
    audit = runpy.run_path(str(HERE / "check-installed.py"))


class InstalledTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.site = self.root / "site"
        self.site.mkdir()
        (self.site / ".node-version").write_text("26.1.0\n")
        self.direct = "node_modules/@scope/tool"
        self.nested = self.direct + "/node_modules/inner"
        self.packages = {
            "": {"devDependencies": {"@scope/tool": "2.0.1"}},
            self.direct: {"version": "2.0.1"},
            self.nested: {"version": "1.0.2"},
            "node_modules/other-os": {"optional": True, "version": "3.0.0"},
        }
        (self.site / "package.json").write_text(json.dumps({"packageManager": "npm@12.0.0", **self.packages[""]}))

    def install(self, key, version):
        directory = self.site / key
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "package.json").write_text(json.dumps({"version": version}))

    def check(self):
        (self.site / "package-lock.json").write_text(json.dumps({"packages": self.packages}))
        return audit["check_modules"](self.site)

    def test_missing_install_and_missing_required_paths(self):
        with self.assertRaisesRegex(ValueError, "Missing node_modules"):
            self.check()
        (self.site / "node_modules").mkdir()
        self.packages[self.direct]["optional"] = True
        with self.assertRaisesRegex(ValueError, "Missing node_modules/@scope/tool"):
            self.check()
        self.install(self.direct, "2.0.1")
        with self.assertRaisesRegex(ValueError, "inner/package.json"):
            self.check()
        del self.packages[self.direct]
        with self.assertRaisesRegex(ValueError, "Missing direct dependency"):
            self.check()

    def test_nested_and_optional_versions(self):
        self.install(self.direct, "2.0.1")
        self.install(self.nested, "1.0.1")
        with self.assertRaisesRegex(ValueError, "inner installed 1.0.1, expected 1.0.2"):
            self.check()
        self.install(self.nested, "1.0.2")
        self.assertEqual(self.check(), (2, 1))
        self.install("node_modules/other-os", "2.0.0")
        with self.assertRaisesRegex(ValueError, "other-os installed"):
            self.check()

    def test_reject_escaping_paths_even_if_optional(self):
        self.install(self.direct, "2.0.1")
        self.install(self.nested, "1.0.2")
        for key in ("node_modules/../escape", "/tmp/escape", "node_modules/.", r"node_modules\..\escape"):
            self.packages[key] = {"optional": True}
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "Invalid package path"):
                self.check()
            del self.packages[key]
        try:
            (self.site / "node_modules/other-os").symlink_to(self.root, target_is_directory=True)
        except OSError as error:
            self.skipTest(str(error))
        with self.assertRaisesRegex(ValueError, "escapes node_modules"):
            self.check()

    def test_executable_resolution(self):
        with patch("shutil.which", return_value=None), self.assertRaisesRegex(ValueError, "Missing naga"):
            audit["command_version"]("naga")
        with patch("shutil.which", return_value="npm.cmd"), patch("subprocess.check_output", return_value="12.0.0") as run:
            self.assertEqual(audit["command_version"]("npm"), "12.0.0")
            self.assertEqual(run.call_args.args[0], ["npm.cmd", "--version"])

    def test_installed_tools_and_python_metadata(self):
        for path in audit["DOCKERFILES"]:
            target = self.root / path
            target.parent.mkdir(parents=True)
            target.write_bytes((HERE.parent / path).read_bytes())
        pins = {name: version for path in audit["DOCKERFILES"]
                for _, name, version, _ in audit["container_pins"](path, (self.root / path).read_text())}
        rust = pins["Rust stable"]
        output = dict(node="v26.1.0\n", npm="12.0.0", naga=audit["NAGA_VERSION"],
                      rustc=f"rustc {rust} (rev)", cargo=f"cargo {rust} (rev)")

        def run(args, **kwargs):
            self.assertEqual(args[1:], ["--version"])
            self.assertEqual(kwargs["env"]["RUSTUP_AUTO_INSTALL"], "0")
            self.assertEqual(kwargs["env"]["npm_config_offline"], "true")
            return output[args[0]]

        with (patch("shutil.which", side_effect=lambda name: name), patch("subprocess.check_output", run),
              patch.object(metadata, "version", side_effect=pins.__getitem__) as pip,
              redirect_stdout(io.StringIO())):
            audit["check_tools"](self.root)
            for name in output:
                with patch.dict(output, {name: "0.0.0"}), self.assertRaisesRegex(ValueError, name):
                    audit["check_tools"](self.root)
            pip.side_effect = metadata.PackageNotFoundError()
            with self.assertRaisesRegex(ValueError, "missing"):
                audit["check_tools"](self.root)


if __name__ == "__main__":
    unittest.main()
