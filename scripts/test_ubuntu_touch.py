"""Exercise the Ubuntu receipt checker with archived logical output, without a Linux guest."""
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest


checker = runpy.run_path(str(Path(__file__).with_name("check-ubuntu-touch.py")))
runner = runpy.run_path(str(Path(__file__).with_name("run-ubuntu-touch.py")))
check = checker["check"]
ADAPTER = "llvmpipe (LLVM 22.1.8, 128 bits)"
LINE = f'Selected GPU adapter: "{ADAPTER}" (Vulkan)\n'


class UbuntuTouchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.binary = self.root / "fixture_touch"
        self.binary.write_bytes(b"test executable")
        self.session = self.root / "session.json"

    def fixture(self, studies=("splits",)):
        captures = []
        for study in studies:
            for client in ("wayland", "xwayland"):
                archive, scale = ("wayland", "1") if client == "wayland" else ("x11", "1.25")
                reference = checker["REFERENCES"] / study / f"linux/{archive}-touch.json"
                report = json.loads(reference.read_bytes())["scales"][scale]
                stem = client if study == "splits" else f"{client}-{study}"
                path = self.root / f"{stem}.json"
                path.write_text(json.dumps(report) + "\n")
                prefix = "[INFO gpui_renderer_wgpu::wgpu_context] " if client == "wayland" else ""
                path.with_suffix(".log").write_text(prefix + LINE)
                captures.append(dict(file=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                                     client=client, scale=report["scale"], adapter=ADAPTER, graphics="Vulkan"))
        return dict(system="Ubuntu 26.10", kernel="7.3.0-23-generic", machine="aarch64", desktop="ubuntu:GNOME",
                    session="wayland", binarySha256=hashlib.sha256(self.binary.read_bytes()).hexdigest(),
                    studies=list(studies), captures=captures, failures=[])

    def verify(self, data, **kwargs):
        self.session.write_text(json.dumps(data))
        return check(self.root, session=True, **kwargs)

    def test_all_pairs_and_binary(self):
        result = self.verify(self.fixture(runner["STUDIES"]), require_all=True, binary=self.binary)
        self.assertEqual(result["reports"], 16)
        self.assertEqual(result["scales"], {"wayland": 1, "xwayland": 1.25})
        self.assertEqual(result["studies"]["splits"]["sliderEdits"], 10)
        self.assertEqual(result["session"]["adapter"], ADAPTER)
        self.assertTrue(result["session"]["binaryChecked"])

    def ubuntu_edit(self, change=None, clients=("wayland", "xwayland")):
        data = self.fixture(("edit",))
        for capture in data["captures"]:
            path = self.root / capture["file"]
            report = json.loads(path.read_bytes())
            samples = report["samples"]
            for step, offset in ((156, 57), (158, 24), (160, 57), (167, 57)):
                samples[step][1] = f"title 0 {offset}"
            for step in range(242, 256):
                if step != 252:
                    samples[step][1] = "route 0 54" if step == 253 else "route 54 54"
            if change and capture["client"] in clients:
                step, field, value = change
                samples[step][field] = value
            path.write_text(json.dumps(report))
            capture["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        return data

    def test_ubuntu_offsets_require_an_edit_session(self):
        with self.assertRaisesRegex(ValueError, "requires --session"):
            check(self.root, ubuntu_fonts=True)
        with self.assertRaisesRegex(ValueError, "edit study"):
            self.verify(self.fixture(), ubuntu_fonts=True)

    def test_ubuntu_offsets_are_explicit_and_exact(self):
        with self.assertRaisesRegex(ValueError, "title 0 57"):
            self.verify(self.fixture(("edit",)), ubuntu_fonts=True)
        data = self.ubuntu_edit()
        with self.assertRaisesRegex(ValueError, "title 0 55"):
            self.verify(data)
        result = self.verify(data, ubuntu_fonts=True)
        fonts = result["studies"]["edit"]["ubuntuFonts"]
        self.assertEqual(fonts["changedSamples"], 17)
        self.assertEqual(sorted(i for d in fonts["selections"] for i in d["steps"]),
                         [156, 158, 160, 167, *range(242, 252), 253, 254, 255])

    def test_ubuntu_offsets_preserve_events_marks_and_client_equality(self):
        for change in ((156, 1, "title 0 56"), (158, 1, "title 0 25"), (167, 1, "title 1 57"),
                       (229, 1, "route 18 18"), (245, 1, "route 55 55"), (252, 1, "route 54 54"),
                       (253, 1, "route 54 54"), (160, 0, ["move", 781, 92]), (254, 2, True)):
            data = self.ubuntu_edit(change)
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, rf"samples\[{change[0]}\]"):
                self.verify(data, ubuntu_fonts=True)
        data = self.ubuntu_edit((255, 1, "route 48 48"), clients=("xwayland",))
        with self.assertRaisesRegex(ValueError, "xwayland-edit"):
            self.verify(data, ubuntu_fonts=True)

    def test_explicit_subset_and_unlisted_capture(self):
        data = self.fixture(("menu",))
        self.assertFalse(self.verify(data)["session"]["binaryChecked"])
        with self.assertRaisesRegex(ValueError, "studies"):
            self.verify(data, require_all=True)
        (self.root / "wayland-old.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "unlisted"):
            self.verify(data)

    def test_missing_duplicate_or_foreign_session_entries(self):
        data = self.fixture()
        captures = data["captures"]
        for field, value in (("system", "Debian"), ("desktop", "NOTGNOME"), ("session", "x11"),
                             ("machine", "x86_64"), ("binarySha256", "bad"), ("failures", [{}]),
                             ("studies", ["splits", "splits"]), ("studies", ["unknown"]),
                             ("studies", ["splits", "menu"]), ("captures", captures[:1]),
                             ("captures", captures * 2), ("captures", [None])):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                self.verify({**data, field: value})

    def test_logged_gl_and_forwarded_vulkan_are_not_software_runs(self):
        for adapter, backend in (("virgl", "Gl"), ("Venus", "Vulkan"), (ADAPTER, "Gl")):
            data = self.fixture()
            for capture in data["captures"]:
                capture.update(adapter=adapter, graphics=backend)
                (self.root / capture["file"]).with_suffix(".log").write_text(
                    f'Selected GPU adapter: "{adapter}" ({backend})\n')
            with self.assertRaisesRegex(ValueError, "expected Mesa llvmpipe"):
                self.verify(data)

    def test_capture_metadata(self):
        for field, value in (("file", "../wayland.json"), ("client", "xwayland"), ("adapter", "other"),
                             ("graphics", "Gl"), ("graphics", "Metal"), ("scale", True), ("scale", 1.5),
                             ("sha256", "0" * 64)):
            data = self.fixture()
            data["captures"][0][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                self.verify(data)

    def test_adapter_log_matches_exactly(self):
        data = self.fixture()
        path = self.root / "xwayland.log"
        for log in ("", LINE + LINE.replace(ADAPTER, "other")):
            path.write_text(log)
            with self.assertRaisesRegex(ValueError, "selected adapter"):
                self.verify(data)
        path.write_text(LINE.replace(ADAPTER, "other"))
        data["captures"][1]["adapter"] = "other"
        with self.assertRaisesRegex(ValueError, "adapter changed"):
            self.verify(data)
        path.unlink()
        with self.assertRaises(FileNotFoundError):
            self.verify(data)

    def test_changed_bytes_and_missing_file(self):
        data = self.fixture()
        self.binary.write_bytes(b"rebuilt")
        with self.assertRaisesRegex(ValueError, "binarySha256"):
            self.verify(data, binary=self.binary)
        path = self.root / "xwayland.json"
        path.write_bytes(path.read_bytes().strip())
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            self.verify(data)
        path.unlink()
        with self.assertRaises(FileNotFoundError):
            self.verify(data)

    def test_logical_mode_rejects_malformed_and_shared_regressions(self):
        self.fixture()
        self.assertEqual(check(self.root)["reports"], 2)
        with self.assertRaises(FileNotFoundError):
            check(self.root, session=True)
        path = self.root / "wayland.json"
        report = json.loads(path.read_bytes())
        path.write_text('{"scale":1,' + json.dumps(report)[1:])
        with self.assertRaisesRegex(ValueError, "duplicate field"):
            check(self.root)
        invalid = ["{", "[]"]
        invalid.extend(json.dumps(dict(report, scale=x)) for x in (0, -1, True, "1", float("inf"), float("nan")))
        for raw in invalid:
            path.write_text(raw)
            with self.subTest(raw=raw[:30]), self.assertRaises(ValueError):
                check(self.root)
        report["slider"]["editing"][-1] = 0
        for name in ("wayland", "xwayland"):
            (self.root / f"{name}.json").write_text(json.dumps(report))
        with self.assertRaisesRegex(ValueError, "editing"):
            check(self.root)


if __name__ == "__main__":
    unittest.main()
