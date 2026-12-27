"""Exercise the recorded iPad drag clock and reject inconsistent replays."""
import contextlib
import io
import json
from pathlib import Path
import runpy
import unittest

import numpy as np
from PIL import Image

clock = runpy.run_path(str(Path(__file__).with_name("check-search-drag-clock.py")))


class DragClockTests(unittest.TestCase):
    def setUp(self):
        directory = clock["DEFAULT"] / "one"
        self.take = json.loads((directory / "gestures.json").read_text())["takes"][0]
        self.events = json.loads((directory / "receipts.json").read_text())[0]
        self.replay = json.loads((directory / "replay.json").read_text())[0]
        self.pts = np.array(self.take["pts600"])
        self.bits = np.array(Image.open(directory / "timing.png")).reshape(-1, 3, 12)[:len(self.pts)]

    def times(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return clock["clock"](self.bits, self.replay["contacts"], self.pts)

    def test_independent_of_movie_time_origin(self):
        self.pts += 600
        times = self.times()
        self.assertEqual(times[times > 0].tolist(), [row[1] for row in self.replay["frames"]])

    def test_cancelled_instead_of_ended(self):
        self.events[-1][-1] = 4
        with self.assertRaisesRegex(ValueError, "ended receipts"):
            clock["contacts_for"](self.events, self.take)

    def test_wrong_pause_at_places(self):
        self.take["ms"][2] -= 100
        with self.assertRaisesRegex(ValueError, "dwell"):
            clock["contacts_for"](self.events, self.take)

    def test_count_and_receipt_disagree(self):
        self.replay["contacts"][1][0] -= 100
        with self.assertRaisesRegex(ValueError, "disagrees"):
            self.times()

    def test_ambiguous_bit(self):
        self.bits[-1, 0, 0] = 128
        with self.assertRaisesRegex(ValueError, "Indeterminate"):
            self.times()

    def test_media_clock_drift(self):
        self.pts += (self.pts - self.pts[0]) // 10
        with self.assertRaisesRegex(ValueError, "residual"):
            self.times()


if __name__ == "__main__":
    unittest.main()
