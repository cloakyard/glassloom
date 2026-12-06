"""Guard event identity, p95 and pacing calculations using a deterministic clock."""
import unittest

from frame_study import cases, grade, p95


class Frames(unittest.TestCase):
    def setUp(self):
        self.case = dict(width=1920, count=8, mode="shared", hz=60)
        self.rows = [dict(encoded=i*1000/60+1, presented=i*1000/60+15, completed=True,
                          gpu_ms=2, x=-2*i, width=1920, height=1080) for i in range(1, 145)]
        self.trace = dict(case=self.case.copy(), key=True, max_hz=120, scale=2, end=3900,
                          appearance="NSAppearanceNameAqua", reduce_transparency=False,
                          increase_contrast=False, updates=[[i, i*1000/60, True] for i in range(1, 145)],
                          drawables=self.rows)

    def report(self):
        return grade(self.trace, **self.case)

    def test_matrix(self):
        self.assertEqual(len(set(cases())), 32)
        self.assertEqual(p95(range(1, 121)), 114)
        r = self.report()
        self.assertEqual((r["presented"], r["gpu_p95_ms"], r["latency_p95_ms"]), (120, 2, 15))
        self.assertEqual((r["delivered_hz"], r["estimated_missed_slots"], r["idle_submissions"]), (60, 0, 0))

    def test_repeat_and_idle_submission(self):
        self.rows.append(dict(self.rows[-1], encoded=3100, presented=3120))
        r = self.report()
        self.assertEqual((r["submissions"], r["presented"], r["idle_submissions"]), (121, 120, 1))
        self.assertEqual(r["delivered_hz"], 60)

    def test_skip_missing_callback_and_no_submission_are_distinct(self):
        self.rows[29]["presented"] = 0
        del self.rows[30]["presented"]
        del self.rows[31]
        r = self.report()
        self.assertEqual((r["skipped"], r["missing_callbacks"], r["unsubmitted"]), (1, 1, 1))
        self.assertEqual((r["estimated_missed_slots"], r["presented"]), (3, 117))

    def test_bad_identity_or_size(self):
        for mutation in (dict(width=1919), dict(height=1082), dict(x=-51), dict(encoded=1),
                         dict(completed=False), dict(presented=0)):
            with self.subTest(mutation=mutation), self.assertRaises(AssertionError):
                old = self.rows[-1]
                self.rows[-1] = dict(old, **mutation)
                self.report()
            self.rows[-1] = old

    def test_lost_focus_and_short_idle(self):
        self.trace["updates"][28][2] = False
        with self.assertRaises(AssertionError):
            self.report()
        self.trace["updates"][28][2] = True
        self.trace["end"] -= 750
        with self.assertRaises(AssertionError):
            self.report()
