"""Require each quick contact to lift before the menu hold deadline."""

import contextlib
import io
import json
import runpy
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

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


class AppKitFling(unittest.TestCase):
    RELEASE = "pan release 0.032s fling=true active=true"
    PAUSE = "pan suspended 267482000 ns"
    SHORT = ["Clip 07", "Clip 08", "Clip 09", "Clip 10"]
    END = ["Clip 17", "Clip 18", "Clip 19", "Clip 20"]

    def frame(self, clips):
        return "ax " + json.dumps({
            "Clips": dict(height=44, width=201, role="AXOutline", selected=[], visible=clips),
            "Stations": dict(height=44, role="AXOutline", selected=[],
                             visible=["Station 01", "Station 02", "Station 03", "Station 04"]),
        })

    def replay(self, first, second=None):
        state = REPLAY["rows_touch"].State(stations_open=True, clips_open=True)
        plan = [(("initial",), state), (("fling", 340, 240, -80), REPLAY["rows_touch"].State(
            stations_open=True, clips_open=True, coast="bottom"))]
        with TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
            path = Path(folder) / "rows.log"
            attempts = iter([first] if second is None else [first, second])

            def capture():
                path.write_text("\n".join([
                    self.frame(["Clip 01", "Clip 02", "Clip 03", "Clip 04"]), "sample 0",
                    *next(attempts), "replay complete",
                ]))

            result = REPLAY["run_study"]("rows", plan, path, capture, measure=True)
            if second is not None:
                self.assertIn(self.PAUSE, path.with_suffix(".suspended.log").read_text())
            self.assertEqual(result[-1]["accessibility"]["Clips"]["visible"], self.END)

    def test_fresh_study_required_after_suspension(self):
        paused = [self.RELEASE, self.PAUSE, self.frame(self.SHORT)]
        self.replay(paused, [self.RELEASE, self.frame(self.END)])
        with self.assertRaises(ValueError):
            self.replay(paused, paused)
        with self.assertRaises(ValueError):
            self.replay(paused, [self.RELEASE, self.frame(self.SHORT)])

    def test_only_measured_suspension_during_this_fling_qualifies(self):
        for trace in [
            [self.RELEASE], [self.PAUSE], [self.PAUSE, self.RELEASE],
            [self.RELEASE, "pan suspended 150000000 ns"],
            [self.RELEASE, "pan interrupted, coasting=true", self.PAUSE],
            [self.RELEASE.replace("active=true", "active=false"), self.PAUSE],
        ]:
            with self.subTest(trace=trace), self.assertRaises(ValueError):
                self.replay([*trace, self.frame(self.SHORT)])
        with self.assertRaises(ValueError):
            self.replay([self.RELEASE, self.frame(self.SHORT), self.PAUSE])

    def test_other_errors_are_fatal_even_during_suspension(self):
        for failure in [
            self.frame(list(reversed(self.SHORT))),
            self.frame(self.SHORT[:-1]),
            self.frame(self.SHORT).replace("201", "190"),
            self.frame(self.SHORT).replace("Station 02", "Station 05"),
            self.frame(self.SHORT).replace("AXOutline", "AXButton"),
        ]:
            with self.subTest(failure=failure), self.assertRaises(ValueError):
                self.replay([self.RELEASE, self.PAUSE, failure])


if __name__ == "__main__":
    unittest.main()
