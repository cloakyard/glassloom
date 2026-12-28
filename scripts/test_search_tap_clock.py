"""Guard the clocks, frame alignment and signed errors of the tablet Search study."""
import contextlib
import io
import json
from pathlib import Path
import runpy
import shutil
import tempfile
import unittest

compare = runpy.run_path(str(Path(__file__).with_name("compare-search-tap-clock.py")))
clock = compare["capture"]


def read(path):
    return json.loads(path.read_text())


class TapClockTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.one = shutil.copytree(clock["DEFAULT"] / "one", self.root / "one")
        self.reference = read(self.one / "replay.json")[0]
        self.report = read(compare["DEFAULT"] / "new-hardware.json")
        self.runs = self.report["browsers"][0]["runs"]

    def reject(self, name, records, message):
        (self.one / name).write_text(json.dumps(records))
        with self.assertRaisesRegex(ValueError, message), contextlib.redirect_stdout(io.StringIO()):
            clock["check"](self.one)

    def test_missing_touch_or_movement(self):
        for column, value in [(4, 4), (1, 305), (2, 55)]:
            events = read(clock["DEFAULT"] / "one" / "receipts.json")
            events[0][1][column] = value
            self.reject("receipts.json", events, "stationary")

    def test_receipts_out_of_order(self):
        events = read(self.one / "receipts.json")
        events[0], events[1] = events[1], events[0]
        self.reject("receipts.json", events, "Reordered")

    def test_wrong_touch_duration(self):
        events = read(self.one / "receipts.json")
        events[0][1][3] += .1
        self.reject("receipts.json", events, "UITouch")

    def test_moved_clock_sample(self):
        windows = read(self.one / "targets.json")
        windows[0][1] += 1
        self.reject("targets.json", windows, "timestamps disagree")

    def test_missing_pose(self):
        replay = read(self.one / "replay.json")
        replay[1]["frames"].pop(2)
        self.reject("replay.json", replay, "Replay differs")

    def test_held_out_recording_must_be_distinct(self):
        shutil.copytree(self.one, self.root / "two")
        with self.assertRaisesRegex(ValueError, "different movies"), contextlib.redirect_stdout(io.StringIO()):
            clock["check_sessions"](self.root)

    def test_shifted_contact(self):
        self.runs[1]["lift"] += 10
        with self.assertRaisesRegex(ValueError, "release"):
            compare["pairs"](self.runs[1], self.reference, False)

    def test_stale_or_nonfinite_peak(self):
        for value in (0, float("nan")):
            self.runs[0]["first100"]["center"]["max"] = value
            with self.assertRaisesRegex(ValueError, "first100 center max"):
                compare["pairs"](self.runs[0], self.reference, False)

    def test_missing_or_nonfinite_web_time(self):
        samples = self.runs[1]["samples"]
        samples[1][0] = float("nan")
        for _ in range(2):
            with self.assertRaisesRegex(ValueError, "Web sample times"):
                compare["pairs"](self.runs[1], self.reference, False)
            del samples[1]

    def test_adapter_mixup(self):
        with self.assertRaisesRegex(ValueError, "Metal WebGL"):
            compare["grade"](self.report, {("one", 1, "visual"): self.reference}, "webgl")


if __name__ == "__main__":
    unittest.main()
