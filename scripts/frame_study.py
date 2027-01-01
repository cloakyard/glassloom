"""Capture or regrade a release-build GPUI Metal frame study on a 2x display."""
import argparse
import json
import math
import os
from pathlib import Path
import statistics
import subprocess


PHOTOS = ("coffee", "brick", "astronaut", "chelsea")


def cases():
    for width in (1920, 3840):
        for count in (1, 8, 24):
            for hz in (60, 120):
                modes = ["opaque", "independent"]
                if count > 1:
                    modes.append("shared")
                for mode in modes if hz == 60 else reversed(modes):
                    yield width, count, mode, hz


def environment(trace):
    return {key: trace[key] for key in ("gpu", "driver", "driver_build", "os", "scale",
            "appearance", "screen_width", "screen_height", "max_hz", "reduce_transparency", "increase_contrast")}


def capture_case(path, binary, width, count, mode, hz, pacing="standard", *, wheel=False, holds=False,
                 link=0, layer="0", limit=3, restart_ms=None, schedule=False, display_start=False, pressure=None,
                 window_stream=False, display_stream=False, photo=None):
    env = os.environ.copy()
    # Extra scheduler observations must not change the cost of an ordinary study.
    env.pop("GLASS_FRAME_SCHEDULE", None)
    if holds and (not wheel or restart_ms is not None or layer not in ("0", "ordered") or pacing != "standard"):
        raise ValueError("Five holds require standard or ordered wheel input without a restart")
    if display_start and (not schedule or wheel or link or pacing != "standard"):
        raise ValueError("Display start requires a standard animation scheduling trace")
    if schedule and wheel and (layer != "ordered" or not restart_ms or link or pacing != "standard"
                               or mode not in ("travel", "travel-shared")):
        raise ValueError("Wheel scheduling requires a standard ordered restart")
    if link != 0 or layer not in ("0", "ordered"):
        raise ValueError("GPUI 0.3 uses the native display link. Set link=0 and layer='0' or 'ordered'.")
    if layer == "ordered" and (not wheel or pacing != "standard"):
        raise ValueError("Ordered frame requests require standard wheel input")
    if restart_ms is not None and (layer != "ordered" or mode not in ("travel", "travel-shared")
                                   or not 100 <= restart_ms <= 5000):
        raise ValueError("Restart requires 100–5000 ms of ordered moving wheel input")
    if pressure is not None:
        if (pressure not in ("observe", "relieve") or not display_start or limit != 3
                or mode not in ("opaque", "independent", "shared") or hz != 120):
            raise ValueError("Pressure runs require a synchronized 120 Hz animation with three drawables")
        env["GLASS_FRAME_SCHEDULE"] = pressure
    elif schedule:
        env["GLASS_FRAME_SCHEDULE"] = "display" if display_start else "1"
    env.pop("GLASS_FRAME_WINDOW", None)
    env.pop("GLASS_FRAME_PHOTO", None)
    if (display_stream or photo is not None) and not window_stream:
        raise ValueError("A paired comparison or photo choice requires a window trace")
    if photo is not None:
        if photo not in PHOTOS:
            raise ValueError("Choose a built-in study photograph")
        env["GLASS_FRAME_PHOTO"] = photo
    if window_stream:
        if not restart_ms or not wheel or layer != "ordered" or mode not in ("travel", "travel-shared"):
            raise ValueError("Window sampling requires an ordered moving wheel restart")
        env["GLASS_FRAME_WINDOW"] = "paired" if display_stream else "1"
    env.pop("GLASS_FRAME_RESTART_MS", None)
    if restart_ms is not None:
        env["GLASS_FRAME_RESTART_MS"] = str(restart_ms)
    subprocess.run([binary, "--frame-study", path.resolve(), str(width), str(count), mode, str(hz)],
                   env={**env, "GLASS_FRAME_PACING": pacing, "GLASS_FRAME_DRAWABLES": str(limit),
                        "GLASS_FRAME_WHEEL": "holds" if holds else "1" if wheel else "0",
                        "GLASS_FRAME_LINK": str(link), "GLASS_FRAME_LAYER": layer},
                   check=True, timeout=30)
    trace = json.loads(path.read_text())
    if wheel and trace == {"interrupted": True}:
        raise InterruptedError(f"Unrelated wheel input or focus loss in {path.name}")
    if wheel and ("window_open_ms" in trace) != schedule:
        raise ValueError("Missing or unexpected wheel scheduling instrumentation")
    if ("window_samples" in trace) != window_stream or (window_stream and not trace["window_samples"]):
        raise ValueError("Missing or unexpected window samples")
    if ("display_samples" in trace) != display_stream or (display_stream and not trace["display_samples"]):
        raise ValueError("Missing or unexpected filtered display samples")
    if photo is not None and trace.get("photo") != photo:
        raise ValueError("Probe did not render the requested photo")
    if trace.get("display_start", False) is not display_start:
        raise ValueError("Probe did not record the requested animation start")
    if ("pressure" in trace) != (pressure is not None):
        raise ValueError("Unexpected pressure instrumentation")
    trace["case"] = dict(width=width, count=count, mode=mode, hz=hz)
    path.write_text(json.dumps(trace, separators=(",", ":"))+"\n")
    return trace


