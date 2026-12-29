"""Guard the exact device and toolchain choice used in the Apple workflows."""
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

selector = runpy.run_path(str(Path(__file__).with_name("ci-xcode.py")))


class InstalledXcode(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.apps = Path(directory.name)

    def install(self, name, version, *, alias=None):
        bundle = self.apps / f"Xcode_{name}.app"
        developer = bundle / "Contents/Developer"
        developer.mkdir(parents=True)
        (developer / "version").write_text(version)
        if alias:
            (self.apps / f"Xcode_{alias}.app").symlink_to(bundle)

    def select(self):
        def read(_, *, text, env=None):
            if env is None:
                return "Xcode 27.1\nBuild version 27A9275"
            return (Path(env["DEVELOPER_DIR"]) / "version").read_text()

        def sdk(cmd, *, check, env, stdout):
            if "27.11" in env["DEVELOPER_DIR"]:
                raise subprocess.CalledProcessError(1, cmd)

        with patch.object(subprocess, "check_output", read), patch.object(subprocess, "run", sdk):
            return selector["select_xcode"](self.apps.iterdir())

    def test_stable_alias_and_newest_working_sdk(self):
        self.install("27.12_Beta", "Xcode 27.12", alias="27.12")
        self.install("27.11", "Xcode 27.11")  # missing simulator SDK
        self.install("27.10", "Xcode 27.10")
        self.install("27.9", "Xcode 27.9")
        self.assertEqual(self.select(), self.apps / "Xcode_27.10.app/Contents/Developer")

    def test_only_promoted_candidate_and_no_downgrade(self):
        self.install("26.6", "Xcode 26.6")
        self.install("27.4_RC", "Xcode 27.4", alias="27.4")
        self.install("27.3_Release_Candidate", "Xcode 27.3\nBuild version 27C46", alias="27.3")
        self.assertIsNone(self.select())
        path = self.apps / "Xcode_27.3.app/Contents/Developer"
        (path / "version").write_text("Xcode 27.3\nBuild version 27C47\n")
        self.assertEqual(self.select(), path)


def row(kind, state="Shutdown", available=True):
    return {"deviceTypeIdentifier": f"com.apple.CoreSimulator.SimDeviceType.{kind}",
            "udid": kind, "state": state, "isAvailable": available}


class SimulatorChoice(unittest.TestCase):
    def test_common_models_on_newest_runtime(self):
        devices = {
            ".SimRuntime.iOS-27-9": [row("iPhone-17e"), row("iPad-mini")],
            ".SimRuntime.iOS-27-10": [row("iPhone-18-Pro"), row("iPhone-17"),
                                      row("iPad-Pro"), row("iPad-A16")],
        }
        self.assertEqual(selector["select_device"](devices, "iPhone"), "iPhone-17")
        self.assertEqual(selector["select_device"](devices, "iPad"), "iPad-A16")

    def test_no_silent_pass_with_an_old_busy_or_missing_tablet(self):
        devices = {
            ".SimRuntime.iOS-26-4": [row("iPad-A16")],
            ".SimRuntime.iOS-27-2": [row("iPhone-17"), row("iPad-A16", "Booted"),
                                      row("iPad-mini", available=False)],
        }
        with self.assertRaisesRegex(SystemExit, "iPad"):
            selector["select_device"](devices, "iPad")


if __name__ == "__main__":
    unittest.main()
