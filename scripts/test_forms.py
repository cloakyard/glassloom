"""The form comparison must catch changes hidden by a plausible overall frame."""
import copy
import runpy
import unittest
from pathlib import Path
from unittest.mock import patch

study = runpy.run_path(str(Path(__file__).with_name("verify-forms.py")))
ROOT = study["REFERENCE"]/"light"


class FormTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ref = study["inspect"](ROOT/"swiftui", 2, "light")

    def test_one_row_cannot_shift_columns(self):
        trial = copy.deepcopy(self.ref)
        trial["states"]["compact"]["tiles"]["second"][0] += 1
        with self.assertRaises(AssertionError):
            study["compare"](self.ref, trial)

    def test_group_padding_must_apply_to_each_child(self):
        trial = copy.deepcopy(self.ref)
        edges = trial["states"]["wide"]["tiles"]["group-b"]
        edges[0] -= 4
        edges[2] -= 4
        with self.assertRaises(AssertionError):
            study["compare"](self.ref, trial)

    def test_nested_box_cannot_use_flat_background(self):
        image = study["read"](ROOT/"swiftui/wide.png", 2)
        image[106:162, 400] = image[98, 400]
        with self.assertRaises(AssertionError):
            study["geometry"](image, 2, "light")

    def test_a_callback_without_a_visible_switch_change_fails(self):
        inspect = study["inspect"]
        def frozen(path, scale, metal=False):
            if path.name == "silent.png":
                path = path.with_name("settings.png")
            return study["read"](path, scale, metal)

        with patch.dict(inspect.__globals__, read=frozen):
            with self.assertRaisesRegex(AssertionError, "silent"):
                inspect(ROOT/"gpui", 2, "light", True)

    def test_mirroring_reverses_the_standalone_pair(self):
        wide = self.ref["states"]["wide"]["tiles"]
        mirror = self.ref["states"]["mirrored"]["tiles"]
        for name in ("label", "value"):
            self.assertEqual(wide[name][0], 520-mirror[name][2])
            self.assertEqual(wide[name][2], 520-mirror[name][0])
