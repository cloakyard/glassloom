"""Check the controlled wheel pairs without launching a window."""
import runpy
import unittest
from pathlib import Path

verify = runpy.run_path(str(Path(__file__).with_name("verify-button-adaptive.py")))
grade = verify["input_pairs"]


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
        data = dict(events=events, frames_ms=[i*10+5 for i in range(288)], spacing_order="short-first" if reverse else "even-first",
                    views=[dict(step=i) for i in range(1, 434) if i != 13])
        row = dict(view=dict(missing=[13]), window=dict(missing=[]), outside=[])
        return data, row

    def test_missing_first_and_second_are_separate(self):
        data, row = self.fixture()
        row["window"]["missing"] = [13, 16]
        stats = grade(data, row, False, [0 if i in (13, 16) else i for i in range(1, 289)])
        self.assertEqual(stats["short"]["window"], dict(first=107, second=107, both=106))
        self.assertEqual(stats["short"]["view"], dict(first=107, second=108, both=107))
        self.assertEqual(stats["even"]["view"]["both"], 108)
        self.assertNotIn("metal", stats["short"])

    def test_reverse_assigns_the_same_step_to_the_other_condition(self):
        data, row = self.fixture(True)
        self.assertEqual(grade(data, row, True, range(1, 289))["even"]["view"]["first"], 107)
        with self.assertRaises(AssertionError):
            grade(data, row, False, range(1, 289))

    def test_actual_gap_does_not_relabel_the_pair(self):
        data, row = self.fixture()
        data["events"][13]["ms"] += 3
        stats = grade(data, row, False, range(1, 289))["short"]
        self.assertEqual(stats["pairs"], 108)
        self.assertEqual(stats["under_4_ms"], 107)
        self.assertEqual(stats["gap_bins"][-1], dict(from_ms=4, pairs=1, first_views=0))

    def test_window_position_cannot_precede_input_or_go_backwards(self):
        data, row = self.fixture()
        row["window"]["missing"] = None
        data["frames_ms"][0] = -1
        with self.assertRaisesRegex(AssertionError, "outward frame"):
            grade(data, row, False, range(1, 289))
        data["frames_ms"][0] = 5
        with self.assertRaisesRegex(AssertionError, "outward frame"):
            grade(data, row, False, [1, 2, 1] + list(range(4, 289)))

    def test_shared_tick_and_timer_are_required(self):
        for key in ("callback_ms", "target_ms", "ms"):
            data, row = self.fixture()
            data["events"][13][key] -= 1
            with self.subTest(key=key), self.assertRaises(AssertionError):
                grade(data, row, False, range(1, 289))

    def test_actual_gap_bins_are_half_open_and_exclude_separate_ticks(self):
        classify = runpy.run_path(str(Path(__file__).with_name("compare-button-spacing.py")))["classify"]
        events = self.fixture(True)[0]["events"]
        events[1]["ms"] = 2
        events[3]["ms"] = 24
        result = classify(events, {1, 4, 13})
        self.assertEqual(result["2_to_under_4_ms"], dict(pairs=1, first=1, second=0))
        self.assertEqual(result["at_least_4_ms"], dict(pairs=1, first=0, second=1))
        self.assertEqual(result["under_2_ms"], dict(pairs=70, first=0, second=0))

    def test_identical_totals_do_not_imply_the_same_positions(self):
        overlap = verify["overlap"]([1, 3, 5, 7], {1, 3, 8}, {3, 5, 8})
        self.assertEqual(overlap, dict(both=1, window_only=1, display_only=1, neither=1))

    def test_matching_requires_same_step_and_quarter_millisecond_tolerance(self):
        pair = verify["Pair"]
        first = {1: pair(1, False, False, True), 3: pair(2, True, False, True)}
        second = {1: pair(1.25, True, False, True), 3: pair(2.251, True, True, False)}
        match = verify["matched_pairs"](first, second)
        self.assertEqual(match["first_steps"], [1])
        self.assertEqual(match["gpui"], dict(first_window=1, first_display=0, second_display=1))
        self.assertEqual(match["swiftui"]["first_window"], 0)
        with self.assertRaises(AssertionError):
            verify["matched_pairs"](first, {3: second[3]})

    def test_display_buffer_can_precede_its_timestamp_but_not_input(self):
        frames = verify["outward_frames"]
        events = [dict(ms=10)]
        self.assertEqual(frames([0, 1], [-10, 35], events, [-5, 20]), {1})
        with self.assertRaisesRegex(AssertionError, "premature delivery"):
            frames([0, 1], [-10, 35], events, [-5, 9])

    def test_simultaneous_streams_are_scored_independently(self):
        data, row = self.fixture(True)
        data.update(display_ms=data["frames_ms"], display_received_ms=[-1]+data["frames_ms"][1:])
        row["window"]["missing"] = [1]
        observed = {}
        result = grade(data, row, True, [0]+list(range(2, 289)),
                       display=[0, 2, 2]+list(range(4, 289)), observations=observed)
        short = result["short"]["outward"]
        self.assertEqual(short["agreement"]["first"], dict(both=70, window_only=1, display_only=0, neither=1))
        self.assertEqual(short["display"], dict(first=70, second=72))
        self.assertEqual(observed["short"][3], verify["Pair"](1, True, False, True))
        self.assertNotIn("display", result["short"])

    def test_lost_peak_cannot_be_decoded_from_window_but_has_metal_ids(self):
        data, row = self.fixture()
        data["drawables"] = [dict(step=i, presented_ms=0 if i == 14 else i)
                             for i in range(1, 434) if i != 13]
        row.update(window=dict(missing=None), encoded=dict(missing=[13]), metal=dict(missing=[13, 14]))
        stats = grade(data, row, False, range(1, 289))["short"]
        self.assertNotIn("window", stats)
        self.assertEqual(stats["outward"]["window"]["first"], 72)
        cropped = grade(data, row, False, [0 if i == 13 else i for i in range(1, 289)])
        self.assertEqual(cropped["short"]["outward"]["window"], dict(first=71, second=72))
        self.assertEqual(stats["encoded"]["second"], 108)
        self.assertEqual(stats["metal"]["second"], 107)
        self.assertEqual(stats["metal"]["both"], 107)


if __name__ == "__main__":
    unittest.main()
