"""Measure 24 Metal lenses at 1080p and one point smaller, in both launch orders."""
import argparse
import json
from pathlib import Path

from frame_study import capture_case, check_pacing, environment, grade, p95


def sequence():
    cells = [(width, hz) for width in (1920, 1918) for hz in (60, 120)]
    for order, cases, builds in (("forward", cells, ("before", "after")),
                                ("reverse", reversed(cells), ("after", "before"))):
        for width, hz in cases:
            for build in builds:
                yield f"{order}-{width}-{hz}-{build}.json", order, width, hz, build


def measure(trace, width, hz, build):
    check_pacing(trace, "standard")
    stats = grade(trace, width, 24, "independent", hz)
    rows = [d for d in trace["drawables"] if -d["x"] / trace["scale"] > 24]
    shapes = {(d["lenses"], d["copies"], d["copied_pixels"]) for d in rows}
    assert len(shapes) == 1, "Backdrop work changed during the run"
    lenses, copies, pixels = shapes.pop()
    assert lenses == 24 and 0 < pixels <= copies * width * stats["height"]
    if width == 1918:
        assert copies == (24 if build == "before" else 8)
        assert pixels == copies * width * stats["height"], "Expected full-size snapshots"
    else:
        assert copies == 8
    return dict(**stats, copies=copies, pixels_per_submission=pixels,
                drawable_wait_p95_ms=p95([d["drawable_wait_ms"] for d in rows]))


def verify(root):
    conditions = control_pixels = None
    runs = []
    for name, order, width, hz, build in sequence():
        trace = json.loads((root / name).read_text())
        if conditions is None:
            conditions = environment(trace)
        assert conditions == environment(trace), f"Display or GPU changed in {name}"
        stats = measure(trace, width, hz, build)
        if width == 1920:
            if control_pixels is None:
                control_pixels = stats["pixels_per_submission"]
            assert stats["pixels_per_submission"] == control_pixels, "1080p control changed"
        runs.append(dict(order=order, build=build, **stats))
    return dict(conditions=conditions, warmup_updates=24, idle_ms=1000, runs=runs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--capture", nargs=2, type=Path, metavar=("BEFORE", "AFTER"))
    action.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    if args.capture:
        probes = dict(zip(("before", "after"), (p.resolve(strict=True) for p in args.capture), strict=True))
        args.root.mkdir(parents=True, exist_ok=False)
        for name, _, width, hz, build in sequence():
            print(f"Capturing {name}", flush=True)
            capture_case(args.root / name, probes[build], width, 24, "independent", hz)
    report = verify(args.root)
    dest = args.root / "results.json"
    if args.check_recorded:
        assert json.loads(dest.read_text()) == report
    else:
        dest.write_text(json.dumps(report, indent=2) + "\n")
    print(f"Verified {len(report['runs'])} Metal window size studies")


if __name__ == "__main__":
    main()
