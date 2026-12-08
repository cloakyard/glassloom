"""Keep default shortcuts scoped to the right action and retain the early Wayland misses."""
import copy
import json
import runpy
import unittest
from pathlib import Path

import numpy as np

verify = runpy.run_path(str(Path(__file__).with_name("verify-button-variants.py")))
ROOT = verify["ROOT"]


class ButtonVariants(unittest.TestCase):
    def test_sibling_return_and_disabled_action(self):
        phases = json.loads((ROOT/"navigation/light/gpui/variants.json").read_text())["phases"]
        verify["check_events"](phases, False, True)
        for name, key, value in [("Details-return", "actions", 78), ("Browse-focus", "focus", 3),
                                 ("disabled-return", "actions", 120), ("plain-side", "actions", 64)]:
            with self.subTest(name=name), self.assertRaises(AssertionError):
                changed = copy.deepcopy(phases)
                next(p for p in changed if p["name"] == name)[key] = value
                verify["check_events"](changed, False, True)

    def test_first_wayland_frames(self):
        for scale in (1, 2):
            path = ROOT/"first"/f"wayland-{scale}"
            phases = json.loads((path/"focus.json").read_text())["phases"]
            verify["check_events"](phases, True, True)

            def sample(phase, index):
                return verify["sample"](verify["read"](path, phase, scale), index, scale)

            # AT-SPI had retired the actions while the previous ink was still visible.
            self.assertTrue(np.array_equal(sample("disabled", 1), sample("rest", 1)))
            self.assertGreater(abs(sample("Browse-blocked", 1)-sample("rest", 1)).max(), 40)
            if scale == 2:
                self.assertTrue(np.array_equal(sample("Browse-held", 0), sample("rest", 0)))
                self.assertGreater(abs(sample("Browse-back", 0)-sample("rest", 0)).max(), 10)
