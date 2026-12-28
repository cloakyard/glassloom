"""Damaged static text runs must fail independently of the browser or GPU."""
from copy import deepcopy
import csv
from pathlib import Path
import runpy
import unittest

import numpy as np

study = runpy.run_path(str(Path(__file__).with_name("verify-text-parity.py")))
root = study["PROOF"]


class TextParity(unittest.TestCase):
    def test_widths(self):
        with (root / "widths.csv").open() as f:
            rows = list(csv.DictReader(f))
        study["widths"](rows)
        for field, value in (("width", "226.5"), ("same_face", "true"), ("runs", "2")):
            with self.subTest(field=field):
                changed = deepcopy(rows)
                changed[-1][field] = value
                with self.assertRaises(AssertionError):
                    study["widths"](changed)

    def test_semantics(self):
        row = study["read"](root / "linux/light/x11-1.json")["states"][0]
        labels = ["Selected: Lake", "4 places"]
        check = study["accessible"]
        check(row, labels, "linux")
        for edit in (
            lambda r: r.update(focusedRole="label"),
            lambda r: r["readback"].update(lines=labels[::-1]),
            lambda r: next(n for n in r["text"] if labels[0] in n["names"]).update(rect=[214, 76, 42, 24]),
        ):
            changed = deepcopy(row)
            edit(changed)
            with self.assertRaises(AssertionError):
                check(changed, labels, "linux")

    def test_browser(self):
        report = study["read"](root / "web/firefox/light/events.json")
        check = study["browser"]
        check(report, "firefox", "light")
        for edit in (
            lambda r: r["narrow"].update(lines=r["wide"]["lines"]),
            lambda r: r["truncated"].update(ellipsis=False),
            lambda r: r["large"].update(overflow=True),
            lambda r: r.update(selected="The first…"),
            lambda r: r.update(styles=["400", "normal"]),
        ):
            changed = deepcopy(report)
            edit(changed["excerpt"])
            with self.assertRaises(AssertionError):
                check(changed, "firefox", "light")

    def test_pixels(self):
        frame = study["image"](root / "web/chromium/light/next.png", 2, cropped=True)
        study["measure"](frame, 2, "light")
        erased = frame.copy()
        erased[56:] = frame[0, 0]
        faint = np.maximum(frame, 160)
        joined = frame.copy()
        joined[:, 40] = 0
        for damaged in (erased, faint, joined):
            with self.assertRaises(AssertionError):
                study["measure"](damaged, 2, "light")
