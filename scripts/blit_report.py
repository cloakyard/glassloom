"""Compare live Metal transfer timings across the two launch orders."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

import blit_study
from frame_study import misses_latency
import transfer_report


BUILDS = ("before", "after")
ORDERS = ("forward", "reverse")
TIMINGS = ("gpu_p95_ms", "latency_p95_ms")


def direction(before, after):
    # The frame grader reports each p95 to 0.001 ms. Equal reports are ties.
    if after == before:
        return "tied"
    return "lower" if after < before else "higher"


def direction_counts(cases, metric):
    counts = {order: dict(lower=0, tied=0, higher=0) for order in ORDERS}
    both = dict(lower=0, tied=0, higher=0, one_tie=0, opposite=0)
    for case in cases:
        signs = case["directions"][metric]
        for order, sign in signs.items():
            counts[order][sign] += 1
        if signs["forward"] == signs["reverse"]:
            both[signs["forward"]] += 1
        elif "tied" in signs.values():
            both["one_tie"] += 1
        else:
            both["opposite"] += 1
    return dict(**counts, both_orders=both)


def delivery(rows):
    fields = ("updates", "presented", "unsubmitted", "unseen", "submissions", "skipped",
              "missing_callbacks", "idle_submissions", "estimated_missed_slots", "over_budget")
    return dict(runs=len(rows), **{k: sum(row[k] for row in rows) for k in fields},
                latency_budget_failures=sum(misses_latency(row) for row in rows))


def summary(report):
    """Keep each run's p95 as one observation, with equal weight for each order."""
    runs = report["runs"]
    groups = {}
    for row, (_, order, width, mode, hz, build) in zip(runs, blit_study.sequence(), strict=True):
        key = (order, width, mode, hz, build)
        if tuple(row[k] for k in ("order", "width", "mode", "target_hz", "build")) != key:
            raise ValueError(f"Unexpected workload or launch order for {key}")
        groups.setdefault((width, mode, hz), {})[order, build] = row

    cases = []
    for (width, mode, hz), pair in groups.items():
        # Two p95s rounded to three decimals can have a four-decimal midpoint.
        medians = {
            k: {build: round(median(pair[order, build][k] for order in ORDERS), 4)
                for build in BUILDS}
            for k in (*TIMINGS, "interval_p95_ms", "delivered_hz")
        }
        signs = {
            k: {order: direction(pair[order, "before"][k], pair[order, "after"][k])
                for order in ORDERS}
            for k in TIMINGS
        }
        # verify_runs already requires identical transfer sizes across rates and orders.
        pixels = {build: pair["forward", build]["pixels_per_draw"] for build in BUILDS}
        cases.append(dict(width=width, height=pair["forward", "before"]["height"],
                          mode=mode, target_hz=hz, pixels_per_draw=pixels,
                          medians=medians, directions=signs))

    # Bind the summary to both launch orders, including changes invisible in the medians.
    digest = sha256(json.dumps(report, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    totals = {build: {str(hz): delivery([r for r in runs if r["build"] == build and r["target_hz"] == hz])
                      for hz in (60, 120)} for build in BUILDS}
    return dict(results_sha256=digest, delivery=totals,
                direction_counts={k: direction_counts(cases, k) for k in TIMINGS}, cases=cases)


def check_pixels(cases, offscreen):
    expected = {(r["width"], r["height"], r["layout"]): r["copied_pixels"]
                for r in offscreen["runs"]}
    for case in cases:
        key = case["width"], case["height"], case["mode"]
        values = expected[key]
        if case["pixels_per_draw"] != dict(before=values["untrimmed"], after=values["planned"]):
            raise ValueError(f"Live and offscreen transfer counts differ for {key}")


def verify(root, offscreen=()):
    report = blit_study.verify(root)
    if report != json.loads((root / "results.json").read_text()):
        raise ValueError("Recorded live results differ from the verified traces")
    result = summary(report)
    for directory in offscreen:
        check_pixels(result["cases"], transfer_report.verify(directory))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="verified blit_study capture directory")
    parser.add_argument("--offscreen", type=Path, action="append", default=[],
                        help="also check copied pixels against a transfer_report directory (repeatable)")
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    result = verify(args.root, args.offscreen)
    dest = args.root / "summary.json"
    if args.check_recorded:
        if json.loads(dest.read_text()) != result:
            raise SystemExit("Recorded Metal transfer summary differs from the verified runs")
    else:
        dest.write_text(json.dumps(result, indent=2) + "\n")
    print(f"Verified {len(result['cases'])} workloads in both Metal launch orders")
    for metric, counts in result["direction_counts"].items():
        print(metric, *[f"{n} {sign}" for sign, n in counts["both_orders"].items()], sep=" · ")
