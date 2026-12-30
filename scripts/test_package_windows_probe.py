"""Check the offline Windows readback bundle without starting the test binary."""
from hashlib import sha256
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
package = runpy.run_path(str(ROOT / "scripts/package-windows-probe.py"))["package"]


class WindowsProbePackage(unittest.TestCase):
    def test_bundle_is_reproducible_and_never_replaces_an_existing_archive(self):
        with TemporaryDirectory() as tmp:
            executable = Path(tmp, "renamed.exe")
            executable.write_bytes(
                b"MZ\0GLASSLOOM_D3D_FIXTURES\0GLASSLOOM_WARP_OUTPUT\0GLASSLOOM_ADAPTER_OUTPUT"
            )
            first = Path(tmp, "first.zip")
            second = Path(tmp, "second.zip")
            digest = package(executable, first)
            self.assertEqual(package(executable, second), digest)
            self.assertEqual(sha256(first.read_bytes()).hexdigest(), digest)
            with self.assertRaises(FileExistsError):
                package(executable, first)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            with ZipFile(first) as archive:
                charts = ("backdrop.png", "backdrop-shifted.png", "steps-backdrop.png")
                folders = ("", "dark/", "contrast/increased/light/", "contrast/increased/dark/")
                fixtures = [f"reference/fixtures/macos/{folder}{chart}" for folder in folders for chart in charts]
                fixtures += ["reference/groups/camera.png", "reference/groups/brick.png", "reference/groups/stripes.png"]
                self.assertCountEqual(archive.namelist(), fixtures + ["d3d11.exe", "Run-Glassloom.cmd"])
                self.assertEqual(archive.read("d3d11.exe"), executable.read_bytes())
                for name in fixtures:
                    self.assertEqual(archive.read(name), (ROOT / name).read_bytes())
                runner = archive.read("Run-Glassloom.cmd")
                self.assertNotIn(b"\n", runner.replace(b"\r\n", b""))
                for args in (b"", b"--ignored adapter_ "):
                    self.assertIn(
                        b'"%~dp0d3d11.exe" ' + args + b"--test-threads=1 --nocapture\r\nexit /b %errorlevel%",
                        runner,
                    )

    def test_warp_only_executable_cannot_be_used_for_adapter_readback(self):
        with TemporaryDirectory() as tmp:
            executable = Path(tmp, "old.exe")
            executable.write_bytes(b"MZ\0GLASSLOOM_D3D_FIXTURES\0GLASSLOOM_WARP_OUTPUT")
            output = Path(tmp, "probe.zip")
            with self.assertRaisesRegex(ValueError, "portable D3D11"):
                package(executable, output)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
