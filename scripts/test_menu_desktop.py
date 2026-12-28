"""Negative controls for the cross-desktop menu replay."""
from copy import deepcopy
from pathlib import Path
import runpy
import unittest

import numpy as np

study = runpy.run_path(str(Path(__file__).with_name("verify-menu-desktop.py")))


class MenuDesktop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.expected = study["read"](study["ROOT"]/"windows/light/results.json")["results"]
        folder = study["RECORDED"]/"light"
        cls.rows = study["read"](folder/"x11-1.json")["steps"]
        hashes = dict.fromkeys(r["rgb"] for r in cls.rows.values())
        atlas = study["TREE"]["read"](folder/"x11-1.png")
        cls.tiles = dict(zip(hashes, np.vsplit(atlas, len(hashes)), strict=True))

    def test_accessibility_and_action_rejections(self):
        for stage, edit in (
            ("disabled-click", lambda r: r.update(status="Currents / 3")),
            ("disabled-hover", lambda r: r["controls"][3].update(actions=["click"])),
            ("skip", lambda r: r["controls"][4].update(focused=False)),
            ("release", lambda r: r["controls"][0].update(focused=False)),
            ("drop-outside", lambda r: r["controls"].pop()),
            ("client-choose", lambda r: r.update(status="Depth contours / 7")),
        ):
            with self.subTest(stage=stage):
                before = self.rows[stage]
                check = study["check_tree"]
                check(stage, before, self.expected[stage])
                after = deepcopy(before)
                edit(after)
                with self.assertRaises(AssertionError):
                    check(stage, after, self.expected[stage])

    def test_stuck_pixels(self):
        def image(stage):
            return self.tiles[self.rows[stage]["rgb"]].astype(float)
        for stage, wrong in (("drag", "hold"), ("leave", "drag"), ("finish", "leave"),
                             ("skip", "last"), ("opened", "rest")):
            with self.subTest(stage=stage):
                check = study["check_frame"]
                args = image("rest"), self.expected[stage], stage != "finish"
                check(stage, image(stage), *args)
                with self.assertRaises(AssertionError):
                    check(stage, image(wrong), *args)
