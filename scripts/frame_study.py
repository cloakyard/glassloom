"""Capture or regrade a release-build GPUI Metal frame study on a 2x display."""
import argparse
import json
import math
from pathlib import Path
import statistics
import subprocess


def cases():
    for width in (1920, 3840):
        for count in (1, 8, 24):
            for hz in (60, 120):
                modes = ["opaque", "independent"]
                if count > 1:
                    modes.append("shared")
                for mode in modes if hz == 60 else reversed(modes):
                    yield width, count, mode, hz


def capture(root, binary):
    root.mkdir(parents=True, exist_ok=False)
    binary = binary.resolve(strict=True)
    for width, count, mode, hz in cases():
        key = f"{width}-{count}-{mode}-{hz}"
        print(f"Capturing {key}", flush=True)
        path = root/f"{key}.json"
        subprocess.run([binary, "--frame-study", path.resolve(), str(width), str(count), mode, str(hz)],
                       check=True, timeout=30)
        trace = json.loads(path.read_text())
        trace["case"] = dict(width=width, count=count, mode=mode, hz=hz)
        path.write_text(json.dumps(trace, separators=(",", ":"))+"\n")


def p95(values):
    return round(sorted(values)[math.ceil(.95 * len(values)) - 1], 3)


def grade(trace, width, count, mode, hz):
    assert trace["case"] == dict(width=width, count=count, mode=mode, hz=hz)
    assert trace["key"] and trace["scale"] == 2 and trace["max_hz"] >= hz
    assert trace["appearance"] == "NSAppearanceNameAqua"
    assert not trace["reduce_transparency"] and not trace["increase_contrast"]
    updates = trace["updates"]
    assert [frame for frame, _, _ in updates] == list(range(1, 145))
    assert all(active for _, _, active in updates), "Window lost focus during the run"
    starts = {frame: stamp for frame, stamp, _ in updates}
    assert all(starts[i] < starts[i+1] for i in range(1, 144))
    assert trace["end"] - starts[144] >= 1490
    # The first 24 updates prime the pipeline. Repeat submissions of the same
    # image don't represent new updates and must not inflate delivered cadence.
    submitted = set()
    first = {}
    gpu = []
    idle = skipped = unknown = 0
    for row in trace["drawables"]:
        assert (row["width"], row["height"]) == (width, width*9//16), "Wrong drawable size"
        assert row["completed"] and 0 < row["gpu_ms"] < 1000
        frame = -row["x"] / trace["scale"]
        assert frame in starts and row["encoded"] >= starts[frame], "Unmatched scene"
        if row["encoded"] >= trace["end"] - 1000:
            idle += 1
        if frame <= 24:
            continue
        submitted.add(frame)
        gpu.append(row["gpu_ms"])
        if "presented" not in row:
            unknown += 1
        elif row["presented"] == 0:
            skipped += 1
        else:
            stamp = row["presented"]
            assert row["encoded"] <= stamp <= trace["end"]
            first[frame] = min(first.get(frame, stamp), stamp)
    assert 144 in first, "Last update never reached the display"
    assert len(first) >= 2, "Too few presentations"
    times = [first[i] for i in sorted(first)]
    gaps = [b-a for a, b in zip(times, times[1:])]
    assert min(gaps) > 0, "Out-of-order scene presentations"
    latencies = [stamp-starts[i] for i, stamp in first.items()]
    period = 1000/hz
    # Measured against requested cadence. ProMotion may change scanout
    # frequency, so these are estimates, not hardware vblank counters.
    # Resolve ties consistently when a 60 Hz gap spans three 120 Hz
    # ticks. Small differences in floating point timestamps straddle 25 ms.
    missed = sum(max(0, math.floor(round(gap/period, 2)+.5)-1) for gap in gaps)
    return dict(width=width, height=width*9//16, controls=count, mode=mode, target_hz=hz,
                updates=120, presented=len(first), unsubmitted=120-len(submitted),
                unseen=len(submitted)-len(first), submissions=len(gpu), skipped=skipped,
                missing_callbacks=unknown, idle_submissions=idle, estimated_missed_slots=missed,
                delivered_hz=round(1000 * (len(times)-1) / (times[-1]-times[0]), 2),
                update_hz=round(119000/(starts[144]-starts[25]), 2),
                gpu_p95_ms=p95(gpu), latency_median_ms=round(statistics.median(latencies), 3),
                latency_p95_ms=p95(latencies), over_budget=sum(t > period for t in latencies),
                interval_p95_ms=p95(gaps), longest_interval_ms=round(max(gaps), 3))


def verify(root):
    runs = []
    conditions = None
    for width, count, mode, hz in cases():
        path = root/f"{width}-{count}-{mode}-{hz}.json"
        trace = json.loads(path.read_text())
        env = {key: trace[key] for key in ("gpu", "driver", "driver_build", "os", "scale",
               "appearance", "screen_width", "screen_height", "max_hz", "reduce_transparency", "increase_contrast")}
        if conditions is None:
            conditions = env
        assert conditions == env, f"Changed measurement conditions in {path}"
        try:
            runs.append(grade(trace, width, count, mode, hz))
        except AssertionError as error:
            raise ValueError(f"{path}: {error}") from error
    return dict(conditions=conditions, warmup_updates=24, idle_ms=1000, runs=runs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--capture", type=Path, metavar="BINARY")
    action.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    if args.capture:
        capture(args.root, args.capture)
    report = verify(args.root)
    dest = args.root/"results.json"
    if args.check_recorded:
        assert json.loads(dest.read_text()) == report
    else:
        dest.write_text(json.dumps(report, indent=2)+"\n")
    print(f"Verified {len(report['runs'])} Metal frame studies")


if __name__ == "__main__":
    main()
