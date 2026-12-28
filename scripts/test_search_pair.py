"""Exercise the paired iPad Search checks without an SDK or simulator."""
import copy
import json
from pathlib import Path
import runpy
import unittest

import numpy as np

study = runpy.run_path(str(Path(__file__).with_name("check-search-pair.py")))
default = Path(__file__).resolve().parents[1] / "evidence/interaction/convergence/search-web/tablet/drag/presented"


class SearchPairTests(unittest.TestCase):
    def setUp(self):
        self.ms = np.arange(-40, 721, 20)
        self.frames = np.full((len(self.ms), 60, 590), 60, dtype=np.uint8)
        self.frames[self.ms >= 20, 15:30, 31:55] = 190
        self.frames[self.ms >= 60, 6:46, 45:150] = 195
        self.frames[self.ms >= 260, 6:46, 45:150] = 165
        self.frames[self.ms < 160, 15:45, 543:573] = 171

    def score(self):
        return study["score"](self.ms, self.frames, 100)

    def test_distinct_feedback_and_lift_clocks(self):
        self.assertEqual(self.score(), dict(firstMs=20, broadMs=60, settledMs=160,
                                            capGoneMs=60, crossingFrames=0, peakGapPixels=0))

    def test_ghost_between_the_rail_and_search(self):
        self.frames[self.ms == 180, 14:46, 412:448] = 187
        self.assertEqual(self.score()["crossingFrames"], 1)
        self.assertEqual(self.score()["peakGapPixels"], 32*36)

    def test_missing_cap(self):
        self.frames[:, :, 530:] = 60
        with self.assertRaises(ValueError):
            self.score()

    def test_last_frame_flicker(self):
        self.frames[-2, 5:30, :80] = 200
        with self.assertRaises(ValueError):
            self.score()

    def test_archived_frames_and_page_paths(self):
        for phase in ("before", "after"):
            data = json.loads((default / phase / "results.json").read_bytes())
            for name in study["sessions"]:
                takes = data[name]["takes"]
                self.assertEqual(len(takes), 2)
                for row in takes:
                    self.assertGreater(row["firstMs"], 0)
                    self.assertGreaterEqual(row["broadMs"], row["firstMs"])
                    self.assertGreater(row["settledMs"], 0)
                    web = name.startswith("Web")
                    self.assertEqual(row["crossingFrames"] > 0, web and phase == "before")
                    if not web:
                        continue
                    page = row["page"]
                    last = [[0, 0, 0, page["events"][-1][1]-page["events"][0][1]]]
                    study["check_page"](page, last)
                    for broken in (dict(live=False), dict(stage="selected"), dict(selected="guide")):
                        with self.assertRaises(ValueError):
                            study["check_page"]({**page, **broken}, last)
                    changed = copy.deepcopy(page)
                    changed["events"][1][5] = "route"
                    with self.assertRaises(ValueError):
                        study["check_page"](changed, last)
