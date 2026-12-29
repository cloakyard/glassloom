"""Exercise the default checker and its writer in a disposable checkout."""

import os
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("check-control-defaults.py")
CHECKER = runpy.run_path(str(SCRIPT))


class ControlDefaultsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.script = self.root / "scripts" / SCRIPT.name
        self.script.parent.mkdir()
        self.script.write_bytes(SCRIPT.read_bytes())
        self.rust = {}
        self.web = {}
        for kind, (source, module) in CHECKER["CONTROLS"].items():
            src = self.rust[kind] = self.root / "crates/glassloom/src" / source
            dst = self.web[kind] = self.root / "ports/web" / module
            src.parent.mkdir(parents=True, exist_ok=True)
            dst.parent.mkdir(parents=True, exist_ok=True)
            start = f"// BEGIN shared {kind} defaults\n"
            end = f"// END shared {kind} defaults"
            src.write_bytes((start + "const MS: u64 = 10;\nconst LOW: f32 = 0.099;\n"
                             "const HIGH: f64 = 100.;\n" + end).encode())
            text = "// Café\n" + start + "const MS = 10;\nconst LOW = 0.099;\nconst HIGH = 100;\n"
            dst.write_bytes((text + end + "\nexport {MS};").replace("\n", "\r\n").encode())

    def run_checker(self, *args, code=0):
        result = subprocess.run([sys.executable, self.script, *args], cwd=self.root,
                                text=True, capture_output=True)
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        return result.stdout + result.stderr

    def test_drift_reports_every_file_and_repair_preserves_surrounding_bytes(self):
        self.run_checker()
        expected = {}
        for path in self.web.values():
            expected[path] = path.read_bytes()
            path.write_bytes(expected[path].replace(b"LOW = 0.099", b"LOW = 0.1"))
        report = self.run_checker(code=1)
        for path in self.web.values():
            self.assertIn(path.name, report)
            self.assertIn(b"LOW = 0.1;", path.read_bytes())
        self.assertIn("-const LOW = 0.1;", report)
        self.assertIn("+const LOW = 0.099;", report)
        self.assertIn("--write", report)
        self.run_checker("--write")
        for path in self.web.values():
            self.assertEqual(path.read_bytes(), expected[path])
            os.utime(path, (10, 10))
        self.run_checker("--write")
        self.run_checker()
        self.assertTrue(all(path.stat().st_mtime == 10 for path in self.web.values()))

    def test_validate_all_sources_before_any_write(self):
        first = self.web["material"]
        stale = first.read_bytes().replace(b"MS = 10", b"MS = 20")
        first.write_bytes(stale)
        last = self.rust["refresh"]
        last.write_bytes(last.read_bytes().replace(b"100.", b"1. / 0."))
        error = self.run_checker("--write", code=2)
        self.assertIn(last.name, error)
        self.assertEqual(first.read_bytes(), stale)

    def test_reject_missing_reordered_repeated_or_malformed_markers_and_constants(self):
        for path in [self.rust["slider"], self.web["slider"]]:
            original = path.read_bytes()
            for bad in [
                original.replace(b"END shared", b"END incorrect"),
                original.replace(b"BEGIN shared", b" BEGIN shared"),
                original.replace(b"BEGIN", b"XX").replace(b"END", b"BEGIN").replace(b"XX", b"END"),
                original + b"\n" + original,
                original.replace(b"const LOW", b"const MS"),
                original.replace(b"0.099", b"alert(1)"),
                original.replace(b"const LOW", b"// comment\nconst LOW"),
            ]:
                with self.subTest(path=path, bad=bad):
                    path.write_bytes(bad)
                    self.run_checker("--write", code=2)
                    self.assertEqual(path.read_bytes(), bad)
                    path.write_bytes(original)

    def test_reject_unsupported_types_and_empty_rust_blocks(self):
        source = self.rust["material"]
        original = source.read_bytes()
        for invalid in [original.replace(b"u64", b"usize"),
                        b"\n".join(line for line in original.splitlines() if line.startswith(b"//"))]:
            source.write_bytes(invalid)
            self.assertIn(source.name, self.run_checker("--write", code=2))

    def test_scalars_are_plain_finite_decimals_and_integers_are_safe(self):
        scalar = CHECKER["scalar"]
        self.assertEqual(scalar("u64", "9007199254740991"), "9007199254740991")
        self.assertEqual(scalar("f32", "-0.000"), "-0")
        self.assertEqual(scalar("f64", "12.5000"), "12.5")
        for kind, raw in [
            ("u64", "-1"), ("u64", "2."), ("u64", "010"), ("u64", "9007199254740992"),
            ("f32", "NaN"), ("f64", "1e999"), ("f64", "Infinity"), ("f64", "1.0/2."),
            ("f32", "0." + "0"*50 + "1"), ("f64", "9"*400 + "."), ("Web", "0xFF"),
        ]:
            with self.subTest(kind=kind, raw=raw):
                with self.assertRaises(ValueError):
                    scalar(kind, raw)


if __name__ == "__main__":
    unittest.main()
