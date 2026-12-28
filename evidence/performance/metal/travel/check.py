"""Capture or regrade moving circular lenses under scripted AppKit wheel input."""
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "scripts"))
from frame_study import capture_case, check_pacing, environment, grade, misses_latency, p95
from paired_frames import check_receipts, paired_cases, run_study


def sequence():
    return paired_cases([(width, "independent", hz) for width in (1920, 3840) for hz in (120, 60)])


def capture(path, binary, width, mode, hz):
    env = dict(os.environ, GLASS_FRAME_DRAWABLES="3", GLASS_FRAME_PACING="standard",
               GLASS_FRAME_WHEEL="1", GLASS_FRAME_LAYER="ordered", GLASS_FRAME_LINK="0",
               GLASS_EXP_PRESENT="default")
    subprocess.run([binary, "--frame-study", path.resolve(), str(width), "24", mode, str(hz)],
                   env=env, check=True, timeout=40, cwd=ROOT)
    trace = json.loads(path.read_text())
    if trace.get("interrupted"):
        raise InterruptedError(path.name)
    trace["case"] = dict(width=width, count=24, mode=mode, hz=hz)
    path.write_text(json.dumps(trace, separators=(",", ":")) + "\n")


def capture_current(path, binary, width, mode, hz):
    assert mode == "independent"
    capture_case(path, binary, width, 24, "travel", hz, wheel=True, layer="ordered")


def measure(trace, width, mode, hz):
    stats = grade(trace, width, 24, mode, hz, wheel=True)
    check_pacing(trace, "standard", limit=3)
    assert trace["layer"] == dict(requests=144, callbacks=0, created=0, dropped=0, live_start=1, live_end=1)
    starts = {i: time for i, time, _ in trace["updates"]}
    assert [i for i, _ in trace["wheel_queued"]] == list(starts)
    queued = dict(trace["wheel_queued"])
    assert all(0 <= t <= starts[i] and (i == 1 or starts[i - 1] < t) for i, t in queued.items())
    assert trace["end"] - starts[144] >= 2490
    first, cycle = {}, {}
    previous = 0
    for row in trace["drawables"]:
        if mode == "travel":
            assert "policy" not in row, "Unexpected experimental presentation policy"
        else:
            assert row["policy"] == "default"
        assert row["transaction"] is False and "presented" in row
        step = int(-row["x"] / trace["scale"])
        assert previous <= row["encoded"] and (step == 144 or row["encoded"] < starts[step + 1])
        previous = row["encoded"]
        # At 2x each wheel event shifts the grid by one device pixel.
        # The same mip alignment repeats every 16 steps, across both launch
        # orders and all endpoint retries.
        work = [row["copies"], row["copied_pixels"]]
        assert cycle.setdefault(step % 16, work) == work, (step, work, cycle)
        if row["presented"] and (step not in first or row["presented"] < first[step]["presented"]):
            first[step] = row
    assert len(cycle) == 16
    visible = {i: r for i, r in first.items() if i > 24}
    assert len(visible) == stats["presented"]
    copies, pixels = zip(*(cycle[i % 16] for i in range(25, 145)))
    return dict(**stats, cycle=[cycle[i] for i in range(16)],
                missing_warmups=sorted(set(range(1, 25)) - first.keys()),
                missing_steps=sorted(set(range(25, 145)) - visible.keys()),
                planned_copies=sum(copies), planned_pixels=sum(pixels),
                first_gpu_ms=round(sum(row["gpu_ms"] for row in visible.values()), 4),
                first_gpu_p95_ms=p95([row["gpu_ms"] for row in visible.values()]),
                queue_to_screen_p95_ms=p95([r["presented"] - queued[i] for i, r in visible.items()]),
                post_gpu_p95_ms=p95([r["presented"] - r["gpu_end"] for r in visible.values()]),
                within_budget=len(visible) == 120 and not misses_latency(stats))


def verify(folder, *, radial=False, same_plan=False):
    assert not (radial and same_plan)
    hashes = check_receipts(folder, sequence)
    runs, cycles, conditions = [], {}, None
    for name, order, width, mode, hz, build in sequence():
        data = json.loads((folder / name).read_text())
        if conditions is None:
            conditions = environment(data)
        assert environment(data) == conditions, name
        r = measure(data, width, "travel" if same_plan else mode, hz)
        cycle = r.pop("cycle")
        assert cycles.setdefault(f"{width}-{build}", cycle) == cycle, name
        runs.append(dict(order=order, build=build, **r))
    # At each step compare the live transfer to the independently
    # rendered high-contrast offscreen motion matrix, including retries.
    study = Path(__file__).resolve().parent
    baseline = json.loads((study / "offscreen/circles.json").read_text())
    chart = baseline
    if radial or same_plan:
        chart = json.loads((study.parent / "radial/offscreen/circles.json").read_text())
        assert chart.keys() == baseline.keys()
        for name, case in chart.items():
            assert case["max_rgb_error"] == 0 and case["lenses"] == baseline[name]["lenses"]
            assert 0 < case["pixels"] <= baseline[name]["pixels"], name
            assert 0 < case["passes"] <= baseline[name]["passes"], name
    summary = []
    for width in (1920, 3840):
        keys = ["grid", *(f"move-{i}" for i in range(1, 16))]
        reference = [chart[f"{width}x{width * 9 // 16}-{k}"] for k in keys]
        assert cycles[f"{width}-after"] == [[r["passes"], r["pixels"]] for r in reference]
        if same_plan:
            assert cycles[f"{width}-before"] == cycles[f"{width}-after"], "Changed transfer schedule"
        if radial:
            earlier = [baseline[f"{width}x{width * 9 // 16}-{k}"] for k in keys]
            assert cycles[f"{width}-before"] == [[r["passes"], r["pixels"]] for r in earlier]
            assert sum(r["passes"] for r in reference) < sum(r["passes"] for r in earlier)
            assert sum(r["pixels"] for r in reference) < sum(r["pixels"] for r in earlier)
        for build in ("before", "after"):
            group = [r for r in runs if r["width"] == width and r["build"] == build]
            assert len(group) == 4
            medians = {key: round(median(r[key] for r in group), 4)
                       for key in ("first_gpu_ms", "first_gpu_p95_ms", "queue_to_screen_p95_ms")}
            summary.append(dict(width=width, build=build, updates=sum(r["presented"] for r in group),
                                copies=group[0]["planned_copies"], pixels=group[0]["planned_pixels"],
                                **medians))
    return dict(conditions=conditions, probes=hashes, cycles=cycles, summary=summary, runs=runs)


if __name__ == "__main__":
    report = run_study(__doc__, sequence, capture, verify, experiments=[
        ("--same-plan", capture_current, lambda root: verify(root, same_plan=True),
         "Use the standard travel fixture and require identical per-position work in both builds"),
        ("--radial", capture, lambda root: verify(root, radial=True),
         "Check the tighter circle transfers against both offscreen schedules"),
    ])
    for row in report["summary"]:
        print(row)
