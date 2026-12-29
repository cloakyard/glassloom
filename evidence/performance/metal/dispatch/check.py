"""Attribute wheel dispatch and compare the remaining post-GPU delay to pure animation."""
from collections import Counter, defaultdict
from functools import partial
import json
from pathlib import Path
import runpy
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
METAL = HERE.parent
sys.path.insert(0, str(HERE.parents[3] / "scripts"))
import animation_pressure
from analyze_startup_latency import observations
import ordered_depth
import ordered_wheel
from presentation_trace import inspect, report
import startup_frames


def samples():
    # Regrade the full launch matrices and all receipts before selecting
    # synchronized ordinary presentation, including both startup policies.
    restart = runpy.run_path(str(METAL / "queue-timing/check.py"))["verify"]
    controls = [
        ("ordered-depth", ordered_depth.verify),
        ("startup", partial(ordered_depth.verify, startup=True)),
        ("startup/product", ordered_wheel.verify),
        ("fixed-depth", partial(ordered_depth.verify, fixed=True)),
        ("queue-timing/live", restart),
        ("startup-grace/display/after", partial(startup_frames.verify, display_start=True)),
        ("animation-pressure/first", animation_pressure.verify),
        ("animation-pressure/repeat", animation_pressure.verify),
    ]
    baseline = None
    for name, verify in controls:
        folder = METAL / name
        result = verify(folder)
        assert result == json.loads((folder / "results.json").read_text()), name
        baseline = baseline or result["conditions"]
        assert baseline == result["conditions"] and baseline["max_hz"] == 120
        for receipt in json.loads((folder / "captures.json").read_text()):
            path = folder / receipt["name"]
            trace = json.loads(path.read_text())
            policy = trace["drawables"][0].get("policy", "default")
            if policy not in ("default", "startup"):
                continue
            group = name
            if name == "startup":
                group += "/" + ("confirmed" if policy == "startup" else "previous")
            elif name == "startup/product" or name.startswith("animation-pressure"):
                group += "/" + path.stem.split("-")[-1]
            yield group, path.name, trace


def presentation(rows, period):
    # Use only the first visible draw for a position, regardless of whether
    # its first submission was skipped. Report lost inputs separately.
    short = [post for wait, post in rows if wait < period/2]
    return dict(shown=len(rows), long_wait=len(rows)-len(short),
                post_gpu_over_period=sum(post > period for _, post in rows),
                short_wait_post_gpu_over_period=sum(post > period for post in short))


def inspect_wheel(trace, restarts):
    period = 1000 / trace["case"]["hz"]
    frames = inspect(trace)
    measured = frames[24:]
    visible = [(f["drawable_wait_ms"], f["post_gpu_ms"]) for f in measured if "post_gpu_ms" in f]
    prior = [f["previous_draw"] for f in measured]
    slow = sum(f["dispatch_ms"] >= period/2 for f in measured)
    counts = dict(windows=1, measured=len(measured), **presentation(visible, period),
                  missing_warmups=sum("post_gpu_ms" not in f for f in frames[:24]),
                  slow_dispatches=slow, slow_entire_window=int(slow == len(measured)),
                  before_encode=sum(p["before_encode_ms"] > 0 for p in prior),
                  wait_overlap_min=sum(p["wait_min_ms"] >= period/2 for p in prior),
                  wait_overlap_max=sum(p["wait_max_ms"] >= period/2 for p in prior))
    assert counts["wait_overlap_min"] <= counts["wait_overlap_max"] <= slow
    if "restart_ms" in trace:
        first = frames[72]
        # A first-draw retry on feedback can only run after this callback.
        clocks = first["first_attempt"]
        restarts[trace["case"]["hz"]].append(clocks)
        counts.update(first_restart_shown=int("post_gpu_ms" in first),
                      restart_overlapped=int(first["previous_draw"]["before_encode_ms"] > 0),
                      completed_before_next=int(clocks["next_enqueue_after_completion_ms"] > 0),
                      receipt_after_next_enqueue=int(clocks["receipt_after_next_enqueue_ms"] > 0),
                      receipt_after_next_gpu=int(clocks["receipt_after_next_gpu_ms"] > 0))
    return counts


def compare():
    wheels, animations, detail = defaultdict(Counter), defaultdict(Counter), {}
    restarts = defaultdict(list)
    for group, name, trace in samples():
        hz = trace["case"]["hz"]
        key = f"{group}/{hz}"
        if "wheel_queued" not in trace:
            updates = observations(trace)
            timings = [(d["drawable_wait"], d["after_gpu"]) for d in updates]
            animations[key].update(windows=1, measured=len(updates), **presentation(timings, 1000/hz))
            continue
        wheels[key].update(inspect_wheel(trace, restarts))
        if group == "ordered-depth" and "1920-shared-120" in name:
            window = report(trace, dispatch=True)
            peak = max(window["steps"], key=lambda f: f["dispatch_ms"])
            detail[name] = dict(**window["measured_dispatch"],
                                p95_dispatch=window["measured"]["p95_ms"]["dispatch"],
                                p95_enqueue_to_screen=window["measured"]["p95_ms"]["queue_to_screen"],
                                peak_step=peak["step"], peak_ms=round(peak["dispatch_ms"], 4),
                                peak_prior_ms={k: round(v, 4) for k, v in peak["previous_draw"].items()})
    assert len(detail) == 4
    assert sum(g["windows"] for g in wheels.values()) == 160
    assert sum(g["windows"] for g in animations.values()) == 36
    assert len(restarts[120]) == len(restarts[60]) == 16
    ranges = {str(hz): {field: [round(f([r[field] for r in clocks]), 3) for f in (min, median, max)]
                        for field in clocks[0]} for hz, clocks in restarts.items()}
    return dict(wheel=wheels, animation=animations, shared_1080p=detail,
                restart_min_median_max_ms=ranges)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions to regrade trace receipts.")
    result = compare()
    assert json.loads((HERE / "results.json").read_text()) == result, "Changed dispatch comparison"
    print("Reproduced 160 wheel windows and 36 animation windows")
