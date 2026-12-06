"""Check the controlled wheel pairs without launching a window."""
import runpy
import unittest
from pathlib import Path

grade = runpy.run_path(str(Path(__file__).with_name("verify-button-adaptive.py")))["input_pairs"]


class SpacingTest(unittest.TestCase):
    def fixture(self, reverse=False):
        events = []
        for pair in range(216):
            ms = 20 * pair
            short = (pair % 24 in range(6, 18)) != reverse
            events.append(dict(ms=ms, callback_ms=ms, target_ms=ms+10))
            events.append(dict(ms=ms+(1 if short else 10), callback_ms=ms if short else ms+10,
                               target_ms=ms+(10 if short else 20)))
        events.append(dict(ms=6400, callback_ms=6400))
        data = dict(events=events, spacing_order="short-first" if reverse else "even-first",
                    views=[dict(step=i) for i in range(1, 434) if i != 13])
        row = dict(view=dict(missing=[13]), window=dict(missing=[13, 16]), outside=[])
        return data, row

    def test_missing_first_and_second_are_separate(self):
        data, row = self.fixture()
        stats = grade(data, row, False)
        self.assertEqual(stats["short"]["window"], dict(first=107, second=107, both=106))
        self.assertEqual(stats["short"]["view"], dict(first=107, second=108, both=107))
        self.assertEqual(stats["even"]["view"]["both"], 108)
        self.assertNotIn("metal", stats["short"])

    def test_reverse_assigns_the_same_step_to_the_other_condition(self):
        data, row = self.fixture(True)
        self.assertEqual(grade(data, row, True)["even"]["view"]["first"], 107)
        with self.assertRaises(AssertionError):
            grade(data, row, False)

    def test_actual_gap_does_not_relabel_the_pair(self):
        data, row = self.fixture()
        data["events"][13]["ms"] += 3
        stats = grade(data, row, False)["short"]
        self.assertEqual(stats["pairs"], 108)
        self.assertEqual(stats["under_4_ms"], 107)
        self.assertEqual(stats["gap_bins"][-1], dict(from_ms=4, pairs=1, first_views=0))

    def test_shared_tick_and_timer_are_required(self):
        for key in ("callback_ms", "target_ms", "ms"):
            data, row = self.fixture()
            data["events"][13][key] -= 1
            with self.subTest(key=key), self.assertRaises(AssertionError):
                grade(data, row, False)

    def test_lost_peak_cannot_be_decoded_from_window_but_has_metal_ids(self):
        data, row = self.fixture()
        data["drawables"] = [dict(step=i, presented_ms=0 if i == 14 else i)
                             for i in range(1, 434) if i != 13]
        row.update(window=dict(missing=None), encoded=dict(missing=[13]), metal=dict(missing=[13, 14]))
        stats = grade(data, row, False)["short"]
        self.assertNotIn("window", stats)
        self.assertEqual(stats["encoded"]["second"], 108)
        self.assertEqual(stats["metal"]["second"], 107)
        self.assertEqual(stats["metal"]["both"], 107)


if __name__ == "__main__":
    unittest.main()
