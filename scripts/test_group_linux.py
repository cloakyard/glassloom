"""Regression cases for unfiltered Group hierarchy, state, bounds and painted focus."""
from copy import deepcopy
import json
from pathlib import Path
import runpy
import unittest

import numpy as np
from PIL import Image

study = runpy.run_path(str(Path(__file__).with_name("verify-group-linux.py")))


class LinuxGroup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root, group = study["ROOT"], study["GROUP"]
        data = json.loads((root / "linux/light/x11-1.json").read_bytes())
        cls.rows = {r["step"]: r for r in data["steps"]}
        cls.native = group["reference"](group["trace"](root / "swiftui.jsonl"))
        with Image.open(root / "linux/light/x11-1.png") as image:
            cls.frames = dict(zip(study["STEPS"], np.vsplit(np.asarray(image), len(cls.rows)), strict=True))

    def test_tree(self):
        for step, change in (
            ("empty", lambda tree: tree.insert(2, dict(role="group", children=1))),
            ("omit", lambda tree: tree[1].update(children=3)),
            ("reinsert", lambda tree: tree.append(tree.pop(3))),
            ("restored", lambda tree: tree[3].update(checked=False)),
            ("restored", lambda tree: tree[3].update(focused=True)),
            ("reverse", lambda tree: tree[4].update(rect=[104, 92, 16, 16])),
            ("normal", lambda tree: tree[2].update(actions=[])),
            ("first-on", lambda tree: tree[2].update(role="push button")),
        ):
            with self.subTest(step=step):
                idx = study["GROUP"]["FOCUS"][study["STEPS"].index(step)]
                row = deepcopy(self.rows[step])
                study["check_tree"](row, idx, self.native[step])
                change(row["tree"])
                with self.assertRaises(AssertionError):
                    study["check_tree"](row, idx, self.native[step])

    def test_frames(self):
        for step, wrong in (("start", "first-on"), ("next", "first-on"), ("omit", "outside"),
                            ("empty", "omit"), ("restored", "outside"), ("reverse", "normal")):
            with self.subTest(step=step):
                check = study["check_frame"]
                check(step, self.rows[step]["tree"][2:], self.frames[step], 1, "light")
                with self.assertRaises(AssertionError):
                    check(step, self.rows[step]["tree"][2:], self.frames[wrong], 1, "light")
        cropped = self.frames["start"].copy()
        cropped[:, :34] = [56, 143, 163]
        with self.assertRaises(AssertionError):
            check("start", self.rows["start"]["tree"][2:], cropped, 1, "light")
        with self.assertRaises(AssertionError):
            check("start", self.rows["start"]["tree"][2:], self.frames["start"], 1, "dark")
