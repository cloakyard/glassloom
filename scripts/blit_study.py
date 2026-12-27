"""Measure Metal backdrop transfers at 1080p and 4K and one point smaller."""
from buffering import presentation_stages
from frame_study import capture_case, check_pacing, grade, misses_latency
from paired_frames import paired_cases, run_study, verify_runs


def sequence():
    return paired_cases([(width, mode, hz) for width in (1920, 1918, 3840, 3838)
                         for mode in ("independent", "shared") for hz in (60, 120)])


def capture_run(path, binary, width, mode, hz):
    capture_case(path, binary, width, 24, mode, hz)


def measure(trace, width, mode, hz):
    check_pacing(trace, "standard")
    stats = grade(trace, width, 24, mode, hz)
    shapes = {(d["lenses"], d["copies"], d["copied_pixels"]) for d in trace["drawables"]}
    assert len(shapes) == 1, "Backdrop workload changed during capture"
    lenses, copies, pixels = shapes.pop()
    assert copies == (8 if mode == "independent" else 3), "Snapshot grouping changed"
    stages = presentation_stages(trace, 3, stats["presented"])
    return dict(**stats, lenses=lenses, copies=copies, pixels_per_draw=pixels, stages=stages)


def verify(root):
    report = verify_runs(root, sequence, measure)
    runs = report["runs"]
    for a, b in zip(runs[::2], runs[1::2], strict=True):
        before, after = (a, b) if a["build"] == "before" else (b, a)
        old, new = before["pixels_per_draw"], after["pixels_per_draw"]
        if a["width"] == 3840:
            assert old == new, "Aligned 4K control changed"
        else:
            assert new < old, "No reduction on unaligned input"
            if a["width"] in (1918, 3838):
                assert old == a["width"] * a["height"] * a["copies"], "Expected full snapshots"
    return report


if __name__ == "__main__":
    records = run_study(__doc__, sequence, capture_run, verify)["runs"]
    print(f"Verified {len(records)} Metal transfer studies")
    for build in ("before", "after"):
        group = [r for r in records if r["build"] == build]
        within = sum(not misses_latency(r) for r in group)
        print(f"{build} · {within}/{len(group)} within p95 latency budget · "
              f"{sum(r['presented'] for r in group)} updates presented · "
              f"{sum(r['idle_submissions'] for r in group)} idle submissions")
