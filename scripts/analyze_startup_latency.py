"""Inspect p95 sensitivity and timing of matched, display-start Metal animations."""
import argparse
import json
import math
from pathlib import Path
from statistics import median

from frame_study import p95
from metal_deadlines import diagnose
from startup_frames import compare, sequence, verify


ROOT = Path(__file__).resolve().parents[1] / "evidence/performance/metal/startup-grace/display"
RANGES = {"full": 25, "last_60": 85}


def observations(trace):
    """Called after strict grading. A repeated position contributes only its first visible frame."""
    groups = {step: [] for step in range(1, 145)}
    for draw in trace["drawables"]:
        groups[int(-draw["x"] / trace["scale"])].append(draw)
    result = []
    for step, start, _ in trace["updates"][24:]:
        group = groups[step]
        draw = min((d for d in group if d["presented"] > 0), key=lambda d: d["presented"])
        wait = draw["drawable_wait_ms"]
        spans = dict(drawable_wait=wait, other_to_encode=draw["encoded"] - start - wait,
                     encode_to_gpu=draw["gpu_start"] - draw["encoded"],
                     execution=draw["gpu_end"] - draw["gpu_start"],
                     after_gpu=draw["presented"] - draw["gpu_end"])
        total = draw["presented"] - start
        assert min(spans.values()) >= 0 and math.isclose(sum(spans.values()), total)
        # This is the gap after encoding the previous position, including its
        # last repeat, regardless of whether that submission was visible.
        gap = start - groups[step - 1][-1]["encoded"]
        assert gap >= 0, "Previous encoding overlaps next update"
        result.append(dict(step=step, start=start, presented=draw["presented"], total=total,
                           age_ns=draw["schedule_elapsed_ns"], schedule=draw["schedule"],
                           extra=len(group) - 1, previous_encode_gap=gap, **spans))
    return result


def at_p95(rows):
    frame = sorted(rows, key=lambda r: (r["total"], r["step"]))[math.ceil(.95 * len(rows)) - 1]
    return {k: v for k, v in frame.items() if k not in ("start", "presented", "extra")}


def timing(windows, hz):
    # Count only pairs of adjacent distinct positions within the same window.
    # The crossing interval at the warmup or suffix boundary is excluded.
    result = {}
    for field in ("start", "presented"):
        gaps = [b[field] - a[field] for rows in windows for a, b in zip(rows, rows[1:])]
        assert gaps and min(gaps) > 0, "Non-increasing position clock"
        span = math.fsum(gaps)
        result[field] = dict(intervals=len(gaps), rate_hz=round(1000 * len(gaps) / span, 3),
                             drift_ms=round(span - 1000 * len(gaps) / hz, 3),
                             long_gaps=sum(delta > 1500 / hz for delta in gaps))
    return result


def summarize(windows, hz):
    rows = [r for window in windows for r in window]
    # Preserve the primary study's convention of a median of rounded window p95s.
    percentiles = [p95([r["total"] for r in window]) for window in windows]
    return dict(positions=len(rows), extras=sum(r["extra"] for r in rows),
                earliest_age_ns=min(r["age_ns"] for r in rows),
                median_window_p95_ms=round(median(percentiles), 3),
                pooled_p95_ms=p95([r["total"] for r in rows]), **timing(windows, hz))


def matched_changes(pairs):
    # Compare matched windows before taking a median. These deltas need
    # not have the same sign as the difference of the two group medians.
    deltas = [round(new - old, 3) for old, new in pairs]
    return dict(lower=sum(d < 0 for d in deltas), higher=sum(d > 0 for d in deltas),
                equal=deltas.count(0), median_delta_ms=round(median(deltas), 3))


def gap_profile(windows):
    # Exclude startup by actual window age, separately from the fixed suffix.
    rows = [r for window in windows for r in window if r["age_ns"] >= 1_000_000_000]
    result = {}
    for label, low, high in (("under_1", 0, 1), ("1_to_5", 1, 5), ("at_least_5", 5, math.inf)):
        group = [r for r in rows if low <= r["previous_encode_gap"] < high]
        result[label] = dict(positions=len(group),
                             medians_ms={k: round(median(r[k] for r in group), 3) for k in
                                         ("total", "drawable_wait", "execution", "after_gpu")} if group else None)
    return result


def analyze(root):
    reports = {}
    for build in ("before", "after"):
        folder = root / build
        reports[build] = verify(folder, display_start=True)
        assert reports[build] == json.loads((folder / "results.json").read_text()), "Original scores changed"
    compare(reports["before"], reports["after"])
    result = dict(conditions=reports["before"]["conditions"], probes={}, rates={}, windows={}, matched={})
    for build, report in reports.items():
        result["probes"][build] = report["probe_sha256"]
        rates = {60: [], 120: []}
        for (name, _, _, _, hz), grade in zip(sequence(), report["runs"], strict=True):
            trace = json.loads((root / build / name).read_text())
            _, _, reference = diagnose(trace, grade)
            rows = observations(trace)
            assert len(rows) == 120 and sum(r["extra"] for r in rows) == grade["repeats"]
            window = dict(warmup_extras=grade["warmup_repeats"])
            for label, first in RANGES.items():
                sample = rows[first - 25:]
                frame = at_p95(sample)
                if label == "full":
                    assert all(round(frame[k], 3) == v for k, v in reference.items()), (
                        "Full observations disagree with the first-visible deadline analysis")
                rounded = {k: round(v, 6) if isinstance(v, float) else v for k, v in frame.items()}
                window[label] = dict(p95_ms=rounded, extras=sum(r["extra"] for r in sample),
                                     **timing([sample], hz))
            result["windows"].setdefault(name, {})[build] = window
            rates[hz].append(rows)
        for hz, windows in rates.items():
            assert len(windows) == 6
            metrics = {label: summarize([r[first - 25:] for r in windows], hz)
                       for label, first in RANGES.items()}
            assert metrics["last_60"]["earliest_age_ns"] >= 1_000_000_000, "Suffix overlaps startup"
            metrics["post_startup_gap_ms"] = gap_profile(windows)
            metrics["warmup_extras"] = sum(r["warmup_repeats"] for r in report["runs"] if r["target_hz"] == hz)
            result["rates"].setdefault(str(hz), {})[build] = metrics
    for hz in (60, 120):
        pairs = [result["windows"][name] for name, _, _, _, rate in sequence() if rate == hz]
        result["matched"][str(hz)] = {
            label: matched_changes((pair["before"][label]["p95_ms"]["total"],
                                    pair["after"][label]["p95_ms"]["total"]) for pair in pairs)
            for label in RANGES}
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    if not __debug__:
        parser.error("Run without -O to verify the traces")
    parser.add_argument("root", nargs="?", type=Path, default=ROOT)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--write", action="store_true", help="replace latency.json after grading both studies")
    action.add_argument("--check-recorded", action="store_true", help="verify saved latency.json (default)")
    args = parser.parse_args()
    report = analyze(args.root)
    target = args.root / "latency.json"
    if args.write:
        target.write_text(json.dumps(report, indent=2) + "\n")
    else:
        assert report == json.loads(target.read_text()), "Latency evidence changed"
    for hz, builds in report["rates"].items():
        for build, data in builds.items():
            print(hz, "Hz", build, "median window p95 / pooled p95 (ms)",
                  {k: (data[k]["median_window_p95_ms"], data[k]["pooled_p95_ms"]) for k in RANGES})
