from pathlib import Path
import runpy
import unittest

import numpy as np

reader = runpy.run_path(str(Path(__file__).with_name("measure-button-press.py")))


def face(scale, span, offset=0):
    row = np.full((320*scale, 3), [57, 143, 164])
    x = (160-span//2+offset)*scale
    row[x:x+span*scale] = [146, 236, 255]
    row[150*scale:170*scale] = 0
    return row.astype(np.uint8)


class ButtonPressTests(unittest.TestCase):
    def test_two_shoulders_exclude_the_label(self):
        for scale in (2, 3):
            for span in (62, 78, 120, 136, 220, 236):
                self.assertEqual(reader["width"](face(scale, span), scale), span)
            for row in (face(scale, 120, 20), face(scale, 318), np.zeros((320*scale, 3))):
                with self.assertRaises(ValueError):
                    reader["width"](row, scale)

    def test_repeated_and_missing_frames_keep_their_own_clocks(self):
        rows = [face(2, w) for w in (62, 66, 66, 78)]
        clock = [{"elapsed": ms/1000} for ms in (17, 33, 50, 67)]
        self.assertEqual(reader["readings"](rows, 2, [-1, 1, 1, 3], clock), [[33, 66], [67, 78]])
        for bad in ([0, 1, 2, 4], [0, 1, 3, 2]):
            with self.assertRaises(ValueError):
                reader["readings"](rows, 2, bad, clock)
