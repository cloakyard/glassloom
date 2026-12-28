"""Check the first Metal position after each of five pauses on the same input clock."""
import json
import os
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
from frame_study import capture_case, check_pacing, environment, grade, p95, timestamp
from idle_frames import resume_summary
from paired_frames import check_receipts, paired_cases, run_study

PAUSES = {24: 180, 48: 420, 72: 420, 96: 750, 120: 1500}


def sequence():
    return paired_cases([(w, mode, 120) for w in (1920, 3840) for mode in ("independent", "shared")] +
                        [(1920, "independent", 60), (3840, "shared", 60)])


def capture(path, binary, width, mode, hz):
    os.environ["GLASS_EXP_PRESENT"] = "default"
    capture_case(path, binary, width, 24, mode, hz, wheel=True, layer="ordered")


def measure(trace, width, mode, hz, work):
    assert trace["max_hz"] >= 120 and "metal_link" not in trace and 0 < trace["delay_ms"] < 1000
    assert trace["layer"] == dict(requests=144, callbacks=0, created=0, dropped=0, live_start=1, live_end=1)
    stats = grade(trace, width, 24, mode, hz, wheel=True, record_failed_delivery=True)
    check_pacing(trace, "standard")
    starts = {i: t for i, t, _ in trace["updates"]}
    assert [i for i, _ in trace["wheel_queued"]] == list(starts)
    queued = dict(trace["wheel_queued"])
    assert all(timestamp(t) and t <= starts[i] and (i == 1 or starts[i-1] < t) for i, t in queued.items())
    assert trace["end"] - starts[144] >= 2490
    first, submitted, previous, repeats, skipped = {}, set(), 0, [], []
    for row in trace["drawables"]:
        assert "presented" in row and row["policy"] == "default" and not row["transaction"]
        i = int(-row["x"] / trace["scale"])
        assert previous <= row["encoded"] and (i == 144 or row["encoded"] < starts[i+1])
        previous = row["encoded"]
        transfer = [row["lenses"], row["copies"], row["copied_pixels"]]
        assert work.setdefault((width, mode, i), transfer) == transfer
        if i in submitted:
            repeats.append([i, round(previous - starts[i], 3), round(row["gpu_ms"], 4)])
        submitted.add(i)
        if not row["presented"]:
            skipped.append(i)
        elif i not in first or row["presented"] < first[i]["presented"]:
            first[i] = row
    missing = sorted(set(range(25, 145)) - first.keys())
    assert stats["timed_updates"] == 120 - len(missing)
    result = dict(width=width, mode=mode, hz=hz, warmup_missing=sorted(set(range(1, 25)) - first.keys()),
                  missing=missing, presented=stats["presented"], idle=stats["idle_submissions"],
                  late=stats["over_budget"], skipped=skipped, unsubmitted=stats["unsubmitted"],
                  ties=stats["ties"], regressions=stats["regressions"], repeats=repeats,
                  gpu_ms=round(sum(r["gpu_ms"] for r in trace["drawables"]), 3))
    if stats["order_valid"]:
        shown = {i: r for i, r in first.items() if i > 24}
        result["holds"] = resume_summary(trace, queued, starts, shown, submitted, missing, pauses=PAUSES)
        result["enqueue"] = p95([r["presented"] - queued[i] for i, r in shown.items()]) if shown else None
        result["update"] = stats["latency_p95_ms"]
    return result


def verify(root):
    hashes = check_receipts(root, sequence)
    runs, work, conditions = [], {}, None
    for name, order, w, mode, hz, build in sequence():
        trace = json.loads((root / name).read_text())
        if conditions is None:
            conditions = environment(trace)
        assert conditions == environment(trace)
        runs.append(dict(order=order, build=build, **measure(trace, w, mode, hz, work)))
    summary = []
    for hz in (120, 60):
        for build in ("before", "after"):
            group = [r for r in runs if (r["hz"], r["build"]) == (hz, build)]
            entry = dict(hz=hz, build=build, windows=len(group), idle=sum(r["idle"] for r in group),
                         repeats=sum(len(r["repeats"]) for r in group),
                         gpu_ms=round(sum(r["gpu_ms"] for r in group), 3))
            if all(r.get("enqueue") is not None for r in group):
                entry.update(presented=sum(r["presented"] for r in group),
                             enqueue=round(median(r["enqueue"] for r in group), 4), pauses=[])
                for duration in sorted(set(PAUSES.values())):
                    holds = [h for r in group for h in r["holds"] if h["requested_ms"] == duration]
                    times = [h["first_visible_ms"] for h in holds if h["first_visible_ms"] is not None]
                    entry["pauses"].append(dict(ms=duration, trials=len(holds), visible=len(times),
                                                first=sum(h["first_visible_step"] == h["held_step"] + 1 for h in holds),
                                                median_ms=round(median(times), 3) if times else None))
            summary.append(entry)
    return dict(conditions=conditions, probes=hashes, summary=summary, runs=runs)


if __name__ == "__main__":
    study = run_study(__doc__, sequence, capture, verify)
    for row in study["summary"]:
        print(row)
