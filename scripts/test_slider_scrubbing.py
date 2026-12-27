"""Check the portable slider replay inputs without Rust or a simulator."""
import json
from pathlib import Path
import runpy
import unittest


replay = runpy.run_path(str(Path(__file__).with_name("compare-slider-scrubbing.py")))
handoff = replay["ROOT"] / "evidence/macos/inspection/handoff/traces.json"


def requests(doc):
    return [line for _, _, line in replay["inputs"](doc)]


class SliderScrubbingTests(unittest.TestCase):
    def test_full_studies_and_both_legacy_archives(self):
        for path in (*replay["DEFAULTS"].values(), handoff):
            with self.subTest(path=path):
                raw = replay["RELEASE"]["archive"](path) if path.is_dir() else path.read_bytes()
                self.assertEqual(len(requests(json.loads(raw))), 16)

    def test_wrong_device_or_viewport(self):
        for field, value in (("platform", "iPadOS"), ("device", "iPhone0,0"),
                             ("os", "Version 26.5"), ("height", 300), ("width", float("nan")),
                             ("scale", 0), ("increaseContrast", True), ("reduceTransparency", True)):
            with self.subTest(field=field):
                doc = json.loads(replay["DEFAULTS"]["study"].read_bytes())
                doc["runs"][0]["conditions"][field] = value
                with self.assertRaises(ValueError):
                    requests(doc)

    def test_horizontal_contact_outside_slider(self):
        for path in (handoff, replay["DEFAULTS"]["validation"]):
            with self.subTest(path=path):
                doc = json.loads(path.read_bytes())
                for point in doc["runs"][0]["strokes"][0]["contacts"]:
                    point[3] = 0
                with self.assertRaisesRegex(ValueError, "horizontal drag"):
                    requests(doc)

    def test_reordered_or_partial_dispatch_data(self):
        for case in ("order", "missing move", "packet", "callback", "summary", "coalesced"):
            with self.subTest(case=case):
                doc = json.loads(handoff.read_bytes())
                strokes = doc["runs"][0]["strokes"]
                if case == "order":
                    strokes.reverse()
                elif case == "missing move":
                    strokes[0]["contacts"].pop(1)
                elif case == "packet":
                    strokes[0]["beforeDispatch"][1][3] += 1
                elif case == "callback":
                    strokes[0]["frames"].pop()
                elif case == "summary":
                    doc["summary"]["delivered"] -= 1
                else:
                    point = next(p for run in doc["runs"] for s in run["strokes"] for p in s["coalesced"])
                    point[3] = 0
                with self.assertRaises(ValueError):
                    requests(doc)

    def test_observed_positions_are_excluded_from_rust_requests(self):
        doc = json.loads(replay["DEFAULTS"]["study"].read_bytes())
        expected = requests(doc)
        for run in doc["runs"]:
            for stroke in run["strokes"]:
                for point in stroke["contacts"][1:]:
                    point[4] = .11
                stroke["after100"][1] = .37
        self.assertEqual(requests(doc), expected)


if __name__ == "__main__":
    unittest.main()
