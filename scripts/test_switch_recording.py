"""A missing press cannot be graded using a frame from an adjacent phase."""
import unittest

import numpy as np

from switch_recording import Recording


class SwitchRecordingTests(unittest.TestCase):
    def setUp(self):
        # Isolate timeline sampling from the atlas decoder.
        self.run = Recording.__new__(Recording)
        self.run.folder = "dark/gpui"
        self.run.times = np.array([3534.2, 4225.1])
        self.run.frames = ["prior", "later"]
        self.run.events = {"press-again": dict(ms=3545.8, end=4101.1)}

    def test_gap_cannot_stand_in_for_a_new_lift(self):
        with self.assertRaisesRegex(ValueError, "dark/gpui.*press-again.*3534.2 and 4225.1"):
            self.run.stop("press-again", require_update=True)

    def test_idle_hold_can_reuse_a_previous_frame_but_never_a_future_one(self):
        self.run.events["short"] = dict(ms=3545.8, end=4101.1)
        self.assertEqual(self.run.stop("short"), "prior")
        self.run.events["off"] = dict(ms=0, end=200)
        with self.assertRaisesRegex(ValueError, "off"):
            self.run.stop("off")

    def test_boundary_samples_count_and_the_latest_wins(self):
        self.run.times[:] = [3545.8, 4101.1]
        self.assertEqual(self.run.stop("press-again", require_update=True), "later")
        self.run.times[1] += .1
        self.assertEqual(self.run.stop("press-again", require_update=True), "prior")


if __name__ == "__main__":
    unittest.main()
