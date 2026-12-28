"""Compare Metal presentation work when animation advances slower than the display."""
import os
from statistics import median

from buffering import presentation_stages
from frame_study import capture_case, check_pacing, grade, misses_latency
from paired_frames import paired_cases, run_study, verify_runs


def sequence():
    return paired_cases([(width, mode, hz) for width, mode in (
        (1920, "independent"), (3840, "shared"), (1920, "opaque")
    ) for hz in (60, 120)])


def capture_run(path, binary, width, mode, hz):
    if "GLASS_BUTTON_DEFER_REPEATS" in os.environ:
        raise ValueError("Unset GLASS_BUTTON_DEFER_REPEATS to use normal GPUI refreshes")
    capture_case(path, binary, width, 24, mode, hz)


def measure(trace, width, mode, hz):
    stats = grade(trace, width, 24, mode, hz)
    check_pacing(trace, "standard")
    assert not stats["idle_submissions"], "Unexpected GPU work in the final idle second"
    assert "metal_link" not in trace and "layer" not in trace, "Expected normal display callbacks"
    starts = {i: t for i, t, _ in trace["updates"]}
    seen, shown, work = set(), set(), set()
    repeats = warm_repeats = 0
    gpu = repeat_gpu = last = 0
    for row in trace["drawables"]:
        assert row.get("transaction") is False
        assert not {"link_tick", "link_target", "link_deadline", "policy"}.intersection(row)
        assert "presented" in row, "Missing presentation callback"
        work.add((row["lenses"], row["copies"], row["copied_pixels"]))
        step = int(-row["x"] / trace["scale"])
        assert last <= row["encoded"] and (step == 144 or row["encoded"] < starts[step+1]), "Reordered encoding"
        last = row["encoded"]
        if row["presented"] > 0:
            shown.add(step)
        if step in seen:
            repeat_gpu += row["gpu_ms"]
            if step <= 24:
                warm_repeats += 1
            else:
                repeats += 1
        gpu += row["gpu_ms"]
        seen.add(step)
    missing = sorted(set(range(25, 145)) - shown)
    assert not missing, f"Missing measured positions: {missing}"
    warmup_missing = sorted(set(range(1, 25)) - shown)
    assert not warmup_missing, f"Missing warmup positions: {warmup_missing}"
    assert len(work) == 1, "Backdrop workload changed within the trial"
    lenses, copies, pixels = work.pop()
    return dict(**stats, lenses=lenses, copies=copies, pixels_per_draw=pixels,
                warmup_repeats=warm_repeats, repeats=repeats,
                total_gpu_ms=round(gpu, 3), repeated_gpu_ms=round(repeat_gpu, 3),
                stages=presentation_stages(trace, 3, stats["presented"]))


def verify(root):
    report = verify_runs(root, sequence, measure)
    runs = report["runs"]
    for a, b in zip(runs[::2], runs[1::2], strict=True):
        assert a["pixels_per_draw"] == b["pixels_per_draw"], "Backdrop transfer changed"

    def repeats(build, hz):
        return sum(r["repeats"] + r["warmup_repeats"] for r in runs
                   if r["build"] == build and r["target_hz"] == hz)
    assert repeats("after", 60) < repeats("before", 60), "No reduction at 60 Hz"
    assert repeats("after", 120) <= repeats("before", 120), "More repeats at 120 Hz"
    return report


if __name__ == "__main__":
    rows = run_study(__doc__, sequence, capture_run, verify)["runs"]
    for hz in (60, 120):
        for build in ("before", "after"):
            group = [r for r in rows if r["target_hz"] == hz and r["build"] == build]
            print(f"{hz} Hz {build} · {sum(r['warmup_repeats'] for r in group)} warmup repeats · "
                  f"{sum(r['repeats'] for r in group)} measured repeats · "
                  f"{sum(r['total_gpu_ms'] for r in group):.2f} ms GPU including warmup · "
                  f"median p95 {median(r['latency_p95_ms'] for r in group):.2f} ms · "
                  f"{sum(not misses_latency(r) for r in group)}/{len(group)} within budget · "
                  f"{sum(r['idle_submissions'] for r in group)} idle submissions")
