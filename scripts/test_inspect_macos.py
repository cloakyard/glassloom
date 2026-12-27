"""End-to-end tests for the hidden Metal inspector and recovery after edits."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location("mac", Path(__file__).with_name("inspect-macos.py"))
mac = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mac)
CLI = ["node", mac.ROOT / "site/scripts/inspect.mjs", "--backend", "macos"]


class Inspection(unittest.TestCase):
    def test_watch_coalesces_writes_and_bounds_delay(self):
        for stale, revisions, delays in [
            (False, [1, 1, 1, 1, 1, 2, 3, 3], [.02, .04, .08, .15, .15, .02, .02]),
            (False, [2, 2], [.02]),
            (True, [1, 1], [.02]),
            (False, [None, None, 2, 2], [.02] * 3),
            (False, [2, 3, 4, 5, 6], [.02] * 4),
        ]:
            with self.subTest(revisions=revisions), patch.object(mac, "revision", side_effect=revisions), \
                    patch.object(mac.time, "sleep") as sleep:
                mac.wait_for_save(1, stale)
                self.assertEqual([call.args[0] for call in sleep.call_args_list], delays)

    @unittest.skipUnless(os.name == "posix", "requires Unix executable permissions")
    def test_stable_binary(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(mac, "CARGO", Path(tmp)):
            binary = Path(tmp) / "product"
            original = b"x" * (1024 * 1024) + b"1"
            binary.write_bytes(original)
            cached, digest = mac.stable_binary(binary)
            self.assertEqual(cached.parent, mac.CARGO)
            self.assertFalse(cached.samefile(binary))
            self.assertEqual(cached.read_bytes(), original)
            self.assertEqual(digest, hashlib.sha256(original).hexdigest())
            inode = cached.stat().st_ino

            # A fresh Cargo file with identical bytes keeps the launch file.
            binary.unlink()
            binary.write_bytes(original)
            self.assertEqual(mac.stable_binary(binary), (cached, digest))
            self.assertEqual(cached.stat().st_ino, inode)

            # A change in the second chunk must replace the cached bytes.
            changed = original[:-1] + b"2"
            binary.write_bytes(changed)
            updated = hashlib.sha256(changed).hexdigest()
            self.assertEqual(mac.stable_binary(binary), (cached, updated))
            self.assertNotEqual(cached.stat().st_ino, inode)
            self.assertEqual(cached.read_bytes(), changed)
            for corrupt in (original, changed[:-1], changed + b"extra"):
                cached.write_bytes(corrupt)
                self.assertEqual(mac.stable_binary(binary), (cached, updated))
                self.assertEqual(cached.read_bytes(), changed)

            cached.unlink()
            binary.chmod(0o700)
            cached.symlink_to(binary)
            self.assertEqual(mac.stable_binary(binary), (cached, updated))
            self.assertFalse(cached.is_symlink())
            self.assertEqual(cached.stat().st_mode & 0o777, 0o700)
            self.assertEqual(binary.read_bytes(), changed)

    def test_discovery_and_rejections(self):
        result = json.loads(subprocess.check_output([*CLI, "list", "--json"]))
        self.assertEqual(result["scenes"], mac.CATALOG)
        for args in [["run", "../slider"], ["run", "native/strength", "--scenario", "arbitrary"],
                     ["run", "native/soundings", "--renderer", "webgpu"],
                     ["list", "--capture", "frames"]]:
            process = subprocess.run([*CLI, *args], capture_output=True)
            self.assertEqual(process.returncode, 2)
            self.assertFalse(process.stdout)

    @unittest.skipUnless(sys.platform == "darwin", "requires a macOS Metal session")
    def test_scenes(self):
        for name, scene in mac.CATALOG.items():
            for scenario in scene["scenarios"]:
                with self.subTest(scene=name, scenario=scenario):
                    record = json.loads(subprocess.check_output(
                        [*CLI, "run", name, "--scenario", scenario, "--capture", "frames"]))
                    self.assertEqual(record["status"], "passed")
                    settings = record["settings"]
                    self.assertEqual(settings["nativeWindow"], "hidden")
                    self.assertEqual(settings["activation"], "simulated")
                    frames = record["observations"]["checkpoints"]
                    self.assertEqual(record["checked"], sum(f["checked"] for f in frames))
                    self.assertEqual([a["stage"] for a in record["artifacts"]], [f["stage"] for f in frames])
                    self.assertGreaterEqual(len(frames), 3)
                    self.assertEqual((frames[0]["stage"], frames[-1]["stage"]), ("initial", "final"))
                    if scenario.startswith("touch-"):
                        contacts = [f for f in frames if f["input"]["kind"] == "contact"]
                        self.assertGreaterEqual(len(contacts), 2)
                        self.assertEqual(contacts[0]["actions"], ["begin"])
                        self.assertTrue(all("actions" in f for f in contacts))
                    if name == "native/views":
                        self.assertIn("panel", frames[-1]["regions"])
                    if name in ("native/views", "native/tabs"):
                        self.assertEqual(frames[-2]["stage"], "landing")
                        self.assertEqual(frames[-2]["changes"], frames[-1]["changes"])
                        self.assertEqual(frames[-2]["value"], frames[-1]["value"])
                    if name == "native/tabs":
                        self.assertIn("firstShadow", frames[-1]["regions"])
                    if scenario == "lost-button":
                        self.assertEqual(frames[-1]["changes"], 0)
                    if scenario == "cancel-retry":
                        self.assertEqual(frames[-1]["changes"], 1)
                    for item in record["artifacts"]:
                        path = mac.ROOT / item["path"]
                        self.assertTrue(path.is_relative_to(mac.ROOT / "target/inspect" / record["session"]))
                        self.assertEqual(path.stat().st_mode & 0o077, 0)
                        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), item["sha256"])
                        self.assertEqual(item["width"], settings["scale"] * 360)
                        self.assertEqual(item["height"], settings["scale"] * 200)
                    if scenario == "deactivate":
                        self.assertEqual([f["stage"] for f in frames if not f["simulatedActive"]],
                                         ["deactivate", "release"])

    @unittest.skipUnless(sys.platform == "darwin", "requires a macOS Metal session")
    def test_watch_recovers(self):
        # Only edit a synthetic copy. Share the serialized build cache as an
        # ordinary second CLI session would. Never change a user's source.
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            mac.sync(root, mac.sources()[1])
            example = root / mac.CATALOG["native/strength"]["source"]
            original = example.read_text()
            fault = original.replace(".step(5.)", ".step(10.)")
            self.assertNotEqual(fault, original)
            self.addCleanup(os.umask, os.umask(0o077))
            reports = []
            real_build = mac.build

            def build(log):
                binary = real_build(log)
                if len(reports) == 2:
                    # A save during a successful build invalidates its result.
                    example.write_text(fault)
                return binary

            class Finished(Exception):
                pass

            def emit(**record):
                reports.append(record)
                if len(reports) == 1:
                    example.write_text(original + "\ncompile_error!(\"fixture error\");\n")
                elif len(reports) == 2:
                    example.write_text(original + "\n// superseded\n")
                elif len(reports) == 3:
                    self.assertEqual(record["status"], "stale")
                elif len(reports) == 4:
                    example.write_text(original)
                elif len(reports) == 5:
                    raise Finished()

            with patch.object(mac, "ROOT", root), patch.object(mac, "build", build), \
                    patch.object(mac, "emit", emit), patch.object(sys, "argv", [
                        "inspect", "watch", "native/strength", "--capture", "failure"]):
                with self.assertRaises(Finished):
                    mac.main()
            first, broken, stale, changed, recovered = reports
            self.assertEqual([r["status"] for r in reports], ["passed", "failed", "stale", "failed", "passed"])
            self.assertEqual(broken["reason"], "cargo-build")
            self.assertTrue((root / broken["diagnostics"]).is_file())
            self.assertNotIn("observations", stale)
            self.assertNotIn("replayMs", stale)
            self.assertNotIn("diagnostics", stale)
            self.assertFalse((root / "target/inspect" / stale["session"] / "3/diagnostics.log").exists())
            self.assertFalse(stale["artifacts"])
            self.assertIn({"check": "final.value", "expected": 55, "actual": 60}, changed["failures"])
            self.assertEqual(len(changed["artifacts"]), 3)
            self.assertEqual(first["input"], recovered["input"])
            self.assertNotEqual(changed["input"], recovered["input"])
            self.assertEqual(recovered["generation"], 5)
            self.assertFalse(recovered["artifacts"])


if __name__ == "__main__":
    unittest.main()
