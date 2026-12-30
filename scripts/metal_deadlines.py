"""Attribute missed Metal deadlines to stages of the same first-visible drawable."""
import argparse
from collections import Counter, defaultdict
import json
import math
import sys
from pathlib import Path

import frame_study
import ordered_depth
import receipt_frames


def regrade(root, study):
    # Keep the existing ordering, input, workload and archive checks authoritative.
    if study == "receipts":
        report = receipt_frames.verify(root)
        names = [case[0] for case in receipt_frames.sequence()]
    elif study == "fixed-depth":
        report = ordered_depth.verify(root, fixed=True)
        names = [case[0] for case in ordered_depth.fixed_sequence()]
    elif study == "travel":
        # The moving-lens fixture verifies the per-position copy schedule
        # and its matches against independently rendered reference grids.
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from evidence.performance.metal.travel import check as travel

        report = travel.verify(root, same_plan=True)
        names = [case[0] for case in travel.sequence()]
    else:
        report = frame_study.verify(root, fresh=True)
        names = ["-".join(map(str, case)) + ".json" for case in frame_study.cases()]
    assert report == json.loads((root / "results.json").read_text()), "Original scores changed"
    return report, names


def diagnose(trace, grade):
    """Use after grading. Keep delivery errors visible instead of dropping slow positions."""
    assert grade["presented"] == grade["updates"] == 120, "Incomplete measured delivery"
    assert not grade["missing_callbacks"], "Unknown presentation callback"
    starts = {i: t for i, t, _ in trace["updates"]}
    draws = defaultdict(list)
    for row in trace["drawables"]:
        assert "presented" in row, "Unknown presentation callback"
        step = int(-row["x"] / trace["scale"])
        draws[step].append(row)
    counts = Counter(windows=1, updates=grade["updates"], idle=grade["idle_submissions"],
                     warmup_missing=0, warmup_repeats=0, measured_repeats=0, replacements=0,
                     over_budget=0, through_gpu_only=0, after_gpu_only=0, both=0, combined=0,
                     drawable_wait_over=0, execution_over=0, excluding_execution_over=0)
    repeats = []
    latencies = []
    budget = 1000 / grade["target_hz"]
    for step, start in starts.items():
        group = sorted(draws[step], key=lambda row: row["encoded"])
        shown = [row for row in group if row["presented"] > 0]
        if step <= 24 and not shown:
            counts["warmup_missing"] += 1
            continue
        assert shown, f"Missing measured position {step}"
        # Work for a second attempt can be essential. Separate the first visible
        # replacement from draws that repeated an already delivered position.
        first = min(shown, key=lambda row: row["presented"])
        if first is not group[0]:
            counts["replacements"] += 1
        for row in shown:
            if row is first:
                continue
            repeats.append(step)
            counts["warmup_repeats" if step <= 24 else "measured_repeats"] += 1
            if group[0].get("scheduler_receipt") is False and row.get("scheduler_receipt") is True:
                counts["repeats_with_late_receipt"] += 1
        if step <= 24:
            continue

        end = first["gpu_end"]
        total = first["presented"] - start
        execution = end - first["gpu_start"]
        after = first["presented"] - end
        latencies.append((total, step, first))
        # Compare unrounded durations. Counts in the four categories are disjoint.
        if total > budget:
            before_miss, after_miss = end - start > budget, after > budget
            if before_miss and after_miss:
                counts["both"] += 1
            elif before_miss:
                counts["through_gpu_only"] += 1
            elif after_miss:
                counts["after_gpu_only"] += 1
            else:
                counts["combined"] += 1
            counts["over_budget"] += 1
            counts["execution_over"] += int(execution > budget)
            counts["excluding_execution_over"] += int(total - execution > budget)
            counts["drawable_wait_over"] += int(first["drawable_wait_ms"] > budget)

    assert counts["over_budget"] == grade["over_budget"], "Misses disagree with frame grader"
    # Pick the actual observation at nearest rank, never the sum of marginal p95s.
    total, step, draw = sorted(latencies)[math.ceil(.95 * len(latencies)) - 1]
    assert round(total, 3) == grade["latency_p95_ms"], "Latency disagrees with frame grader"
    wait = draw["drawable_wait_ms"]
    stages = dict(drawable_wait=wait, other_to_encode=draw["encoded"] - starts[step] - wait,
                  encode_to_gpu=draw["gpu_start"] - draw["encoded"],
                  execution=draw["gpu_end"] - draw["gpu_start"],
                  after_gpu=draw["presented"] - draw["gpu_end"])
    assert min(stages.values()) >= 0 and math.isclose(sum(stages.values()), total)
    return counts, repeats, dict(step=step, total=round(total, 3),
                                 **{k: round(v, 3) for k, v in stages.items()})


def analyze(root, study, *, windows=False):
    report, names = regrade(root, study)
    groups = defaultdict(Counter)
    positions = defaultdict(Counter)
    detail = {}
    for name, grade in zip(names, report["runs"], strict=True):
        trace = json.loads((root / name).read_text())
        counts, repeats, stages = diagnose(trace, grade)
        group = f'{grade.get("build", "standard")}-{grade["target_hz"]}Hz-{grade.get("limit", 3)}'
        groups[group].update(counts)
        positions[group].update(repeats)
        if windows:
            detail[name] = dict(p95_frame=stages, counts=counts, repeated_steps=repeats)
    result = dict(study=study, conditions=report["conditions"],
                  groups={k: dict(counts=v, repeated_steps={str(i): n for i, n in positions[k].items()})
                          for k, v in groups.items()})
    if windows:
        result["windows"] = detail
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    if not __debug__:
        parser.error("Run without -O to verify the traces")
    parser.add_argument("study", choices=("matrix", "receipts", "fixed-depth", "travel"))
    parser.add_argument("root", type=Path)
    parser.add_argument("--windows", action="store_true", help="include p95 stage times for each window")
    parser.add_argument("--check-recorded", type=Path, metavar="REPORT")
    args = parser.parse_args()
    report = analyze(args.root, args.study, windows=args.windows)
    if args.check_recorded:
        assert report == json.loads(args.check_recorded.read_text()), "Deadline breakdown changed"
        print("Verified", sum(g["counts"]["updates"] for g in report["groups"].values()), "measured updates")
    else:
        print(json.dumps(report, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
