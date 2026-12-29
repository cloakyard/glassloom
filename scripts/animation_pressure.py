"""Measure the cost of yielding a busy animation callback on a 120 Hz Metal display."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
from statistics import median

from analyze_startup_latency import observations, timing
from frame_study import capture_case, environment, p95, timestamp
from paired_frames import check_focus, paired_cases, receipt
from startup_frames import measure


def sequence():
    workloads = [(1920, "independent", 120), (3840, "shared", 120), (1920, "opaque", 120)]
    for name, order, width, mode, _, build in paired_cases(workloads):
        arm = "observe" if build == "before" else "relieve"
        yield name.replace(build, arm), order, width, mode, arm


def capture(root, binary):
    if "GLASS_BUTTON_DEFER_REPEATS" in os.environ:
        raise ValueError("Use the standard startup scheduler")
    binary = binary.resolve(strict=True)
    digest = sha256(binary.read_bytes()).hexdigest()
    root.mkdir(parents=True, exist_ok=False)
    manifest = []
    for name, _, width, mode, arm in sequence():
        print("Capturing", name, flush=True)
        path = root / name
        capture_case(path, binary, width, 24, mode, 120, schedule=True, display_start=True, pressure=arm)
        check_focus(path)
        manifest.append(receipt(path, digest))
    assert digest == sha256(binary.read_bytes()).hexdigest(), "Changed probe"
    (root / "captures.json").write_text(json.dumps(manifest, indent=2) + "\n")


def callbacks(trace, arm):
    """Replay every producer decision using only information already available at that tick."""
    log = trace["pressure"]
    assert arm in ("observe", "relieve") and log["relieve"] is (arm == "relieve"), "Wrong arm"
    assert trace["display_start"] is True, "Expected first position on a display callback"
    assert isinstance(log["calls"], list)
    calls = iter(log["calls"])
    by_step = defaultdict(list)
    for row in trace["drawables"]:
        by_step[int(-row["x"] / trace["scale"])].append(row)
    slow = last_yield = 0
    eligible, deferred = {}, []
    for step, start, _ in trace["updates"][1:]:
        # A redraw can encode the old position again between the first
        # callback and a retry. Never use that wait to decide the first call.
        draws = iter(by_step[step - 1])
        draw = next(draws)
        previous = None
        prior_call = None
        while True:
            item = next(calls, None)
            assert item is not None, "Missing eligible callback"
            index, at, paused = item
            assert type(index) is int and index == step, "Reordered callback"
            assert timestamp(at) and at <= start and (prior_call is None or at > prior_call), (
                "Callback outside update")
            while draw is not None and draw["encoded"] < at:
                previous = draw["encoded"]
                slow = slow + 1 if draw["drawable_wait_ms"] >= 6 else 0
                draw = next(draws, None)
            assert previous is not None, "Missing previous encode"
            eligible.setdefault(step, at)
            expected = (arm == "relieve" and at >= trace["window_open_ms"] + 1000 and slow >= 2
                        and at - previous < 1 and step >= last_yield + 12)
            assert paused is expected, "Incorrect pressure decision"
            if not paused:
                assert draw is None, "Unconsumed previous draw"
                break
            last_yield, prior_call = step, at
            deferred.append(step)
    assert list(calls) == [], "Unexpected callbacks"
    return eligible, deferred


def score(trace, width, mode, arm):
    row = measure(trace, width, mode, 120)
    assert trace["max_hz"] == 120 and all(d["presented"] > 0 for d in trace["drawables"]), (
        "Expected complete synchronized delivery including warmup")
    eligible, deferred = callbacks(trace, arm)
    frames = observations(trace)
    # Include the time spent holding a pending update, then separately
    # account for accumulated drift from the original animation timeline.
    baseline = trace["updates"][0][1]
    late, delay = [], []
    for frame in frames:
        step = frame["step"]
        frame["eligible_ms"] = frame["presented"] - eligible[step]
        late.append(frame["presented"] - (baseline + (step - 1) * 1000 / 120))
        if step in deferred:
            delay.append(frame["start"] - eligible[step])
    assert len(deferred) == len(delay), "Yield during warmup"
    row.update(deferred=deferred, held_ms=round(sum(delay), 3),
               eligible_p95_ms=p95([f["eligible_ms"] for f in frames]),
               timeline_p95_ms=p95(late), timeline_final_ms=round(late[-1], 3))
    return row, frames


def summary(rows, windows):
    def mid(key):
        return round(median(r[key] for r in rows), 3)
    return dict(windows=len(rows), deferred=sum(len(r["deferred"]) for r in rows),
                idle=sum(r["idle_submissions"] for r in rows),
                repeats=sum(r["repeats"] + r["warmup_repeats"] for r in rows),
                median_update_p95_ms=mid("latency_p95_ms"),
                median_eligible_p95_ms=mid("eligible_p95_ms"),
                median_timeline_p95_ms=mid("timeline_p95_ms"),
                median_final_lag_ms=mid("timeline_final_ms"),
                slow_acquisitions=sum(f["drawable_wait"] >= 6 for w in windows for f in w),
                **timing(windows, 120))


def verify(root):
    manifest = json.loads((root / "captures.json").read_text())
    digest = manifest[0]["probe_sha256"]
    assert len(digest) == 64 and len(bytes.fromhex(digest)) == 32
    conditions, costs, rows, windows = None, {}, [], defaultdict(list)
    for item, (name, order, width, mode, arm) in zip(manifest, sequence(), strict=True):
        path = root / name
        assert item == receipt(path, digest), f"Changed trace, build or order at {name}"
        trace = json.loads(path.read_text())
        conditions = conditions or environment(trace)
        assert conditions == environment(trace), "Display changed"
        row, frames = score(trace, width, mode, arm)
        cost = row["lenses"], row["copies"], row["pixels_per_draw"]
        assert costs.setdefault((width, mode), cost) == cost, "Draw workload changed"
        rows.append(dict(order=order, arm=arm, **row))
        windows[arm].append(frames)
    groups = {key: summary([r for r in rows if r["arm"] == key], group) for key, group in windows.items()}
    return dict(conditions=conditions, probe_sha256=digest, groups=groups, runs=rows)


def match_trials(first, repeat):
    for key in ("probe_sha256", "conditions"):
        assert first[key] == repeat[key], f"Unmatched {key}"
    for a, b in zip(first["runs"], repeat["runs"], strict=True):
        for key in ("arm", "order", "lenses", "copies", "pixels_per_draw"):
            assert a[key] == b[key], f"Unmatched workload {key}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    if not __debug__:
        parser.error("Run without -O to verify all positions")
    parser.add_argument("root", type=Path)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--capture", type=Path)
    action.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--against", type=Path, help="regrade and require the same probe, display and workloads")
    args = parser.parse_args()
    if args.capture:
        capture(args.root, args.capture)
    report = verify(args.root)
    if args.against:
        assert not args.root.samefile(args.against), "Expected a separate trial"
        first = verify(args.against)
        assert first == json.loads((args.against / "results.json").read_text()), "Baseline results changed"
        match_trials(first, report)
    dest = args.root / "results.json"
    if args.check_recorded:
        assert report == json.loads(dest.read_text()), "Pressure results changed"
    else:
        dest.write_text(json.dumps(report, indent=2) + "\n")
    for key, value in report["groups"].items():
        print(key, json.dumps(value))
