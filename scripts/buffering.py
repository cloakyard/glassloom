"""Compare synchronized Metal buffering in paired runs with opposite launch orders."""
import argparse
import json
import os
from pathlib import Path
import statistics
import subprocess

from frame_study import grade, misses_latency, p95


def sequence():
    cells = [(width, hz, mode) for width in (3840, 1920) for hz in (120, 60)
             for mode in ("shared", "independent", "opaque")]
    for order, configurations, limits in (("forward", cells, (3, 2)), ("reverse", reversed(cells), (2, 3))):
        for width, hz, mode in configurations:
            for limit in limits:
                yield order, width, hz, mode, limit


def filename(order, width, hz, mode, limit):
    return f"{order}-{width}-{hz}-{mode}-{limit}.json"


def capture(root, binary):
    root.mkdir(parents=True, exist_ok=False)
    binary = binary.resolve(strict=True)
    for order, width, hz, mode, limit in sequence():
        path = root / filename(order, width, hz, mode, limit)
        print(f"Capturing {path.name}", flush=True)
        subprocess.run([binary, "--frame-study", path.resolve(), str(width), "24", mode, str(hz)],
                       env={**os.environ, "GLASS_FRAME_DRAWABLES": str(limit),
                            "GLASS_FRAME_WHEEL": "0", "GLASS_FRAME_PACING": "standard"}, check=True, timeout=30)
        trace = json.loads(path.read_text())
        trace["case"] = dict(width=width, count=24, mode=mode, hz=hz)
        trace["order"] = order
        assert all(d["limit"] == limit and d["synchronized"] for d in trace["drawables"])
        path.write_text(json.dumps(trace, separators=(",", ":"))+"\n")


def measure(trace, order, width, hz, mode, limit):
    assert trace["order"] == order, "Wrong launch order"
    stats = grade(trace, width, 24, mode, hz)
    stages = presentation_stages(trace, limit, stats["presented"])
    return dict(**stats, order=order, drawables=limit, stages=stages)


def presentation_stages(trace, limit, presented):
    """Break down the first presentation of each measured update after grading."""
    starts = {i: time for i, time, _ in trace["updates"]}
    shown = {}
    traced = any("drawable_wait_ms" in row for row in trace["drawables"])
    for row in trace["drawables"]:
        assert row["limit"] == limit, "Metal drawable limit changed"
        assert row["synchronized"], "Display synchronization disabled"
        assert row["encoded"] <= row["gpu_start"] < row["gpu_end"] <= trace["end"]
        assert abs(row["gpu_end"] - row["gpu_start"] - row["gpu_ms"]) < .001
        frame = int(-row["x"] / trace["scale"])
        if traced:
            assert row.get("confirmed_redraws") is False, "Use standard pacing to compare queue depth"
            assert 0 <= row.get("drawable_wait_ms", -1) <= row["encoded"] - starts[frame], "Invalid drawable wait"
        if frame <= 24 or not row.get("presented"):
            continue
        assert row["gpu_end"] <= row["presented"], "GPU completion after presentation"
        if frame not in shown or shown[frame]["presented"] > row["presented"]:
            shown[frame] = row

    # Use the first delivered drawable for all stage metrics of a scene.
    stamps = [[starts[i], d["encoded"], d["gpu_start"], d["gpu_end"], d["presented"]]
              for i, d in shown.items()]
    assert len(stamps) == presented
    stages = {}
    for j, name in enumerate(("update_to_encoded", "encoded_to_gpu", "gpu", "gpu_to_screen")):
        durations = [s[j+1]-s[j] for s in stamps]
        stages[name] = dict(median_ms=round(statistics.median(durations), 3), p95_ms=p95(durations))
    if traced:
        # Subtract before aggregation. The p95 values can come from different frames.
        waits = [d["drawable_wait_ms"] for d in shown.values()]
        other = [d["encoded"] - starts[i] - d["drawable_wait_ms"] for i, d in shown.items()]
        for name, durations in (("drawable_wait", waits), ("other_pre_gpu", other)):
            stages[name] = dict(median_ms=round(statistics.median(durations), 3), p95_ms=p95(durations))
    return stages


def summarize(runs):
    def median(values):
        return round(statistics.median(values), 3)

    return dict(runs=len(runs),
                updates=sum(r["updates"] for r in runs),
                presented=sum(r["presented"] for r in runs),
                skipped=sum(r["skipped"] for r in runs),
                missing_callbacks=sum(r["missing_callbacks"] for r in runs),
                idle_submissions=sum(r["idle_submissions"] for r in runs),
                missed_slots=sum(r["estimated_missed_slots"] for r in runs),
                median_delivered_hz=median(r["delivered_hz"] for r in runs),
                median_p95_ms=median(r["latency_p95_ms"] for r in runs),
                within_budget=sum(not misses_latency(r) for r in runs),
                median_after_gpu_ms=median(r["stages"]["gpu_to_screen"]["median_ms"] for r in runs))


def verify(root):
    runs = []
    conditions = None
    for args in sequence():
        path = root / filename(*args)
        trace = json.loads(path.read_text())
        env = {k: trace[k] for k in ("gpu", "driver", "driver_build", "os", "scale",
               "appearance", "screen_width", "screen_height", "max_hz", "reduce_transparency", "increase_contrast")}
        if conditions is None:
            conditions = env
        assert conditions == env, f"Changed measurement conditions in {path}"
        try:
            runs.append(measure(trace, *args))
        except AssertionError as error:
            raise ValueError(f"{path}: {error}") from error
    summary = {}
    for hz in (60, 120):
        group = [r for r in runs if r["target_hz"] == hz]
        summary[str(hz)] = {str(limit): summarize([r for r in group if r["drawables"] == limit])
                            for limit in (2, 3)}
    return dict(conditions=conditions, summary=summary, runs=runs)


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
    path = args.root/"results.json"
    if args.check_recorded:
        assert json.loads(path.read_text()) == report
    else:
        path.write_text(json.dumps(report, indent=2)+"\n")
    for hz, limits in report["summary"].items():
        for limit, result in limits.items():
            print(f"{hz} Hz, {limit} drawables · median p95 {result['median_p95_ms']:.2f} ms · "
                  f"{result['presented']}/{result['updates']} presented · {result['idle_submissions']} idle")


if __name__ == "__main__":
    main()
