"""Require each quick contact to lift before the menu hold deadline."""

import contextlib
import io
from pathlib import Path
import runpy
import unittest

REPLAY = runpy.run_path(str(Path(__file__).with_name("compare-touch-appkit")))
VERIFY = REPLAY["verify_tap_times"]


class AppKitTaps(unittest.TestCase):
    ACTIONS = [
        ("down", 1, 1), ("up", 1, 1),
        ("down", 1, 1), ("move", 9, 1), ("up", 9, 1),
        ("down", 1, 1), ("move", 9, 2), ("up", 9, 2),
        ("down", 1, 1), ("hold", 1, 1), ("up", 1, 1),
        ("down", 1, 1, 2), ("up", 1, 1, 2),
        ("down", 1, 1), ("move", 1, 2), ("cancel", 1, 2),
    ]
    STILL = "stationary tap 0 duration 0.123 ms"
    DRIFT = "drifting tap 2 duration 499.999 ms"

    def test_hold_straddles_deadline(self):
        check = REPLAY["verify_hold_times"]
        start = "hold 8 down 1.024 ms"
        end = "hold 8 held 602.156 ms"
        check("rows", self.ACTIONS, [start, "sample 9", end])
        for lines in ([start], [end, start], [start, start, end],
                      [start.replace("1.024", "500"), end],
                      [start, end.replace("602.156", "499.999")],
                      [start, end.replace("602.156", "inf")],
                      [start, end.replace("8 held", "9 held")]):
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                check("rows", self.ACTIONS, lines)

    def test_expected_contacts(self):
        with contextlib.redirect_stdout(io.StringIO()):
            VERIFY("rows", self.ACTIONS, [self.STILL, "sample 2", self.DRIFT])

    def test_bad_trace(self):
        for lines in (
            [self.STILL],
            [self.DRIFT],
            [self.DRIFT, self.STILL],
            [self.STILL, self.DRIFT, self.DRIFT],
            [self.STILL, self.DRIFT.replace("drifting", "stationary")],
            [self.STILL, self.DRIFT.replace("499.999", "500.000")],
            [self.STILL.replace("0.123", "nan"), self.DRIFT],
            [self.STILL.replace("ms", "s"), self.DRIFT],
        ):
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                VERIFY("rows", self.ACTIONS, lines)


if __name__ == "__main__":
    unittest.main()
