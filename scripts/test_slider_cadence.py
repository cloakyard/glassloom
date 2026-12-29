"""Exercise the recorded slider clocks and replay checks without Xcode or Rust."""
import gzip
import json
from pathlib import Path
import runpy
import unittest


cadence = runpy.run_path(str(Path(__file__).with_name("compare-slider-cadence.py")))
scrubbing = runpy.run_path(str(Path(__file__).with_name("compare-slider-scrubbing.py")))
response = runpy.run_path(str(Path(__file__).with_name("compare-slider-response.py")))
fixture = cadence["FIXTURE"]


def recordings():
    return json.loads(gzip.decompress((fixture / "traces.json.gz").read_bytes()))


class SliderCadenceTests(unittest.TestCase):
    def test_saved_observations_and_all_four_replays(self):
        docs = recordings()
        expected = json.loads((fixture / "observations.json").read_bytes())
        self.assertEqual(cadence["summarize"](docs), expected)
        for doc in docs:
            self.assertEqual(len(list(scrubbing["inputs"](doc))), 16)

    def test_return_uses_host_time_and_actual_probe_origin(self):
        # Lift at host time 100, polling origin at 102. The setter at 202
        # counts toward the nominal probe, while the actual poll sees 206.
        stroke = dict(
            name="slider-return", releaseStartMs=102,
            contacts=[[0, 4, 200, 0, .75, False], [25, 32, 170, 0, .75, True],
                      [75, 83, 134, 0, .625, True], [90, 100, 134, 0, .5, True]],
            beforeDispatch=[[2, .75, False, 1], [30, .75, False, 1],
                            [80, .625, True, 1], [98, .5, True, 1]],
            writes=[[40, .75, True], [45, .625, True], [87, .5, True],
                    [130, .4375, True], [180, .375, True], [202, .40625, True],
                    [206, .4375, True], [427, .5, True], [449, .5, False]],
            frames=[[95, .5, True], [110, .5, True], [146, .4375, True], [201, .375, True]],
            settlingFrames=[[650, .5, False]], after100=[105, .4375, True],
            after600=[600, .5, False], editingEndWindowMs=[340, 355])
        self.assertEqual(cadence["measurements"](stroke), dict(
            firstMoveToPickupMs=13, finalMoveToNextWriteMs=4, finalMoveToUpMs=15,
            upToFirstWriteMs=30, upToFirstCallbackChangeMs=46, writeToCallbackMs=16,
            upToPeakMs=80, peakPt=31.5, landingPt=0, upToLastWriteMs=327,
            upToEditEndMs=349, probeMs=105, probeSlipPt=7.875))

    def test_partial_or_inconsistent_study(self):
        docs = recordings()
        with self.assertRaisesRegex(ValueError, "four trials"):
            cadence["summarize"](docs[:-1])
        docs[1]["summary"]["callbacks"] -= 1
        with self.assertRaisesRegex(ValueError, "handoff summary"):
            cadence["summarize"](docs)

    def test_read_holds_last_setter_until_next_write(self):
        stroke = dict(contacts=[[75, 100]], releaseStartMs=102,
                      writes=[[95, .5, True], [145, .375, True], [410, .25, False]],
                      frames=[[99, .5, True], [104, .5, True], [387, .375, True]],
                      settlingFrames=[[410, .25, False]], after100=[293, .375, True],
                      after600=[600, .25, False])
        self.assertEqual(list(response["observations"](stroke)), [
            ("writes", 45, 45, .375), ("writes", 310, 310, .25),
            ("callbacks", 4, 0, .5), ("callbacks", 287, 45, .375),
            ("callbacks", 310, 310, .25), ("after100", 295, 45, .375),
            ("after600", 602, 310, .25)])
        for changes in (dict(frames=[[109, .375, True]]), dict(settlingFrames=[[410, .25, True]]),
                        dict(after100=[309, .375, True]), dict(after600=[600, .5, False]),
                        dict(writes=stroke["writes"][::-1]), dict(writes=stroke["writes"][1:])):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                list(response["observations"]({**stroke, **changes}))

    def test_inconsistent_timestamps_or_bindings(self):
        for case in ("early", "late", "lift", "bracket", "coverage", "order"):
            with self.subTest(case=case):
                stroke = recordings()[0]["runs"][0]["strokes"][0]
                if case == "early":
                    stroke["after100"][1] = 0
                elif case == "late":
                    stroke["after600"][2] = True
                elif case == "lift":
                    stroke["contacts"][-1][4] = 0
                elif case == "bracket":
                    stroke["editingEndWindowMs"] = [1, 2]
                elif case == "coverage":
                    stroke["settlingFrames"].clear()
                else:
                    stroke["writes"].reverse()
                with self.assertRaises(ValueError):
                    cadence["measurements"](stroke)


if __name__ == "__main__":
    unittest.main()
