"""A matching final screenshot must not hide a broken intermediate interaction."""
from copy import deepcopy
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
layout = runpy.run_path(str(HERE / "verify-layout-parity.py"))
splits = runpy.run_path(str(HERE / "verify-split-parity.py"))
links = runpy.run_path(str(HERE / "verify-link-parity.py"))


class RepresentativeParity(unittest.TestCase):
    def test_reject_original_stack_spacing(self):
        report = layout["read"](layout["PROOF"] / "gpui-switches.json")
        previous = layout["read"](layout["PROOF"] / "before/gpui-switches.json")
        # The early client used numeric values and a different focus protocol.
        # Reuse only the original geometry to isolate the spacing regression.
        for state in report["states"]:
            for control, old in zip(state["controls"], previous["states"][0]["controls"], strict=True):
                control["bounds"] = old["bounds"]
        with self.assertRaises(AssertionError):
            layout["check_panel"](report, "switches", "mac")

    def test_wrong_focus_ring_despite_correct_automation_state(self):
        frames = layout["PROOF"] / "windows/fields"
        panel = layout["read"](frames / "panel.json")
        with TemporaryDirectory() as temp:
            # Initial paint has no ring. The first focused paint must differ.
            for name in ("initial", "focus-first"):
                (Path(temp) / (name + ".png")).write_bytes((frames / "initial.png").read_bytes())
            with self.assertRaises(AssertionError):
                layout["check_panel"](panel, "fields", "windows", pictures=Path(temp))

    def test_web_stack_intermediate_states(self):
        report = layout["read"](layout["PROOF"].parent / "web-layout/results.json")
        for section, key, value in (("motion", "matched", 2), ("outlines", "contrast", 2.10),
                                    ("typing", "focus", -1), ("switches", "focus", 0)):
            with self.subTest(section=section), TemporaryDirectory() as temp:
                trial = deepcopy(report)
                trial["engines"]["webkit"]["dark"][section][1][key] = value
                path = Path(temp) / "results.json"
                path.write_text(json.dumps(trial))
                with self.assertRaises(AssertionError):
                    layout["web"](path)

    def test_lost_halfway_drag(self):
        expected = splits["reference"]()
        trial = splits["read"](splits["PROOF"] / "web.json")
        trace = trial["reports"]["firefox"]["held"]["dark-2"]
        trace["row-half"] = trace["row-full"]
        with TemporaryDirectory() as temp:
            path = Path(temp) / "web.json"
            path.write_text(json.dumps(trial))
            with self.assertRaises(AssertionError):
                splits["web"](path, expected)

    def test_disabled_link_retains_focus(self):
        trial = links["read"](links["PROOF"] / "web/chromium/light/events.json")
        trial["disabledFocus"] = True
        with TemporaryDirectory() as temp:
            folder = Path(temp) / "chromium/light"
            folder.mkdir(parents=True)
            (folder / "events.json").write_text(json.dumps(trial))
            with self.assertRaises(AssertionError):
                links["web"](folder, "light", {})
