"""Regression cases for standalone GlassControlGroup geometry, input and paint."""
import json
from pathlib import Path
import runpy
import shutil
import tempfile
import unittest

study = runpy.run_path(str(Path(__file__).with_name("verify-control-group-guests.py")))
base = study["BASE"]


class ControlGroup(unittest.TestCase):
    def reject(self, step, change=None, *, mode="inline", direction="ltr", swap=None):
        source = base / "mac" / "light" / direction
        report = study["read"](source / (mode + ".json"))
        rows = {row["step"]: row for row in report["states"]}
        names = [value.split(":")[0] for value in study["sequence"](mode, direction == "rtl")]
        self.assertEqual(list(rows), names)
        if change:
            change(rows[step])
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "light" / direction
            shutil.copytree(source, folder)
            (folder / (mode + ".json")).write_text(json.dumps(report))
            if swap:
                shutil.copyfile(source / f"{mode}-{swap}.png", folder / f"{mode}-{step}.png")
            refs = study["native"](base / "mac", direction, "light")
            colors = study["reference_colors"]("light")
            with self.assertRaises(AssertionError):
                study["verify"](folder, names, refs, colors, rtl=direction == "rtl", mode=mode)

    def test_toolbar_squares_fail_standalone_measurement(self):
        before = study["read"](base / "before/inline.json")["states"][0]
        self.reject("wide", lambda row: row.update(peers=before["peers"]))

    def test_unmirrored_rtl(self):
        self.reject("wide", lambda row: row["peers"][0].update(frame=[24, 24, 54, 24]), direction="rtl")

    def test_wrap_overlap(self):
        self.reject("narrow", lambda row: row["peers"][2].update(frame=[24, 48, 92, 24]))

    def test_touch_target(self):
        self.reject("wide", lambda row: row["peers"][0].update(frame=[24, 24, 54, 24]), mode="inline-touch")

    def test_grab_stays_with_save(self):
        self.reject("drop", lambda row: row["calls"].append("Send"))
        self.reject("away", swap="save")

    def test_blocked_action(self):
        self.reject("block", lambda row: row.update(accepted=True))

    def test_break_and_restore(self):
        self.reject("ignored", swap="save")
        self.reject("restored", swap="wide")

    def test_focus_skips_disabled_then_includes_enabled(self):
        self.reject("next", lambda row: row["peers"][1].update(focused=True))
        self.reject("enable", lambda row: row["peers"][1].update(enabled=False))
        self.reject("middle", swap="last")

    def test_duplicate_or_lost_activation(self):
        self.reject("saved", lambda row: row["calls"].append("Save"))
        self.reject("invoke", lambda row: row["calls"].pop())

    def test_cancel_is_distinct_from_tap(self):
        self.reject("stop", lambda row: row.update(contact=["tap"]), mode="inline-touch")
        self.reject("done", lambda row: row["calls"].pop())


class GuestCommands(unittest.TestCase):
    def reject(self, platform, step, change):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / platform
            shutil.copytree(base / platform, folder)
            path = folder / "inline-rtl/states.json"
            rows = study["read"](path)
            target = next(row for row in rows if row["step"] == step)
            change(target)
            path.write_text(json.dumps(rows))
            with self.assertRaises(AssertionError):
                study["grade"](folder)

    def test_windows_group_and_invoke(self):
        self.reject("windows", "wide", lambda row: row["peers"][0].update(parent="ToolBar"))
        self.reject("windows", "invoke", lambda row: row["status"]["calls"].pop())

    def test_ubuntu_narrow_and_button_state(self):
        self.reject("ubuntu", "picked", lambda row: row["peers"][2].update(selected=True))
        self.reject("ubuntu", "wrapped", lambda row: row["peers"][2].update(bounds=[24, 24, 92, 24]))


if __name__ == "__main__":
    unittest.main()
