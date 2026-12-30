"""Compare first-change samples and presentation receipts after three seconds of rest."""
import json
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / "scripts"))
from frame_study import capture_case, environment, p95
from paired_frames import check_receipts, paired_cases, run_study
from presentation_trace import inspect, summarize, window_restart


def sequence():
    return paired_cases([(1920, mode, hz) for mode in ("plain", "sampled") for hz in (120, 60)])


def capture(path, probe, width, mode, hz):
    capture_case(path, probe, width, 24, "travel-shared", hz, wheel=True, layer="ordered",
                 restart_ms=3000, window_stream=mode == "sampled")


def measure(trace, mode, hz, build, costs):
    assert trace["case"] == dict(width=1920, count=24, mode="travel-shared", hz=hz)
    assert trace["restart_ms"] == 3000 and trace["max_hz"] == 120
    assert trace["screen_width"] >= 1920 and trace["screen_height"] >= 1080
    assert ("window_samples" in trace) == (mode == "sampled")
    frames = inspect(trace)
    gap = frames[72]["enqueued"] - frames[71]["handled"]
    # A coalesced timer can fire just beyond 5% slack. Retain and
    # identify those windows rather than selecting faster restarts.
    assert 3000 <= gap < 3300
    assert trace["end"] - frames[-1]["handled"] >= 2490
    previous = first = None
    for row in trace["drawables"]:
        assert row["limit"] == 3 and row["encoded"] < trace["end"] - 1000
        if first is None and row["x"] == -146:
            first = row
            assert previous["x"] == -144 and first["encoded"] - previous["encoded"] > 1000
        assert row["transaction"] is (build == "after" and row is first)
        phase = int(-row["x"] / 2) % 16
        workload = row["lenses"], row["copies"], row["copied_pixels"]
        assert costs.setdefault(phase, workload) == workload
        previous = row
    assert first and "queue_to_screen_ms" in frames[71] and "queue_to_screen_ms" in frames[-1]
    measured = frames[24:]
    shown = [f for f in measured if "queue_to_screen_ms" in f]
    resumed = next(f for f in shown if f["step"] >= 73)
    t = frames[72]["enqueued"]
    row = dict(mode=mode, hz=hz, build=build, gap_ms=round(gap, 3),
               beyond_five_percent=gap >= 3150,
               first_gpu_ms=round(first["gpu_end"]-t, 3), first_step=resumed["step"],
               first_ms=round(resumed["enqueued"]-t+resumed["queue_to_screen_ms"], 3),
               warmup_missing=summarize(frames[:24])["missing"], missing=summarize(measured)["missing"],
               shown=len(shown), idle=0, repeats=sum(max(0, f["submissions"]-1) for f in frames),
               update_p95_ms=p95([f["queue_to_screen_ms"]-f["dispatch_ms"] for f in shown]))
    if mode == "sampled":
        row["window"] = window_restart(trace, frames)
    return row


def verify(root):
    probes = check_receipts(root, sequence)
    conditions, runs, costs = None, {}, {}
    for name, _, _, mode, hz, build in sequence():
        trace = json.loads((root/name).read_text())
        conditions = conditions or environment(trace)
        assert environment(trace) == conditions
        runs[name] = measure(trace, mode, hz, build, costs)
    assert len(costs) == 16
    groups = {}
    for mode in ("plain", "sampled"):
        for build in ("before", "after"):
            group = [r for r in runs.values() if r["mode"] == mode and r["build"] == build]
            groups[f"{mode}-{build}"] = dict(
                presented=sum(r["shown"] for r in group),
                first_presented=sum(r["first_step"] == 73 for r in group),
                first_sampled=sum(r["window"]["sample_step"] == 73 for r in group) if mode == "sampled" else None,
                median_ms=round(median(r["first_ms"] for r in group), 3),
                repeats=sum(r["repeats"] for r in group))
    return dict(conditions=conditions, probes=probes, groups=groups, runs=runs)


if __name__ == "__main__":
    result = run_study(__doc__, sequence, capture, verify)
    print(json.dumps(result["groups"], indent=2))
