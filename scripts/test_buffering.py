"""Keep the queue comparison paired, synchronized and tied to delivered updates."""
import unittest

from buffering import measure, sequence, summarize


class BufferingTests(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(encoded=i*16+1, gpu_start=i*16+2, gpu_end=i*16+4,
                          presented=i*16+12, gpu_ms=2, limit=2, synchronized=True,
                          completed=True, width=1920, height=1080, x=-2*i) for i in range(1, 145)]
        self.trace = dict(case=dict(width=1920, count=24, mode="shared", hz=60),
                          order="forward", key=True, scale=2, max_hz=120, end=144*16+1500,
                          appearance="NSAppearanceNameAqua", reduce_transparency=False,
                          increase_contrast=False, updates=[[i, i*16, True] for i in range(1, 145)],
                          drawables=self.rows)

    def report(self):
        return measure(self.trace, "forward", 1920, 60, "shared", 2)

    def test_counterbalanced(self):
        runs = list(sequence())
        self.assertEqual(len(set(runs)), 48)
        self.assertEqual([r[1:] for r in runs[:24]], [r[1:] for r in reversed(runs[24:])])
        for i in range(0, len(runs), 2):
            self.assertEqual(runs[i][:-1], runs[i+1][:-1])
            self.assertEqual({runs[i][-1], runs[i+1][-1]}, {2, 3})

    def test_stages_only_count_the_first_presentation(self):
        self.rows.extend(dict(row, presented=row["presented"]+2) for row in self.rows[-24:])
        result = self.report()
        self.assertEqual(result["submissions"], 144)
        self.assertEqual(result["presented"], 120)
        self.assertEqual(result["stages"]["gpu_to_screen"]["p95_ms"], 8)
        self.assertEqual(result["latency_p95_ms"], 12)

    def test_wait_is_split_before_aggregation_and_only_on_first_delivery(self):
        for row in self.rows:
            row.update(confirmed_redraws=False, drawable_wait_ms=.75,
                       lenses=3, copies=3, copied_pixels=3939840)
        self.rows.extend(dict(row, drawable_wait_ms=0, presented=row["presented"]+2)
                         for row in self.rows[-24:])
        stages = self.report()["stages"]
        self.assertEqual(stages["drawable_wait"]["p95_ms"], .75)
        self.assertEqual(stages["other_pre_gpu"]["p95_ms"], .25)
        for change in (dict(drawable_wait_ms=-1), dict(drawable_wait_ms=1.1),
                       dict(confirmed_redraws=True)):
            old = self.rows[-1]
            self.rows[-1] = dict(old, **change)
            with self.subTest(change=change), self.assertRaises(AssertionError):
                self.report()
            self.rows[-1] = old
        del self.rows[-1]["drawable_wait_ms"]
        with self.assertRaises(AssertionError):
            self.report()

    def test_reject_unmatched_settings_and_clock_errors(self):
        for change in (dict(synchronized=False), dict(limit=3), dict(gpu_start=0),
                       dict(gpu_ms=1), dict(presented=144*16+3)):
            old = self.rows[-1]
            self.rows[-1] = dict(old, **change)
            with self.subTest(change=change), self.assertRaises(AssertionError):
                self.report()
            self.rows[-1] = old

    def test_skips_remain_visible_in_summary(self):
        self.rows[46]["presented"] = 0
        del self.rows[50]["presented"]
        summary = summarize([self.report()])
        self.assertEqual((summary["presented"], summary["skipped"], summary["missing_callbacks"]), (118, 1, 1))
