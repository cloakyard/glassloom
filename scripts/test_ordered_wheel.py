"""Offline ordered-input checks. No Metal, local event loop or native window required."""
import unittest
from itertools import product

from ordered_wheel import measure
from test_layer_reuse import fixture


def ordered(width=1920, mode="independent", hz=120):
    trace = fixture(hz)
    trace["case"].update(width=width, mode=mode)
    trace["layer"]["callbacks"] = 0
    for row in trace["drawables"]:
        row.update(width=width, height=width*9//16, transaction=False)
        if mode == "shared":
            row.update(lenses=3, copies=3)
    return trace


class OrderedWheel(unittest.TestCase):
    def test_all_sizes_and_layouts_keep_the_clocks_separate(self):
        for width, mode, hz in product((1920, 3840), ("independent", "shared"), (60, 120)):
            with self.subTest(width=width, mode=mode, hz=hz):
                result = measure(ordered(width, mode, hz), width, mode, hz)
                work = (result["lenses"], result["copies"], result["pixels_per_draw"])
                self.assertEqual(work, (24, 8, 4096) if mode == "independent" else (3, 3, 4096))
                self.assertEqual(result["presented"], 120)
                self.assertEqual(result["repeated"], 0)
                self.assertEqual(result["total_gpu_ms"], 240)
                self.assertEqual(result["queue_to_handler_p95_ms"], 1)
                self.assertEqual(result["queue_to_screen_p95_ms"], 21)
                self.assertEqual(result["latency_p95_ms"], 20)
                self.assertEqual(result["drawable_wait_p95_ms"], .1)
                self.assertEqual(result["post_gpu_p95_ms"], 16)

    def test_first_visible_draw_can_be_a_repeat(self):
        trace = ordered(hz=60)
        rows = trace["drawables"]
        # Keep a positive, late first submission for half the positions and
        # a zero callback for the others. The repeat reaches the screen first.
        for i in range(143, 23, -1):
            t = trace["updates"][i][1]
            rows[i]["drawable_wait_ms"] = .9
            if i % 2:
                rows[i]["presented"] = 0
            rows.insert(i+1, dict(rows[i], encoded=t+3, drawable_wait_ms=.75, gpu_start=t+4.5,
                                  gpu_end=t+5.5, gpu_ms=1, presented=t+12))
        result = measure(trace, 1920, "independent", 60)
        self.assertEqual((result["presented"], result["skipped"]), (120, 60))
        self.assertEqual((result["repeated"], result["endpoint_repeats"]), (120, 1))
        self.assertEqual((result["total_gpu_ms"], result["repeated_gpu_ms"]), (360, 120))
        expected = dict(update_to_encode_p95_ms=3, drawable_wait_p95_ms=.75, encoded_to_gpu_p95_ms=1.5,
                        first_gpu_p95_ms=1, post_gpu_p95_ms=6.5, queue_to_screen_p95_ms=13)
        self.assertEqual({key: result[key] for key in expected}, expected)

    def test_skipped_final_repeats_cost_gpu_time_but_warmup_repeats_do_not_count(self):
        trace = ordered()
        rows = trace["drawables"]
        rows.insert(1, dict(rows[0], encoded=rows[0]["encoded"]+.25, presented=0))
        for _ in range(9):
            t = rows[-1]["encoded"]+10
            rows.append(dict(rows[-1], encoded=t, gpu_start=t+1, gpu_end=t+4, gpu_ms=3, presented=0))
        result = measure(trace, 1920, "independent", 120)
        self.assertEqual((result["repeated"], result["endpoint_repeats"], result["skipped"]), (9, 9, 9))
        self.assertEqual((result["total_gpu_ms"], result["repeated_gpu_ms"]), (267, 27))
        self.assertEqual(result["first_gpu_p95_ms"], 2)
        del rows[-1]["presented"]
        with self.assertRaises(AssertionError):
            measure(trace, 1920, "independent", 120)

    def test_no_missing_measured_positions_or_invalid_callback_times(self):
        for value in (0, -1, None, float("inf"), float("nan"), True):
            with self.subTest(value=value), self.assertRaises(AssertionError):
                trace = ordered()
                trace["drawables"][38]["presented"] = value
                measure(trace, 1920, "independent", 120)
        trace = ordered()
        del trace["drawables"][38]
        with self.assertRaises(AssertionError):
            measure(trace, 1920, "independent", 120)

    def test_shape_counts_and_ordered_path_must_match_every_draw(self):
        for invalid in (dict(width=1920), dict(height=2159), dict(lenses=24), dict(copies=4),
                        dict(copied_pixels=4097), dict(transaction=True), dict(limit=2),
                        dict(synchronized=False), dict(confirmed_redraws=True), dict(drawable_wait_ms=2)):
            with self.subTest(invalid=invalid), self.assertRaises(AssertionError):
                trace = ordered(3840, "shared")
                trace["drawables"][57].update(invalid)
                measure(trace, 3840, "shared", 120)
        trace = ordered()
        trace["case"]["count"] = 23
        with self.assertRaises(AssertionError):
            measure(trace, 1920, "independent", 120)

    def test_reordered_dispatch_submission_and_display_fail_independently(self):
        for signal in ("wheel_queued", "drawables", "tie", "late"):
            with self.subTest(signal=signal), self.assertRaises(AssertionError):
                trace = ordered()
                if signal in ("tie", "late"):
                    # A warm-up image must never cover the first measured update.
                    rows = trace["drawables"]
                    rows[23]["presented"] = rows[24]["presented"] + int(signal == "late")
                else:
                    trace[signal][25:27] = reversed(trace[signal][25:27])
                measure(trace, 1920, "independent", 120)


if __name__ == "__main__":
    unittest.main()
