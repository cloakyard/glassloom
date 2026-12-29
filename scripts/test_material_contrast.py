"""Negative controls for the archived material replay."""

import runpy
import unittest
from copy import deepcopy
from pathlib import Path

import numpy as np
from studio_capture import rgb

STUDY = runpy.run_path(str(Path(__file__).with_name("verify-material-contrast.py")))
ARCHIVE = STUDY["ARCHIVE"]


class MaterialComparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.native = STUDY["references"]()
        cls.before = STUDY["before"](cls.native)
        cls.group = {
            row["step"]: rgb(ARCHIVE / "mac/light" / row["image"])
            for row in STUDY["read"](ARCHIVE / "mac/light/states.json")
        }

    def test_each_role_and_each_arrangement_must_improve(self):
        previous = STUDY["read"](ARCHIVE / "results.json")["mac"]
        current = STUDY["desktop"]("mac", self.native, self.before, STUDY["FINISH"])
        STUDY["check_finish"](current, previous)
        for theme in STUDY["THEMES"]:
            for state in ("normal", "shift"):
                for role in range(2):
                    with self.subTest(theme=theme, state=state, role=role):
                        changed = deepcopy(current)
                        old = previous[theme][state]["primarySecondaryMAE"]
                        changed[theme][state]["primarySecondaryMAE"][role] = old[role]
                        with self.assertRaises(AssertionError):
                            STUDY["check_finish"](changed, previous)

    def test_stripe_and_edge_errors_are_independent(self):
        previous = STUDY["read"](ARCHIVE / "results.json")["mac"]
        current = STUDY["desktop"]("mac", self.native, self.before, STUDY["FINISH"])
        for metric in ("barSignalMAE", "edgeWidthMAEPt", "faceMax"):
            with self.subTest(metric=metric):
                changed = deepcopy(current)
                changed["dark"]["shift"][metric] = previous["dark"]["shift"][metric] + 1
                with self.assertRaises(AssertionError):
                    STUDY["check_finish"](changed, previous)

    def test_slow_gradient_does_not_count_as_bars(self):
        # A large smooth variation can have high peak-to-peak contrast
        # while carrying no energy at the repeating bar frequency.
        x = np.arange(64) + 0.5
        frame = np.zeros((480, 640, 3))
        frame[:, 536:600, :] = (100 + x + 0.01 * x * x)[:, None]
        np.testing.assert_allclose(STUDY["bar_signal"](frame), 0, atol=1e-9)
        frame[:, 536:600, :] += (8 * np.sin(np.pi * x / 8 + 0.15))[:, None]
        np.testing.assert_allclose(STUDY["bar_signal"](frame), 16, atol=1e-9)

    def test_edge_width_is_invariant_under_swapped_bands(self):
        ramp = np.clip((np.arange(560) - 70) / 100, 0, 1) * 150 + 20
        strips = np.broadcast_to(ramp[None, None, :, None], (5, 2, 560, 3))
        for pixels in (strips, 255 - strips):
            np.testing.assert_allclose(STUDY["edge_widths"](pixels), 80)

    def test_missing_blur_in_one_weight(self):
        img = self.group["normal"].copy()
        img[:192] = self.group["sharp"][:192]
        with self.assertRaises(AssertionError):
            STUDY["compare_live"](
                img, self.native["light"]["normal"], self.before["light"]["normal"]
            )

    def test_old_tint_on_one_swapped_row(self):
        img = self.group["shift"].copy()
        img[768:] = rgb(ARCHIVE / "before/light-shift.png")[768:]
        with self.assertRaises(AssertionError):
            STUDY["compare_live"](
                img, self.native["light"]["shift"], self.before["light"]["shift"]
            )

    def test_developer_override_cannot_use_reduced_palette(self):
        group = dict(self.group)
        group.update(
            {
                "developer": group["opaque"],
                "developer-shift": group["opaque-shift"],
                "developer-reset": group["normal"],
            }
        )
        with self.assertRaises(AssertionError):
            STUDY["WEB"]["increased"]("light", group)

    def test_high_contrast_ink_cannot_collapse_to_primary(self):
        shifted = self.group["contrast-shift"].copy()
        shifted[116:132, 420:444] = 0
        with self.assertRaises(AssertionError):
            STUDY["WEB"]["increased"](
                "light", {**self.group, "contrast-shift": shifted}
            )

    def test_one_level_difference_in_interior_breaks_restoration(self):
        changed = self.group["contrast"].copy()
        changed[96, 300, 1] -= 1
        with self.assertRaises(AssertionError):
            STUDY["WEB"]["increased"](
                "light", {**self.group, "contrast-return": changed}
            )


class ProtectedMaterial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.study = runpy.run_path(
            str(Path(__file__).with_name("verify-material-text.py"))
        )
        cls.reference = STUDY["references"]()["dark"]
        path = cls.study["root"] / "mac/dark"
        cls.group = {
            row["step"]: rgb(path / row["image"])
            for row in STUDY["read"](path / "states.json")
        }

    def test_color_balance_requires_both_improvements_and_unchanged_fallbacks(self):
        compare = self.study["compare_balance"]
        reference = self.reference
        ideal = {
            **self.group,
            "protected": reference["normal"],
            "protected-shift": reference["shift"],
        }
        compare(ideal, self.group, reference, True)
        for key in ("protected", "protected-shift"):
            with self.subTest(key=key), self.assertRaises(AssertionError):
                compare({**ideal, key: self.group[key]}, self.group, reference, True)
        for key in ("default", "contrast-protected", "opaque"):
            changed = ideal[key].copy()
            changed[50, 50, 1] = 255 - changed[50, 50, 1]
            with self.subTest(key=key), self.assertRaises(AssertionError):
                compare({**ideal, key: changed}, self.group, reference, True)

    def test_live_text_needs_both_ink_roles_on_a_changing_face(self):
        for fail in ("washed-out", "indistinguishable", "frozen"):
            group = dict(self.group)
            shifted = group["protected-shift"].copy()
            if fail == "frozen":
                shifted = group["protected"]
            else:
                # Change only the secondary swatch. Leave the material intact.
                y = STUDY["ROWS"][0]
                shifted[2 * (y + 10) : 2 * (y + 18), 420:448] = self.study["values"](
                    shifted
                )[0, int(fail == "indistinguishable")]
            group["protected-shift"] = shifted
            with self.subTest(fail=fail), self.assertRaises(AssertionError):
                self.study["check_pair"]("dark", group, self.reference, True)

    def test_protection_must_not_override_increased_contrast_or_survive_reset(self):
        for key in ("contrast-protected", "default", "protected-return"):
            group = {**self.group, key: self.group["protected-shift"]}
            with self.subTest(key=key), self.assertRaises(AssertionError):
                self.study["check_pair"]("dark", group, self.reference, True)


if __name__ == "__main__":
    unittest.main()
