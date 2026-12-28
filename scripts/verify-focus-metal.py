"""Check 24-button presentation in both build orders around the focus change."""
from buffering import presentation_stages, summarize
from frame_study import capture_case, check_pacing, grade
from paired_frames import paired_cases, run_study, verify_runs


def sequence():
    return paired_cases([(width, mode, hz) for width, mode in
                         ((1920, "independent"), (3840, "shared")) for hz in (60, 120)])


def capture(path, binary, width, mode, hz):
    capture_case(path, binary, width, 24, mode, hz)


def measure(trace, width, mode, hz):
    check_pacing(trace, "standard")
    row = grade(trace, width, 24, mode, hz)
    work = {(d["lenses"], d["copies"], d["copied_pixels"]) for d in trace["drawables"]}
    assert len(work) == 1 and all(not d["transaction"] for d in trace["drawables"])
    lenses, copies, pixels = work.pop()
    return dict(**row, lenses=lenses, copies=copies, pixels_per_draw=pixels,
                stages=presentation_stages(trace, 3, row["presented"]))


def verify(folder):
    report = verify_runs(folder, sequence, measure)
    runs = report["runs"]
    for a, b in zip(runs[::2], runs[1::2], strict=True):
        assert a["pixels_per_draw"] == b["pixels_per_draw"], "Different backdrop workload"
    report["summary"] = {f"{build}-{hz}": summarize(
        [r for r in runs if r["target_hz"] == hz and r["build"] == build])
        for build in ("before", "after") for hz in (60, 120)}
    return report


if __name__ == "__main__":
    results = run_study(__doc__, sequence, capture, verify)
    for key, stats in results["summary"].items():
        print(key, stats)
