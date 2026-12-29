"""Negative controls for the shape and page-scroll replay."""
import json
from pathlib import Path
import runpy
import unittest

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
GRADE = runpy.run_path(str(HERE/'verify.py'))


class ScrollTests(unittest.TestCase):
    def test_host_delays(self):
        for name in ('free-light-2', 'free-dark-1'):
            trace = json.loads((HERE/'rejected'/f'{name}.json').read_text())
            with self.assertRaisesRegex(AssertionError, 'Reversal'):
                GRADE['check_scroll'](trace['pan']['frames'], trace['home'], 381, True)

    def test_one_callback_is_not_a_sweep(self):
        trace = json.loads((HERE/'rejected'/'short-wheel.json').read_text())
        with self.assertRaisesRegex(AssertionError, 'Short scroll'):
            GRADE['check_scroll'](trace['wheel'], trace['home'], 381)

    def test_crop_misalignment(self):
        # At 1×, a one-pixel vertical offset is visible on the shallow lens.
        with Image.open(HERE/'rejected'/'fractional.png') as image:
            tile = np.asarray(image.convert('RGB')).repeat(2, 0).repeat(2, 1)
        with Image.open(HERE/'swiftui-2.png') as native:
            target = np.split(np.asarray(native.convert('L')) > 127, 9)[7]
        face = GRADE['study']['glass_mask'](tile, 92, 'dark', 7, 'default')
        with self.assertRaisesRegex(AssertionError, 'Low overlap'):
            GRADE['overlap'](target, face)


if __name__ == '__main__':
    unittest.main()
