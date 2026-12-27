"""Guard the association between state images, launches and repeated inputs."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, PngImagePlugin
import catalog_states as states


class StateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        models = patch.dict(states.pages.DEVICES, iPhone=('iPhone-17', 'iOS', 40, 90, 1, 10, 0))
        models.start()
        self.addCleanup(models.stop)
        self.name = 'testPanels Expanded.png'

    def run_folder(self, name, *, filename=None, status='Passed', blank=False, locale=None):
        folder = self.root / name
        (folder / 'light').mkdir(parents=True)
        page, targets = states.pages.PLAN['TESTS']['testPanels']
        receipt = dict(platform='iOS', os=states.pages.OS, width=40, height=90, scale=1,
                       appearance='light', page=page, increaseContrast=False, reduceMotion=False,
                       reduceTransparency=False)
        mode = dict(tests={'testPanels': status}, conditions={'testPanels': receipt})
        report = dict(device='com.apple.CoreSimulator.SimDeviceType.iPhone-17',
                      input='XCTest simulated touch and typing', modes={'light': mode},
                      simulatorLocale=locale, plan={'testPanels': dict(page=page, targets=targets)})
        (folder / 'interactions.json').write_text(json.dumps(report))
        filename = filename or self.name
        (folder / 'screenshots.json').write_text(json.dumps(dict(light=[filename], dark=[])))
        image = Image.new('RGB', (40, 90))
        image.paste('white', (0, 0, 40, 10))
        if not blank:
            image.paste('white', (10, 35, 20, 55))
        metadata = PngImagePlugin.PngInfo()
        metadata.add(b'sRGB', bytes([0]))
        image.save(folder / 'light' / filename, pnginfo=metadata)
        return folder

    def test_only_like_states_compare_and_blank_repeats_are_visible(self):
        base = self.run_folder('original')
        repeats = [self.run_folder('matched'), self.run_folder('blank', blank=True),
                   self.run_folder('other', filename='testPanels Closed.png')]
        a, b, c = states.compare('iPhone', base, repeats)['attempts']
        self.assertEqual(a['compared'][0]['difference'], [0, 0, 0, 0, None])
        self.assertEqual(b['unscoredLowContrast'], [('light', self.name)])
        self.assertFalse(b['compared'])
        self.assertEqual(c['withoutBaseline'], [['light', 'testPanels Closed.png']])
        self.assertFalse(c['compared'])
        result = states.compare('iPhone', repeats[1], [base])
        self.assertEqual(result['originalLowContrast'], [('light', self.name)])
        self.assertFalse(result['attempts'][0]['compared'])

    def test_reject_failed_cases_duplicate_directories_and_mixed_locales(self):
        base = self.run_folder('original')
        for retry in (base, self.run_folder('failed', status='Failed'),
                      self.run_folder('override', locale='en_US')):
            with self.assertRaises(ValueError):
                states.compare('iPhone', base, [retry])
