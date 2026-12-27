"""Reject unpaired or incorrectly attributed Metal display-link samples."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from metal_link import measure, sequence, verify
from paired_frames import receipt
from test_layer_reuse import fixture


def study(link=1):
    trace = fixture()
    del trace["wheel_queued"], trace["layer"]
    if link:
        trace["metal_link"] = dict(latency=link, starts=1, ticks=144)
    for i, row in enumerate(trace["drawables"], 1):
        row["transaction"] = False
        if link:
            row.update(link_tick=i, link_target=row["presented"]-1, link_deadline=row["gpu_end"])
    return trace


def read(trace, link=1):
    return measure(trace, 1920, "independent", 60, link)


class MetalLink(unittest.TestCase):
    def test_complete_pair_in_both_orders(self):
        cases = list(sequence())
        self.assertEqual(len(cases), 48)
        self.assertEqual([r[2:] for r in cases[:24]], [r[2:] for r in reversed(cases[24:])])
        self.assertEqual(read(study(0), 0)["presented"], 120)
        r = read(study(2), 2)
        self.assertEqual((r["supplied"], r["first_supplied"], r["target_error_p95_ms"]), (120, 120, 1))

    def test_fallback_and_repeats_are_separate(self):
        trace = study()
        rows = trace["drawables"]
        for key in ("link_tick", "link_target", "link_deadline"):
            del rows[24][key]
        rows.insert(25, dict(rows[24], presented=0))
        r = read(trace)
        self.assertEqual((r["first_supplied"], r["fallback"], r["skipped"]), (119, 2, 1))

    def test_unmatched_configuration_or_callback(self):
        for link in (0, 2):
            with self.assertRaises(AssertionError):
                read(study(), link)
        for field, value in (("link_tick", 24), ("link_tick", 145), ("link_tick", 25.0),
                             ("link_target", 0), ("link_deadline", float("inf"))):
            trace = study()
            trace["drawables"][24][field] = value
            with self.assertRaises(AssertionError):
                read(trace)

    def test_missing_drawable_evidence(self):
        trace = study(0)
        trace["metal_link"] = dict(latency=1, starts=1, ticks=144)
        with self.assertRaisesRegex(AssertionError, "No measured"):
            read(trace)
        for field in ("link_tick", "link_target", "presented"):
            trace = study()
            del trace["drawables"][0][field]
            with self.assertRaises(AssertionError):
                read(trace)

    def test_workload_and_build_must_match(self):
        with TemporaryDirectory() as tmp, patch("metal_link.sequence", return_value=list(sequence())[:2]):
            root = Path(tmp)
            records = []
            for name, _, _, _, _, link in list(sequence())[:2]:
                path = root/name
                path.write_text(json.dumps(study(link)))
                records.append(receipt(path, sha256(b"probe").hexdigest()))
            receipts = root/"captures.json"
            receipts.write_text(json.dumps(records))
            self.assertEqual(len(verify(root)["runs"]), 2)
            records[1]["probe_sha256"] = sha256(b"other").hexdigest()
            receipts.write_text(json.dumps(records))
            with self.assertRaisesRegex(AssertionError, "Changed probe"):
                verify(root)
            other = study()
            for row in other["drawables"]:
                row["copied_pixels"] += 8
            path.write_text(json.dumps(other))
            records[1] = receipt(path, records[0]["probe_sha256"])
            receipts.write_text(json.dumps(records))
            with self.assertRaisesRegex(AssertionError, "Changed workload"):
                verify(root)
