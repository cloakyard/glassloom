"""Trace the GPUI decisions behind repeated Metal animation draws during window startup."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import math
import os
from pathlib import Path
from statistics import median

from animation_frames import sequence as paired_sequence
from frame_study import capture_case, environment, misses_latency
from paired_frames import check_focus, probe_hashes, receipt
from receipt_frames import measure_handlers


def sequence(smoke=False):
    # Match the six workloads in the receipt study in both launch orders.
    for name, order, width, mode, hz, build in paired_sequence():
        if build == "after":
            yield name.replace("-after.json", ".json"), order, width, mode, hz
            if smoke:
                break


def measure(trace, width, mode, hz):
    row = measure_handlers(trace, width, mode, hz)
    opened = trace.get("window_open_ms")
    assert type(opened) in (int, float) and math.isfinite(opened) and opened < 0, "Missing opening clock"
    starts = {i: t for i, t, _ in trace["updates"]}
    first = {}
    extras = []
    branches = Counter()
    previous = -1
    for draw in trace["drawables"]:
        step = int(-draw["x"] / trace["scale"])
        branch = draw.get("schedule")
        age = draw.get("schedule_elapsed_ns")
        assert draw.get("schedule_has_input") is False, "Scheduler clock affected by input or tracing absent"
        assert branch in ("forced", "requested_draw", "requested", "ordinary", "animation_eligible",
                          "short_animation", "retry_reserve", "repeat_idle"), "Unexpected scheduling branch"
        assert type(age) is int and age > previous, "Scheduler clock did not advance"
        previous = age
        # Bridge the GPUI monotonic duration to the separate Core Animation clock.
        # Only the cross-clock sanity check permits rounding and call overhead.
        tick = opened + age / 1e6
        assert starts[step] - .25 <= tick <= draw["encoded"] + .25, "Decision outside its update"
        if branch == "retry_reserve":
            assert 900_000_000 <= age < 1_000_000_000, "Outside retry reserve"
        elif branch == "short_animation":
            assert 900_000_000 <= age < 950_000_000, "Outside short animation window"
        elif branch == "animation_eligible":
            assert age < 900_000_000, "Outside animation eligibility"
        elif branch == "repeat_idle":
            assert age < 1_000_000_000, "Repeat after startup expired"
        branches[branch] += 1
        if step not in first:
            first[step] = draw
            continue
        original = first[step]
        extras.append(dict(step=step, original=original["schedule"], reason=branch,
                           original_age_ns=original["schedule_elapsed_ns"], age_ns=age,
                           original_receipt=original["scheduler_receipt"], receipt=draw["scheduler_receipt"],
                           original_shown=original["presented"] > 0, shown=draw["presented"] > 0))
    assert len(extras) == row["warmup_repeats"] + row["repeats"]
    return dict(**row, window_open_ms=opened, branches=dict(branches), extra_draws=extras)


def capture(root, binary, smoke=False, display_start=False):
    if "GLASS_BUTTON_DEFER_REPEATS" in os.environ:
        raise ValueError("Unset GLASS_BUTTON_DEFER_REPEATS before measuring normal startup")
    binary = binary.resolve(strict=True)
    digest = sha256(binary.read_bytes()).hexdigest()
    root.mkdir(parents=True, exist_ok=False)
    manifest = []
    for name, _, width, mode, hz in sequence(smoke):
        print("Capturing", name, flush=True)
        path = root / name
        capture_case(path, binary, width, 24, mode, hz, schedule=True, display_start=display_start)
        check_focus(path)
        manifest.append(receipt(path, digest))
    assert digest == sha256(binary.read_bytes()).hexdigest(), "Probe changed during capture"
    (root / "captures.json").write_text(json.dumps(manifest, indent=2) + "\n")


def capture_pair(root, before, after, display_start=False):
    """Alternate probes for every scene, then reverse both probes and scenes."""
    if "GLASS_BUTTON_DEFER_REPEATS" in os.environ:
        raise ValueError("Unset GLASS_BUTTON_DEFER_REPEATS before measuring normal startup")
    probes = dict(before=before.resolve(strict=True), after=after.resolve(strict=True))
    hashes = probe_hashes(probes)
    manifests = {build: [] for build in probes}
    root.mkdir(parents=True, exist_ok=False)
    for build in probes:
        (root / build).mkdir()
    for name, _, width, mode, hz, build in paired_sequence():
        path = root / build / name.replace(f"-{build}.json", ".json")
        print("Capturing", name, flush=True)
        capture_case(path, probes[build], width, 24, mode, hz, schedule=True, display_start=display_start)
        check_focus(path)
        manifests[build].append(receipt(path, hashes[build]))
    assert hashes == probe_hashes(probes), "Probe changed during capture"
    reports = {}
    for build, manifest in manifests.items():
        folder = root / build
        (folder / "captures.json").write_text(json.dumps(manifest, indent=2) + "\n")
    # Keep both manifests even if the first window fails the strict gate.
    for build in probes:
        folder = root / build
        reports[build] = verify(folder, display_start=display_start)
        (folder / "results.json").write_text(json.dumps(reports[build], indent=2) + "\n")
    compare(reports["before"], reports["after"])


def verify(root, smoke=False, display_start=False):
    manifest = json.loads((root / "captures.json").read_text())
    digest = manifest[0]["probe_sha256"]
    assert len(digest) == 64 and len(bytes.fromhex(digest)) == 32
    rows, conditions, costs = [], None, {}
    for item, (name, order, width, mode, hz) in zip(manifest, sequence(smoke), strict=True):
        path = root / name
        assert item == receipt(path, digest), f"Probe, trace or launch order changed at {name}"
        trace = json.loads(path.read_text())
        assert "pressure" not in trace, "Separate pressure experiments from startup studies"
        assert trace.get("display_start", False) is display_start, "Mixed or unexpected animation starts"
        conditions = conditions or environment(trace)
        assert conditions == environment(trace) and trace["max_hz"] == 120, "Expected one 120 Hz display"
        row = measure(trace, width, mode, hz)
        cost = row["lenses"], row["copies"], row["pixels_per_draw"]
        assert costs.setdefault((width, mode), cost) == cost, "Draw workload changed"
        if display_start:
            row["display_start"] = True
            row["short_receipts"] = sum(d["scheduler_receipt"] for d in trace["drawables"]
                                         if d["schedule"] == "short_animation")
        rows.append(dict(order=order, **row))
    return dict(conditions=conditions, probe_sha256=digest, smoke=smoke, runs=rows)


def summarize(rows):
    return dict(windows=len(rows),
                repeats=sum(len(row["extra_draws"]) for row in rows),
                reserve_repeats=sum(draw["original"] == "retry_reserve"
                                    for row in rows for draw in row["extra_draws"]),
                repeated_gpu_ms=round(sum(row["repeated_gpu_ms"] for row in rows), 3),
                total_gpu_ms=round(sum(row["total_gpu_ms"] for row in rows), 3),
                receipts=sum(row["warmup_handlers"] + row["measured_handlers"] for row in rows),
                median_p95_ms=round(median(row["latency_p95_ms"] for row in rows), 3),
                budget_passes=sum(not misses_latency(row) for row in rows))


def compare(before, after):
    """Match both launch orders on one display and check the policy actually ran."""
    assert not before["smoke"] and not after["smoke"], "Comparison requires both full studies"
    assert before["conditions"] == after["conditions"], "Different display conditions"
    assert before["probe_sha256"] != after["probe_sha256"], "Expected different probes"
    same = ("order", "width", "height", "mode", "target_hz", "controls", "lenses", "copies", "pixels_per_draw")
    for old, new in zip(before["runs"], after["runs"], strict=True):
        assert old.get("display_start", False) == new.get("display_start", False), "Different animation starts"
        assert all(old[k] == new[k] for k in same), "Different draw workload or order"
        assert not old["branches"].get("short_animation") and new["branches"].get("short_animation"), (
            "Missing policy change")
        assert all(d["original_age_ns"] >= 950_000_000 for d in new["extra_draws"]
                   if d["original"] == "retry_reserve"), "Early reserve repeat"
    if after["runs"][0].get("display_start"):
        assert any(row["short_receipts"] for row in after["runs"]), "No short animation receipt"
    for hz in (60, 120):
        for label, report in (("before", before), ("after", after)):
            group = [r for r in report["runs"] if r["target_hz"] == hz]
            print(hz, "Hz", label, json.dumps(summarize(group), sort_keys=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    if not __debug__:
        parser.error("Run without -O to verify the traces")
    parser.add_argument("root", type=Path)
    parser.add_argument("--smoke", action="store_true", help="one 60 Hz independent window at 1920 × 1080")
    parser.add_argument("--display-start", action="store_true",
                        help="start step one on a display callback and require the probe's marker")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--capture", type=Path, metavar="PROBE")
    action.add_argument("--check-recorded", action="store_true")
    action.add_argument("--capture-pair", nargs=2, type=Path, metavar=("BEFORE", "AFTER"),
                        help="alternate release probes over the forward and reverse workloads")
    parser.add_argument("--against", type=Path, metavar="BASELINE",
                        help="compare with the original 100 ms reserve study on this display")
    args = parser.parse_args()
    if args.capture_pair:
        if args.smoke or args.against:
            parser.error("--capture-pair takes both full probes")
        return capture_pair(args.root, *args.capture_pair, display_start=args.display_start)
    if args.against and args.smoke:
        parser.error("Use full captures when comparing schedulers")
    if args.capture:
        capture(args.root, args.capture, args.smoke, args.display_start)
    report = verify(args.root, args.smoke, args.display_start)
    dest = args.root / "results.json"
    if args.check_recorded:
        assert report == json.loads(dest.read_text()), "Startup evidence changed"
    else:
        dest.write_text(json.dumps(report, indent=2) + "\n")
    if args.against:
        baseline = verify(args.against, display_start=args.display_start)
        assert baseline == json.loads((args.against / "results.json").read_text()), "Baseline changed"
        compare(baseline, report)
    for hz in sorted({r["target_hz"] for r in report["runs"]}):
        rows = [r for r in report["runs"] if r["target_hz"] == hz]
        draws = [d for r in rows for d in r["extra_draws"]]
        print(hz, "Hz", len(rows), "windows", len(draws), "extra draws",
              dict(Counter((d["original"], d["reason"]) for d in draws)))


if __name__ == "__main__":
    main()
