"""Reject stale previews, missing controls and incomplete cancellation in a desktop replay."""
from pathlib import Path
import runpy
import unittest

import numpy as np
from PIL import Image

study = runpy.run_path(str(Path(__file__).with_name("verify-postcard-preview.py")))
WIN = study["ARCHIVE"] / "windows/postcard"


class TestPreview(unittest.TestCase):
    def setUp(self):
        self.data = study["read"](WIN / "session.json")

    def reject(self):
        with self.assertRaises(AssertionError):
            study["check_session"](self.data, "windows", "postcard")

    def test_no_return_focus(self):
        self.data["states"][2]["peers"][0]["focused"] = False
        self.reject()

    def test_replacement_window(self):
        self.data["states"][3]["status"]["window"] += 1
        self.reject()

    def test_spurious_handoff(self):
        self.data["actions"][2][1] = "HandedOff"
        self.reject()

    def test_offscreen_choose(self):
        self.data["states"][1]["peers"][-1]["bounds"][0] = 620
        self.reject()

    def test_stale_artwork(self):
        refs = {"iPad": study["reference"]("iPad", "light")}
        tiles = {k: np.array(Image.open(WIN / f"{k}.png"), dtype=np.int16)[333:401, 24:92]
                 for k in study["KINDS"]}
        study["compare"](tiles, 1, refs)
        for target, stale in (("text", "url"), ("url", "text"), ("icon", "image"), ("image", "icon")):
            with self.subTest(target=target), self.assertRaises(AssertionError):
                study["compare"]({**tiles, target: tiles[stale]}, 1, refs)


if __name__ == "__main__":
    unittest.main()
