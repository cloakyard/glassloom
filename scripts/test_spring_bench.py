"""Protect the benchmark's input matrix, numeric tolerances and balanced timing order."""
import unittest

from spring_bench import METHODS, N, ORDERS, PASSES, WARMUP, errors, inputs, summary


class SpringBench(unittest.TestCase):
    def setUp(self):
        self.samples = [list(row) + [0.] * 8 for row in inputs()]
        self.rounds = []
        for order in ORDERS:
            first = order.index("g") < order.index("u")
            wall = dict(glassloom=N*PASSES, swift_update=(3 if first else 1)*N*PASSES,
                        swift_queries=4*N*PASSES)
            self.rounds.append(dict(order=[METHODS[c] for c in order], wall_ns=wall))
        self.capture = dict(rounds=self.rounds, warmup=WARMUP, passes=PASSES)

    def data(self):
        return "\n".join(" ".join(map(str, row)) for row in self.samples).encode()

    def test_order_balanced_pairs_and_ties(self):
        self.assertEqual(len(set(ORDERS)), 6)
        self.assertEqual(len(self.samples), N)
        report = summary(self.capture, self.data())
        self.assertEqual(report["ns_per_sample"]["swift_update"]["median"], 2)
        self.assertEqual(report["timed_samples_per_method"], 12*N*PASSES)
        pair = report["paired_swift_over_glassloom"]["swift_update"]
        self.assertEqual((pair["glassloom_faster"], pair["tied"]), (6, 6))
        self.assertEqual(pair["glassloom_first"]["median"], 3)
        self.assertEqual(pair["swift_first"]["median"], 1)

    def test_incomplete_or_misordered_matrix_fails(self):
        self.samples[:2] = reversed(self.samples[:2])
        with self.assertRaisesRegex(AssertionError, "Wrong sample"):
            errors(self.data())
        self.samples[:2] = reversed(self.samples[:2])
        self.samples.pop()
        with self.assertRaises(ValueError):
            errors(self.data())

    def test_all_methods_must_compute_position_and_velocity(self):
        for index in (8, 10, 12):
            for field, error in ((index, 1e-6), (index + 1, -2e-5), (index, float("nan"))):
                self.samples[0][field] = error
                with self.assertRaises(AssertionError):
                    errors(self.data())
                self.samples[0][field] = 0.

    def test_unbalanced_or_invalid_clock_fails(self):
        data = self.data()
        self.rounds[0]["wall_ns"]["glassloom"] = 0
        with self.assertRaisesRegex(AssertionError, "wall time"):
            summary(self.capture, data)
        self.rounds[0] = self.rounds[1]
        with self.assertRaisesRegex(AssertionError, "launch order"):
            summary(self.capture, data)