def capture(root, binary, pacing="standard"):
    root.mkdir(parents=True, exist_ok=False)
    binary = binary.resolve(strict=True)
    for width, count, mode, hz in cases():
        key = f"{width}-{count}-{mode}-{hz}"
        print(f"Capturing {key}", flush=True)
        path = root/f"{key}.json"
        capture_case(path, binary, width, count, mode, hz, pacing)


def p95(values):
    return round(sorted(values)[math.ceil(.95 * len(values)) - 1], 3)


def timestamp(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def warmup_metrics(warmup, first, queued_at, order_valid, complete):
    # Zero callbacks count per drawable. A step is skipped only if every
    # submission was skipped, including any repeat that could have shown it.
    unsubmitted = sorted(set(range(1, 25)) - warmup.keys())
    skipped = sorted(i for i, times in warmup.items() if None not in times and not any(times))
    missing = sorted(unsubmitted + skipped)
    # If the entire warmup was missed, use the first measured presentation.
    visible = {}
    if order_valid:
        visible.update((i, row["presented"]) for i, row in first.items())
        visible.update((i, min(t for t in times if t)) for i, times in warmup.items() if any(times))
    step = min(visible, default=None)
    return dict(warmup_unsubmitted=len(unsubmitted), warmup_unsubmitted_updates=unsubmitted,
                warmup_skipped=len(skipped), warmup_skipped_updates=skipped,
                warmup_missing=len(missing), warmup_missing_updates=missing,
                warmup_skipped_drawables=sum(times.count(0) for times in warmup.values()),
                full_delivery_complete=complete and not missing, first_visible_step=step,
                first_queue_to_first_visible_ms=round(visible[step]-queued_at, 3) if step else None,
                first_queue_to_screen_ms=round(visible[1]-queued_at, 3) if 1 in visible else None)


# FrameTrace originally emitted gpu_ms alone. The buffering study added
# the GPU clock endpoints before the wait and backdrop hooks were added.
GPU_CLOCK = {"gpu_start", "gpu_end"}
PACING_TRACE = {"confirmed_redraws", "drawable_wait_ms"}
RENDER_TRACE = PACING_TRACE | {"lenses", "copies", "copied_pixels"}


def check_backdrop(row, expected_lenses):
    lenses, copies, pixels = (row.get(k) for k in ("lenses", "copies", "copied_pixels"))
    assert all(type(n) is int for n in (lenses, copies, pixels)), "Incomplete backdrop counters"
    assert lenses == expected_lenses, "Encoded lens count disagrees with the study mode"
    # Each nonempty pass copies one rectangle for one or more lenses.
    # The planner is free to combine lenses differently between builds.
    assert (1 <= copies <= lenses if lenses else copies == 0), "Invalid backdrop copy count"
    assert copies <= pixels <= copies * row["width"] * row["height"], "Invalid backdrop pixel count"


def grade(trace, width, count, mode, hz, *, wheel=False, record_failed_delivery=False):
    assert trace["case"] == dict(width=width, count=count, mode=mode, hz=hz)
    assert ("wheel_queued" in trace) == wheel, "Wrong input source"
    assert trace["key"] and trace["scale"] == 2 and trace["max_hz"] >= hz
    assert trace["appearance"] == "NSAppearanceNameAqua"
    assert not trace["reduce_transparency"] and not trace["increase_contrast"]
    updates = trace["updates"]
    assert [frame for frame, _, _ in updates] == list(range(1, 145))
    assert all(active is True for _, _, active in updates), "Window lost focus during the run"
    starts = {frame: stamp for frame, stamp, _ in updates}
    assert timestamp(trace["end"]) and all(map(timestamp, starts.values())), "Invalid study clock"
    assert all(starts[i] < starts[i+1] for i in range(1, 144))
    assert trace["end"] - starts[144] >= 1490
    # The first 24 updates prime the pipeline. Repeat submissions of the same
    # image don't represent new updates and must not inflate delivered cadence.
    submitted = set()
    first = {}
    displayed = []
    gpu = []
    idle = skipped = unknown = 0
    rows = trace["drawables"]
    detailed = any(RENDER_TRACE.intersection(row) for row in rows)
    gpu_clock = detailed or any(GPU_CLOCK.intersection(row) for row in rows)
    expected_lenses = 0 if mode == "opaque" else count // 8 if mode in ("shared", "travel-shared") else count
    for row in rows:
        assert (row["width"], row["height"]) == (width, width*9//16), "Wrong drawable size"
        assert row["completed"] == 1 and timestamp(row["gpu_ms"]) and 0 < row["gpu_ms"] < 1000
        frame = -row["x"] / trace["scale"]
        encoded = row["encoded"]
        assert frame in starts and timestamp(encoded) and starts[frame] <= encoded <= trace["end"], "Unmatched scene"
        if detailed:
            check_backdrop(row, expected_lenses)
        # Even the earliest traces establish a lower bound on completion:
        # the hook runs before commit, and gpu_ms measures execution only.
        earliest_end = encoded + row["gpu_ms"]
        if gpu_clock:
            start, end = row.get("gpu_start"), row.get("gpu_end")
            assert timestamp(start) and timestamp(end) and encoded <= start < end <= trace["end"], "Invalid GPU clock"
            assert abs(end - start - row["gpu_ms"]) < .001, "GPU duration disagrees with clock endpoints"
            earliest_end = end
        assert earliest_end <= trace["end"], "GPU work exceeds trace interval"
        if encoded >= trace["end"] - 1000:
            idle += 1
        # A missing callback and an explicit skip (zero) are distinct.
        assert "presented" not in row or timestamp(row["presented"]), "Invalid presentation timestamp"
        if row.get("presented"):
            assert earliest_end <= row["presented"] <= trace["end"], "Invalid presentation time"
            displayed.append((row["presented"], frame))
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
            first[frame] = min(first.get(frame, stamp), stamp)
    # Completion callbacks may arrive in any order. Sort by actual display
    # time, and include repeats and warmup frames that could flash back later.
    displayed.sort()
    ties, regressions = [], []
    for (before, older), (after, newer) in zip(displayed, displayed[1:]):
        if before == after and older != newer:
            assert record_failed_delivery, "Distinct scenes share a presentation timestamp"
            ties.append([before, int(older), int(newer)])
        elif older > newer:
            assert record_failed_delivery, f"Stale scene {int(newer)} at {after} ms after {int(older)} at {before} ms"
            regressions.append([before, int(older), after, int(newer)])
    # Only a policy experiment can retain failed delivery as an outcome.
    # Positive timestamps do not prove visibility if the order is ambiguous.
    timed = len(first)
    order_valid = not ties and not regressions
    delivery = {}
    if record_failed_delivery:
        delivery = dict(ties=ties, regressions=regressions, order_valid=order_valid, timed_updates=timed)
        if not order_valid:
            first.clear()
    else:
        assert 144 in first, "Last update never reached the display"
        assert len(first) >= 2, "Too few presentations"
    times = [first[i] for i in sorted(first)]
    gaps = [b-a for a, b in zip(times, times[1:])]
    assert all(gap > 0 for gap in gaps), "Out-of-order scene presentations"
    latencies = [stamp-starts[i] for i, stamp in first.items()]
    period = 1000/hz
    # Measured against requested cadence. ProMotion may change scanout
    # frequency, so these are estimates, not hardware vblank counters.
    # Resolve ties consistently when a 60 Hz gap spans three 120 Hz
    # ticks. Small differences in floating point timestamps straddle 25 ms.
    missed = sum(max(0, math.floor(round(gap/period, 2)+.5)-1) for gap in gaps)
    return dict(**delivery, width=width, height=width*9//16, controls=count, mode=mode, target_hz=hz,
                updates=120, presented=timed if order_valid else None, unsubmitted=120-len(submitted),
                unseen=len(submitted)-timed, submissions=len(gpu), skipped=skipped,
                missing_callbacks=unknown, idle_submissions=idle, estimated_missed_slots=missed if gaps else None,
                delivered_hz=round(1000 * (len(times)-1) / (times[-1]-times[0]), 2) if gaps else None,
                update_hz=round(119000/(starts[144]-starts[25]), 2),
                gpu_p95_ms=p95(gpu) if gpu else None,
                latency_median_ms=round(statistics.median(latencies), 3) if latencies else None,
                latency_p95_ms=p95(latencies) if latencies else None,
                over_budget=sum(t > period for t in latencies) if order_valid else None,
                interval_p95_ms=p95(gaps) if gaps else None, longest_interval_ms=round(max(gaps), 3) if gaps else None)


def check_pacing(trace, pacing, *, legacy=False, limit=3, synchronized=True):
    assert type(limit) is int and limit in (2, 3), "Invalid drawable limit"
    assert type(synchronized) is bool and (synchronized or not legacy)
    rows = trace["drawables"]
    # Some archives recorded backdrop counts before the pacing hook existed.
    if legacy and pacing == "standard" and not any(PACING_TRACE.intersection(row) for row in rows):
        return
    starts = {i: time for i, time, _ in trace["updates"]}
    for row in rows:
        assert row.get("confirmed_redraws") is (pacing == "confirmed"), "Mismatched redraw policy"
        assert type(row.get("limit")) is int and row["limit"] == limit, (
            "Expected triple buffering" if limit == 3 else "Expected double buffering"
        )
        assert row.get("synchronized") is synchronized, "Unexpected display synchronization"
        frame = -row["x"] / trace["scale"]
        wait = row.get("drawable_wait_ms")
        assert frame in starts and timestamp(wait) and wait <= row["encoded"] - starts[frame], \
            "Drawable wait exceeds the time since this update"


def misses_latency(row):
    # Use the raw samples counted by grade(). At 120 Hz 8.3334 ms rounds
    # down to 8.333, and at 60 Hz 16.6666 rounds up to 16.667.
    return row["over_budget"] > row["presented"] // 20


def check_budget(runs):
    failures = []
    for row in runs:
        issues = []
        if misses_latency(row):
            issues.append(f'p95 {row["latency_p95_ms"]} ms ({row["over_budget"]} over budget)')
        if row["presented"] != row["updates"]:
            issues.append(f'{row["updates"] - row["presented"]} unseen updates')
        for field in ("idle_submissions", "missing_callbacks"):
            if row[field]:
                issues.append(f'{row[field]} {field.replace("_", " ")}')
        if issues:
            failures.append(f'{row["width"]} px, {row["controls"]} {row["mode"]}, '
                            f'{row["target_hz"]} Hz · {", ".join(issues)}')
    if failures:
        raise SystemExit("Metal frame budget missed\n" + "\n".join(failures))


def compare_policies(standard, confirmed):
    """Compare matching cases, keeping latency and drawable waits separate."""
    if standard["conditions"] != confirmed["conditions"]:
        raise ValueError("Display, GPU, OS or appearance changed between policies")
    comparisons = []
    keys = ("width", "controls", "mode", "target_hz")
    for before, after in zip(standard["runs"], confirmed["runs"], strict=True):
        case = {key: after[key] for key in keys}
        if (any(before[key] != value for key, value in case.items()) or
                before.get("pacing") != "standard" or after.get("pacing") != "confirmed"):
            raise ValueError(f"Expected matching standard and confirmed captures for {case}")
        for key in ("latency_p95_ms", "gpu_p95_ms", "drawable_wait_p95_ms"):
            case[key + "_delta"] = round(after[key] - before[key], 3)
        for row in (before, after):
            case[row["pacing"]] = {key: row[key] for key in (
                "latency_p95_ms", "over_budget", "presented", "missing_callbacks", "idle_submissions")}
        comparisons.append(case)
    return {"conditions": standard["conditions"], "confirmed_minus_standard": comparisons}


def verify(root, pacing="standard", *, fresh=False):
    runs = []
    conditions = None
    for width, count, mode, hz in cases():
        path = root/f"{width}-{count}-{mode}-{hz}.json"
        trace = json.loads(path.read_text())
        env = environment(trace)
        if conditions is None:
            conditions = env
        assert conditions == env, f"Changed measurement conditions in {path}"
        try:
            check_pacing(trace, pacing, legacy=not fresh)
            run = grade(trace, width, count, mode, hz)
            if "confirmed_redraws" in trace["drawables"][0]:
                run["pacing"] = pacing
                run["drawable_wait_p95_ms"] = p95([d["drawable_wait_ms"] for d in trace["drawables"]
                                                  if -d["x"] / trace["scale"] > 24])
            runs.append(run)
        except AssertionError as error:
            raise ValueError(f"{path}: {error}") from error
    assert len({"pacing" in row for row in runs}) == 1, "Mixed legacy and current traces"
    return dict(conditions=conditions, warmup_updates=24, idle_ms=1000, runs=runs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--capture", type=Path, metavar="BINARY")
    action.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--pacing", choices=("standard", "confirmed"), default="standard")
    parser.add_argument("--compare-standard", type=Path, metavar="DIRECTORY",
                        help="regrade matched standard traces and write a confirmed minus standard comparison")
    parser.add_argument("--require-budget", action="store_true",
                        help="Fail after writing the report if any case misses the presentation budget")
    args = parser.parse_args()
    if args.compare_standard and args.pacing != "confirmed":
        parser.error("--compare-standard requires --pacing confirmed")
    if args.capture:
        capture(args.root, args.capture, args.pacing)
    report = verify(args.root, args.pacing, fresh=bool(args.capture))
    dest = args.root/"results.json"
    if args.check_recorded:
        assert json.loads(dest.read_text()) == report
    else:
        dest.write_text(json.dumps(report, indent=2)+"\n")
    print(f"Verified {len(report['runs'])} Metal frame studies")
    if args.compare_standard:
        baseline = verify(args.compare_standard, "standard", fresh=True)
        comparison = compare_policies(baseline, report)
        output = args.root / "comparison.json"
        output.write_text(json.dumps(comparison, indent=2)+"\n")
        print(f"Wrote matched policy comparison to {output}")
    if args.require_budget:
        check_budget(report["runs"])


if __name__ == "__main__":
    main()
