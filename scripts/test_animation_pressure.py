"""A held producer must keep all 144 updates and count time spent waiting."""
from unittest import TestCase

from animation_pressure import match_trials, score, sequence
from test_layer_reuse import fixture


def example(relieve=True):
    record = fixture(120)
    del record["wheel_queued"], record["layer"]
    record.update(window_open_ms=-500, display_start=True, pressure=dict(relieve=relieve, calls=[]))
    calls = record["pressure"]["calls"]
    ticks = record["updates"]
    lag = 0
    for step, time, _ in ticks:
        when = time + lag
        if step > 1:
            if step == 75 and relieve:
                calls.append([step, when - .05, True])
                when += 1000 / 120
                lag += 1000 / 120
            calls.append([step, when - .05, False])
        ticks[step - 1][1] = when
        draw = record["drawables"][step - 1]
        age = round((500 + when) * 1e6)
        cost = 7.8 if step in (73, 74) else 1
        branch = ("animation_eligible" if age < 900_000_000 else
                  "short_animation" if age < 950_000_000 else
                  "retry_reserve" if age < 1_000_000_000 else "ordinary")
        draw.update(transaction=False, encoded=when + cost, gpu_start=when + cost + .1,
                    gpu_end=when + cost + 2.1, presented=when + 20,
                    drawable_wait_ms=cost - .6, scheduler_receipt=False, schedule=branch,
                    schedule_has_input=False, schedule_elapsed_ns=age)
    return record


def grade(record, arm="relieve"):
    return score(record, 1920, "independent", arm)


class Pressure(TestCase):
    def test_latency_counts_original_eligibility_and_cumulative_drift(self):
        control, _ = grade(example(False), "observe")
        revised, frames = grade(example())
        self.assertEqual(control["deferred"], [])
        self.assertEqual(revised["deferred"], [75])
        self.assertEqual(revised["held_ms"], 8.383)
        self.assertEqual(revised["latency_p95_ms"], 20)
        self.assertEqual(revised["timeline_p95_ms"], 28.333)
        self.assertAlmostEqual(frames[75 - 25]["eligible_ms"], 20.05 + 1000 / 120)
        self.assertEqual((control["estimated_missed_slots"], revised["estimated_missed_slots"]), (0, 1))
        self.assertEqual(revised["presented"], 120)

    def test_a_redraw_during_the_hold_cannot_change_the_original_decision(self):
        trace = example()
        redraw = dict(trace["drawables"][73])
        for field in ("encoded", "gpu_start", "gpu_end", "presented"):
            redraw[field] += 4
        redraw["schedule_elapsed_ns"] += 4_000_000
        trace["drawables"].insert(74, redraw)
        row, _ = grade(trace)
        self.assertEqual(row["deferred"], [75])
        self.assertEqual(row["repeats"], 1)

    def test_repeats_require_the_same_build_display_and_work(self):
        run = dict(arm="observe", order="forward", lenses=24, copies=2, pixels_per_draw=512)
        trial = dict(probe_sha256="a"*64, conditions={"scale": 2}, runs=[run])
        match_trials(trial, dict(trial))
        for change in (dict(probe_sha256="b"*64), dict(conditions={"scale": 1}),
                       dict(runs=[dict(run, copies=1)])):
            with self.subTest(change=change), self.assertRaisesRegex(AssertionError, "Unmatched"):
                match_trials(trial, trial | change)

    def test_order_and_arm_are_mandatory(self):
        cells = list(sequence())
        self.assertEqual(len(cells), 12)
        self.assertEqual([i[2:] for i in cells[:6]], [i[2:] for i in reversed(cells[6:])])
        with self.assertRaisesRegex(AssertionError, "Wrong arm"):
            grade(example(False))

    def test_reject_a_missing_or_premature_decision(self):
        for invalid in ("missing", "early", "duplicate", "one-wait", "stale", "unmarked", "late", "no-yield"):
            trace = example()
            calls = trace["pressure"]["calls"]
            first = calls[73]
            if invalid == "missing":
                calls.pop()
            elif invalid == "early":
                calls[10][2] = True
            elif invalid == "duplicate":
                calls[74][2] = True
            elif invalid == "one-wait":
                trace["drawables"][72]["drawable_wait_ms"] = .2
            elif invalid == "stale":
                first[1] += 2
            elif invalid == "unmarked":
                trace["display_start"] = False
            elif invalid == "late":
                calls[-1][1] += 1
            else:
                first[2] = False
            with self.subTest(invalid=invalid), self.assertRaises(AssertionError):
                grade(trace)
