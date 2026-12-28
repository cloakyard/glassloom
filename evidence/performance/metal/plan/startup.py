"""Isolate the first visible position at 1080p and 120 Hz with both launch orders."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / "scripts"))
from ordered_depth import measure
from ordered_wheel import capture_run
from paired_frames import paired_cases, run_study, verify_runs


def sequence():
    for trial in range(1, 4):
        cases = [(1920, mode, 120) for mode in ("independent", "shared")]
        for filename, order, *case in paired_cases(cases):
            yield f"{trial}-{filename}", order, *case


def verify(root):
    def grade(trace, width, mode, hz):
        return measure(trace, width, mode, hz, 3, fixed=True)

    report = verify_runs(root, sequence, grade)
    for mode in ("independent", "shared"):
        assert len({r["pixels_per_draw"] for r in report["runs"] if r["mode"] == mode}) == 1
    return report


if __name__ == "__main__":
    report = run_study(__doc__, sequence, capture_run, verify)
    for build in ("before", "after"):
        for order in ("forward", "reverse"):
            rows = [r for r in report["runs"] if r["build"] == build and r["order"] == order]
            assert len(rows) == 6
            print(f"{build} {order} · step 1 shown {sum(r['first_visible_step']==1 for r in rows)}/{len(rows)} · "
                  f"{sum(r['warmup_missing'] for r in rows)} warmup misses · "
                  f"{sum(r['delivery_complete'] for r in rows)}/{len(rows)} complete after warmup")
