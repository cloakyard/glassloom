"""Reject stale or duplicated Atlas geometry, selection, motion and actions."""
import copy
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

scripts = Path(__file__).resolve().parent
with patch.object(sys, "path", [str(scripts), *sys.path]):
    study = runpy.run_path(str(scripts / "verify-atlas-desktop.py"))
root = study["ARCHIVE"]


class AtlasStudy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mac = {r["step"]: r for r in study["read"](root / "mac/light/states.json")}

    def reject(self, step, label, **fields):
        nodes = copy.deepcopy(self.mac[step]["ax"])
        peer = next(node for node in nodes if node["label"] == label)
        peer.update(fields)
        with self.assertRaises(AssertionError):
            study["peers"](step, nodes, "mac", study["binding"](step))

    def test_mislabelled_section(self):
        self.reject("saved", "Route", parent="Forecast")

    def test_drag_defers_selection(self):
        self.reject("reach", "Weather", value=True)

    def test_canceled_drag_resets_lens(self):
        image = study["MODEL"]["rgb"](root / "mac/light" / self.mac["reach"]["image"])
        with self.assertRaises(AssertionError):
            study["accent"](image, 2, "late", study["binding"]("late"), 0, False)

    def test_hidden_destination_falls_back_to_first(self):
        self.reject("hide", "Notes", value=False)

    def test_minimized_accessory_keeps_focus_when_expanded(self):
        self.reject("clear", "Next stop", focused=False)

    def test_only_one_accessory_exists_during_minimization(self):
        nodes = self.mac["mini"]["ax"]
        prior = next(n for n in self.mac["mirror"]["ax"] if n["label"] == "Next stop")
        with self.assertRaises(AssertionError):
            study["peers"]("mini", nodes+[prior], "mac", study["binding"]("mini"))

    def test_inline_button_has_moved(self):
        self.reject("mini", "Next stop", frame=[305, 402, 94, 28])

    def test_all_six_dark_label_crops_have_recovered(self):
        rgb = study["MODEL"]["rgb"]
        before = study["route_contrast"](rgb(root / "before-dark-route.png"), 2)
        after = study["route_contrast"](rgb(root / "mac/dark/route.png"), 2)
        self.assertEqual(before.keys(), after.keys())
        self.assertEqual(len(after), 6)
        self.assertTrue(all(before[k] < 3 and after[k] > 4.5 for k in before))

    def test_stale_companion(self):
        image = study["MODEL"]["rgb"](root / "mac/light" / self.mac["regular"]["image"])
        panel = study["MODEL"]["crop"](image, 2, (197, 121, 507, 361))
        with self.assertRaises(AssertionError):
            study["proposal"](panel.mean(2) < 165, 2, compact=True)

    def test_mirror_switches_primary_and_companion(self):
        image = study["MODEL"]["rgb"](root / "mac/light" / self.mac["regular"]["image"])
        panel = study["MODEL"]["crop"](image, 2, (197, 121, 507, 361))
        with self.assertRaises(AssertionError):
            study["proposal"](panel.mean(2) < 165, 2, mirrored=True)

    def test_late_release_or_reselection_must_not_emit_again(self):
        for step in ("late", "stale", "axReselect"):
            i = study["STEPS"].index(step)
            prior = self.mac[study["STEPS"][i-1]]["state"]
            self.assertEqual(self.mac[step]["state"], prior)


if __name__ == "__main__":
    unittest.main()
