"""Guard against stale renders, swapped roles and visually plausible wrong fills."""
import json
from pathlib import Path
import runpy
import tempfile
import unittest

import numpy as np

HERE = Path(__file__).resolve().parent
verify = runpy.run_path(str(HERE/"verify-indicators.py"))
DATA = HERE.parent/"evidence/interaction/indicators"


class IndicatorChecks(unittest.TestCase):
    def test_capture_cannot_reuse_the_previous_frame_with_a_fresh_receipt(self):
        replay = runpy.run_path(str(HERE/"compare-control-states.py"))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for channel in ("swiftui", "gpui"):
                folder = root/channel
                folder.mkdir()
                source = DATA/"light"/channel
                (folder/"input.json").symlink_to(source/"input.json")
                for i in range(len(verify["LEVELS"])):
                    index = 5 if i == 6 and channel == "gpui" else i
                    (folder/f"frame-{i}.png").symlink_to(source/f"frame-{index}.png")
            with self.assertRaisesRegex(ValueError, "Unchanged capacity"):
                dict(replay["indicators"](root))

    def test_read_only_roles_and_stale_values(self):
        path = DATA/"light/gpui/ax-3.json"
        for field, wrong in [("writable", True), ("value", 0.25), ("role", "AXSlider"),
                             ("actions", ["AXPress"]), ("max", 100)]:
            with self.subTest(field=field):
                nodes = json.loads(path.read_text())
                nodes["Sync"][field] = wrong
                with self.assertRaises(AssertionError):
                    verify["check_values"](nodes, "gpui", 50)

    def test_linux_must_distinguish_capacity_from_progress(self):
        data = json.loads((DATA/"linux/dark/wayland-2/input.json").read_text())
        row = data["frames"][0]
        row["Reserve"]["role"] = "progress bar"
        with self.assertRaises(AssertionError):
            verify["check_values"](row, "linux", 0)

    def test_wrong_direction_stale_frames_and_tint(self):
        expected, _ = verify["frames"](DATA/"light/swiftui", "light", 2, "swiftui")
        rust, _ = verify["frames"](DATA/"light/gpui", "light", 2, "gpui")
        for name, i, wrong in [
            ("Download", 3, np.fliplr(rust["Download"][3])),
            ("Capacity", 1, rust["Capacity"][0]),
            ("Reserve", 4, np.fliplr(rust["Reserve"][4])),
            ("Sync", 7, rust["Sync"][6]),
            ("Reserve", 9, rust["Reserve"][4]),
        ]:
            with self.subTest(name=name, index=i):
                frames = rust[name].copy()
                frames[i] = wrong
                with self.assertRaises(AssertionError):
                    verify["compare"]({name: expected[name]}, {name: frames}, 2, False)
