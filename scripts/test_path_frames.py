"""Exercise the live path grader without Metal."""
import unittest
from unittest.mock import patch

from path_frames import score, verify
from test_ordered_wheel import ordered


def fixture():
    sample = ordered()
    for d in sample["drawables"]:
        d.update(paths=68, path_vertices=40188, path_encode_ms=.25,
                 resolve_bytes=8486912, msaa_storage=3, msaa_bytes=0)
    return sample


def grade(sample):
    return score(sample, 1920, "independent", 120)


class PathFrames(unittest.TestCase):
    def test_warmups_excluded_and_clocks_separate(self):
        sample = fixture()
        for d in sample["drawables"][:24]:
            d.update(path_vertices=0, path_encode_ms=0)
        result = grade(sample)
        self.assertEqual(result["vertices"], 40188)
        self.assertEqual(result["path_encode_median_ms"], .25)
        self.assertEqual(result["first_gpu_p95_ms"], 2)
        self.assertEqual(result["queue_to_screen_p95_ms"], 21)

    def test_dropped_work_or_new_allocation_rejected(self):
        for key in ("paths", "path_vertices", "resolve_bytes", "msaa_bytes", "msaa_storage"):
            with self.subTest(key=key), self.assertRaises(AssertionError):
                sample = fixture()
                sample["drawables"][-1][key] += 1
                grade(sample)

    def test_reject_invalid_metrics_even_if_constant(self):
        for update in (dict(paths=0), dict(path_vertices=2), dict(msaa_bytes=8),
                       dict(msaa_storage=2), dict(resolve_bytes=1), dict(paths=True),
                       *(dict(path_encode_ms=t) for t in (0, -1, True, float("nan"), 20))):
            with self.subTest(update=update), self.assertRaises(AssertionError):
                sample = fixture()
                for d in sample["drawables"]:
                    d.update(update)
                grade(sample)

    def test_reject_unequal_work_or_wrong_device_path_across_arms(self):
        revised = dict(grade(fixture()), build="after")
        original = dict(revised, build="before", msaa_storage=2, msaa_bytes=33947648)

        def compare(before):
            with patch("path_frames.verify_runs", return_value={"runs": [before, revised]}):
                return verify(None)

        self.assertEqual(compare(original)["runs"][0]["vertices"], 40188)
        for change in (dict(vertices=201), dict(paths=21), dict(resolve_bytes=9000000),
                       dict(msaa_storage=3, msaa_bytes=0), dict(pixels_per_draw=4097)):
            with self.subTest(change=change), self.assertRaises(AssertionError):
                compare(dict(original, **change))

    def test_upload_comparison_keeps_both_private_allocations(self):
        original = dict(grade(fixture()), build="before", msaa_storage=2, msaa_bytes=33947648)
        revised = dict(original, build="after")
        cases = [original, revised]
        with patch("path_frames.verify_runs", return_value={"runs": cases}):
            self.assertEqual(verify(None)["runs"][1]["msaa_storage"], 2)
        for change in (dict(msaa_bytes=33947649), dict(msaa_storage=3, msaa_bytes=0)):
            runs = cases + [dict(revised, **change)]
            with self.subTest(change=change), patch("path_frames.verify_runs", return_value={"runs": runs}):
                with self.assertRaises(AssertionError):
                    verify(None)

    def test_compact_uploads_keep_the_same_chart_and_storage(self):
        from compact_frames import verify as check_layout
        after = dict(grade(fixture()), build="after")
        before = dict(after, build="before")
        with patch("path_frames.verify_runs", return_value={"runs": [before, after]}):
            self.assertEqual(len(check_layout(None)["runs"]), 2)
        for change in (dict(msaa_storage=2, msaa_bytes=33947648), dict(vertices=40185), dict(paths=64)):
            rows = [dict(r, **change) for r in (before, after)]
            with self.subTest(change=change), patch("path_frames.verify_runs", return_value={"runs": rows}):
                with self.assertRaises(AssertionError):
                    check_layout(None)
