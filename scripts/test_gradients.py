"""Regression checks for gradient direction, alpha, sharp seams and stale images."""
from pathlib import Path
import runpy
import unittest

study = runpy.run_path(str(Path(__file__).with_name("verify-gradients.py")))
ROOT = study["REFERENCE"]


class GradientTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.native = study["inspect"](ROOT/"light/swiftui", 2, "light")
        cls.trial = study["inspect"](ROOT/"light/gpui", 2, "light", True)

    def test_wrong_direction_or_center_must_fail(self):
        for name in ("horizontal", "radial", "angular", "diagonal", "ring", "partial"):
            state = self.trial["shifted"].copy()
            tile = dict(study["tiles"](state))[name]
            tile[:] = tile[:, ::-1].copy()
            with self.subTest(name=name), self.assertRaises(AssertionError):
                study["compare"](self.native, dict(self.trial, shifted=state), 2)

    def test_deferred_draw_cannot_substitute_the_next_tile_in_both_frames(self):
        # A reused WebKit source canvas showed the radial tile where the
        # horizontal one belonged. Matching bookends alone would miss this.
        state = self.trial["standard"].copy()
        tiles = dict(study["tiles"](state))
        tiles["horizontal"][:] = tiles["radial"]
        trial = dict(self.trial, standard=state, restored=state.copy())
        with self.assertRaisesRegex(AssertionError, "standard.*horizontal"):
            study["compare"](self.native, trial, 2)

    def test_opacity_and_appearance_are_measured_separately(self):
        for key in ("blue", "adaptive", "coral"):
            state = self.trial["translucent"].copy()
            dict(study["tiles"](state))[key][:] = dict(study["tiles"](self.trial["standard"]))[key]
            with self.subTest(key=key), self.assertRaises(AssertionError):
                study["compare"](self.native, dict(self.trial, translucent=state), 2)

    def test_a_single_wrong_seam_pixel_at_2x_cannot_hide_in_a_mean(self):
        state = self.trial["standard"].copy()
        dict(study["tiles"](state))["angular"][111, 230] = 0
        with self.assertRaises(AssertionError):
            study["compare"](self.native, dict(self.trial, standard=state), 2)
