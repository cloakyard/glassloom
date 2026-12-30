"""Check the adaptive Metal report and reject changes to the opt-out and tone probes."""
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest

import numpy as np

STUDY = runpy.run_path(str(Path(__file__).with_name("check-metal-luminance.py")))
ARCHIVE = STUDY["ROOT"] / "evidence/interaction/luminance/metal"


class AdaptiveLabels(unittest.TestCase):
    def test_both_appearances_and_all_sample_groups(self):
        standard, adaptive = [json.loads((ARCHIVE / name).read_text())
                              for name in ("contrast.json", "adaptive.json")]
        for report in (standard, adaptive):
            self.assertFalse(report["quick"])
            self.assertEqual(report["minimumRequired"], 4.5)
            self.assertEqual([row["info"]["appearance"] for row in report["runs"]], ["Light", "Dark"])
            for row in report["runs"]:
                self.assertGreaterEqual(row["fullyCoveredPixelsPerLabel"], 200)
                for group, count in dict(uniform=2660, mixed=1350, backed=340, opaque=620).items():
                    result = row["results"][group]
                    self.assertEqual(result["cases"], count)
                    self.assertGreaterEqual(result["minimum"], 4.5)
                    self.assertEqual(result["below"], 0)
                partial = row["results"]["leftHintOnly"]
                self.assertEqual(partial["cases"], 1350)
                # Incomplete backdrop hints may improve, but must not lose more cases.
                limit = 241 if "adaptive" in row else {"Light": 121, "Dark": 497}[row["info"]["appearance"]]
                self.assertGreaterEqual(partial["below"], 0)
                self.assertLessEqual(partial["below"], limit)
        for original, row in zip(standard["runs"], adaptive["runs"]):
            self.assertEqual(original["info"], row["info"])
            tone = row["adaptive"]
            self.assertEqual((tone["dark"], tone["light"], tone["opaque"]), (1480, 4220, 620))
            self.assertGreater(tone["changedInk"], 0)
            self.assertEqual(tone["optOutMatches"], 6320)
            self.assertEqual(tone["optOutPixels"], 6320 * 50 * 20 * row["info"]["scale"] ** 2)

    def test_opt_out_checks_every_pixel_including_final_batch(self):
        compare = STUDY["compare_pixels"]
        crops = np.zeros((65, 2, 3, 4), dtype=np.uint8)
        self.assertEqual(compare(crops, crops.copy()), 390)
        changed = crops.copy()
        changed[-1, -1, -1, 2] = 1
        with self.assertRaisesRegex(ValueError, 'row 64'):
            compare(crops, changed)

    def test_dark_light_split_and_opaque_decisions(self):
        info = {"appearance": "Dark"}
        old = dict(host=0, right=0xffffff, opaque=False, mixed=True, ink=[255, 0])
        row = dict(old, materialDark=False, ink=[0, 255])
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "Dark").mkdir()
            baseline = root / "Dark/frames.json"
            for changes, expected in [({}, False), (dict(mixed=False), True), (dict(opaque=True), None)]:
                baseline.write_text(json.dumps(dict(info=info, frames=[dict(old, **changes)])))
                probe = dict(row, **changes, materialDark=expected)
                compare = STUDY["compare_tones"]
                compare(info, [probe], root)
                for error in (dict(materialDark=not expected), dict(ink=[0, 0]), dict(host=0x808080)):
                    with self.subTest(error=error), self.assertRaises(ValueError):
                        compare(info, [dict(probe, **error)], root)


if __name__ == "__main__":
    unittest.main()
