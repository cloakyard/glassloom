"""Diagnose repeated submissions and earlier wheel updates awaiting first display."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evidence.performance.metal.travel import check as travel
from frame_study import check_pacing, environment, grade, timestamp
from paired_frames import check_receipts
from presentation_trace import repeat_work


def validate(trace, width, hz, reference):
    stats = grade(trace, width, 24, "travel", hz, wheel=True, record_failed_delivery=True)
    if stats["order_valid"]:
        travel.measure(trace, width, "travel", hz)
    else:
        # travel.measure rejects a stale scene before validating the rest
        # of the run. Check its other invariants on the unmodified trace.
        check_pacing(trace, "standard", limit=3)
        assert trace["layer"] == dict(requests=144, callbacks=0, created=0, dropped=0, live_start=1, live_end=1)
        starts = {i: t for i, t, _ in trace["updates"]}
        assert trace["end"] - starts[144] >= 2490
        assert [i for i, _ in trace["wheel_queued"]] == list(starts)
        assert all(timestamp(t) and t <= starts[i] and (i == 1 or starts[i-1] < t)
                   for i, t in trace["wheel_queued"])
        previous = 0
        for row in trace["drawables"]:
            assert row["transaction"] is False and "policy" not in row and "presented" in row
            i = int(-row["x"] / trace["scale"])
            assert previous <= row["encoded"] and (i == 144 or row["encoded"] < starts[i+1])
            previous = row["encoded"]
    phases = set()
    for row in trace["drawables"]:
        phase = int(-row["x"] / trace["scale"]) % 16
        phases.add(phase)
        key = f"move-{phase}" if phase else "grid"
        case = reference[f"{width}x{width*9//16}-{key}"]
        assert (row["copies"], row["copied_pixels"]) == (case["passes"], case["pixels"])
    assert len(phases) == 16
    return stats


def analyze(root):
    probes = check_receipts(root, travel.sequence)
    reference = json.loads((Path(travel.__file__).parents[1] / "radial/offscreen/circles.json").read_text())
    totals, waiting, windows, failures = defaultdict(Counter), defaultdict(Counter), {}, {}
    conditions = None
    for name, _, width, _, hz, build in travel.sequence():
        trace = json.loads((root / name).read_text())
        conditions = conditions or environment(trace)
        assert conditions == environment(trace), name
        stats = validate(trace, width, hz, reference)
        if not stats["order_valid"]:
            failures[name] = dict(ties=stats["ties"], regressions=stats["regressions"])
        counts, prior, events = repeat_work(trace)
        counts["idle_submissions"] = stats["idle_submissions"]
        totals[build].update(counts)
        waiting[build].update(prior)
        windows[name] = dict(order_valid=stats["order_valid"], counts=counts,
                             prior_pending_at_enqueue=prior, events=events)
    if not failures:
        assert travel.verify(root, same_plan=True) == json.loads((root / "results.json").read_text())
    else:
        assert not (root / "results.json").exists(), "Failed ordering cannot carry a passing travel score"
    return dict(status="rejected" if failures else "ordered", failures=failures, probes=probes,
                captures_sha256=sha256((root / "captures.json").read_text().encode()).hexdigest(),
                conditions=conditions, counts=totals, prior_pending_at_enqueue=waiting, windows=windows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    if not __debug__:
        parser.error("Run without -O to validate the traces")
    parser.add_argument("root", type=Path)
    parser.add_argument("--check-recorded", type=Path)
    args = parser.parse_args()
    report = analyze(args.root)
    if args.check_recorded:
        assert report == json.loads(args.check_recorded.read_text()), "Repeat attribution changed"
        print("Reproduced", report["status"], "series in", args.root)
    else:
        print(json.dumps(report, sort_keys=True, indent=2))
