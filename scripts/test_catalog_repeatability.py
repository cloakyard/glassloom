import hashlib
import tempfile
import unittest
from pathlib import Path

from PIL import Image, PngImagePlugin
import catalog_repeatability as catalog


class Repeatability(unittest.TestCase):
    def report(self):
        rows = {}
        for mode in catalog.MODES:
            for page in catalog.PAGES:
                rows[f'{mode}-{page}.png'] = dict(
                    page=page, appearance=mode, platform='iOS', os=catalog.OS, width=402, height=874,
                    scale=3, presented=page in catalog.PLAN['MODALS'] or page == 'inspector',
                    increaseContrast=False, reduceMotion=False, reduceTransparency=False)
        return dict(device='com.apple.CoreSimulator.SimDeviceType.iPhone-17',
                    runtime='com.apple.CoreSimulator.SimRuntime.iOS-27-3', input=catalog.INPUT,
                    failures={}, inventory=catalog.PLAN['inventory'](), pages=catalog.PAGES,
                    captures=rows)

    def test_rejects_partial_failed_or_mislabeled_runs(self):
        report = self.report()
        catalog.check(report, 'iPhone')
        self.assertEqual(len(catalog.PRIMARY), 24)
        self.assertRaises(ValueError, catalog.check, report, 'iPad')
        for key, value in [('page', 'art'), ('appearance', 'light'), ('platform', 'iPadOS'),
                           ('scale', 2), ('os', '27.2'), ('reduceMotion', True), ('presented', False)]:
            report = self.report()
            report['captures']['dark-sheet.png'][key] = value
            self.assertRaises(ValueError, catalog.check, report, 'iPhone')
        report = self.report()
        del report['captures']['light-groups.png']
        self.assertRaises(ValueError, catalog.check, report, 'iPhone')
        report = self.report()
        report['failures']['light-values.png'] = 'blank'
        self.assertRaises(ValueError, catalog.check, report, 'iPhone')

    def test_error_and_bounds_use_original_points(self):
        a = Image.new('RGB', (6, 4))
        b = a.copy()
        b.putpixel((5, 2), (8, 4, 2))
        b.putpixel((0, 0), (7, 0, 0))
        self.assertEqual(catalog.score(a, b, 24, 2, 28),
                         [round(21 / 72, 7), 2, 1, 8, [2, 29, 3, 30]])

    def test_unmodified_receipts_do_not_hide_swapped_images(self):
        light = Image.new('RGB', (32, 64), 'white')
        dark = Image.new('RGB', (32, 64), 'black')
        baseline = {'light-glass': light, 'dark-glass': dark}
        catalog.check_labels(baseline, baseline)
        with self.assertRaisesRegex(ValueError, 'Check labels'):
            catalog.check_labels(baseline, {'light-glass': dark, 'dark-glass': light})

    def test_status_home_and_clock_masks_and_bad_png(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'light-art.png'
            def read():
                return catalog.read(path, 'iPhone', 'art', hashlib.sha256())

            self.assertRaises(ValueError, read)
            Image.new('RGBA', (3, 3)).save(path)
            self.assertRaises(ValueError, read)
            png = PngImagePlugin.PngInfo()
            png.add(b'sRGB', b'\x00')
            image = Image.new('RGBA', (1206, 2622), 'black')
            image.save(path, pnginfo=png)
            self.assertRaises(ValueError, read)
            image.putpixel((60, 410), (255, 255, 255))
            image.save(path, pnginfo=png)
            original, n = read()
            self.assertEqual(n, (402 * (874 - 52 - 28) - 136 * 28) * 9)
            for point in [(25, 100), (420, 2600), (603, 1515)]:
                image.putpixel(point, (255, 255, 255))
            image.save(path, pnginfo=png)
            self.assertEqual(catalog.score(original, read()[0], n, 3, 52)[1], 0)
            image.putpixel((603, 1620), (255, 255, 255))
            image.save(path, pnginfo=png)
            self.assertEqual(catalog.score(original, read()[0], n, 3, 52)[1], 1)


if __name__ == '__main__':
    unittest.main()
