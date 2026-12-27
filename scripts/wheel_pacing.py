"""Compare confirmed redraws in both orders during a stream of local AppKit wheel events."""
import argparse
import json
from pathlib import Path

from frame_study import capture_case, check_pacing, environment, grade, p95, timestamp


def sequence():
    cases = [(w, mode, hz) for w, mode in [(1920, "independent"), (3840, "shared"), (3840, "independent")]
             for hz in (60, 120)]
    for order, cells, builds in [("forward", cases, ("before", "after")),
                                ("reverse", reversed(cases), ("after", "before"))]:
        for width, mode, hz in cells:
            for build in builds:
                name = f"{order}-{width}-{mode}-{hz}-{build}.json"
                yield name, order, width, mode, hz, build


def measure(trace, width, mode, hz):
    check_pacing(trace, "confirmed")
    result = grade(trace, width, 24, mode, hz, wheel=True)
    starts = {i: t for i, t, _ in trace["updates"]}
    wheels = trace["wheel_queued"]
    assert [i for i, _ in wheels] == list(starts), "Missing or reordered wheel dispatch"
    queued = dict(wheels)
    for i, t in wheels:
        assert timestamp(t) and t <= starts[i] and (i == 1 or starts[i-1] < t), "Overlapping wheel events"
    assert trace["end"] - starts[144] >= 2490, "Missing post-input idle window"

    # Do not attribute an older submission to the newest input event.
    # The encoded image X identifies the scene, including any repeated draws.
    first, seen = {}, set()
    duplicates = []
    positions = set()
    for d in trace["drawables"]:
        i = -d["x"] / trace["scale"]
        if i <= 24:
            continue
        positions.add((d["lenses"], d["copies"], d["copied_pixels"]))
        if i in seen:
            duplicates.append(d)
        seen.add(i)
        if d.get("presented"):
            first[i] = min(d["presented"], first.get(i, float("inf")))
    assert len(positions) == 1, "Backdrop workload changed"
    assert len(duplicates) == result["submissions"] - len(seen)
    lenses, copies, pixels = positions.pop()
    return dict(**result, lenses=lenses, copies=copies, pixels_per_draw=pixels,
                repeated=len(duplicates), repeated_gpu_ms=round(sum(d["gpu_ms"] for d in duplicates), 3),
                endpoint_repeats=sum(-d["x"] / trace["scale"] == 144 for d in duplicates),
                queue_to_handler_p95_ms=p95([starts[i]-queued[i] for i in starts if i > 24]),
                queue_to_screen_p95_ms=p95([stamp-queued[i] for i, stamp in first.items()]))


def verify(root):
    runs, conditions, work = [], None, {}
    for name, order, width, mode, hz, build in sequence():
        trace = json.loads((root / name).read_text())
        if conditions is None:
            conditions = environment(trace)
        assert conditions == environment(trace), f"Changed environment in {name}"
        row = measure(trace, width, mode, hz)
        counts = (row["lenses"], row["copies"], row["pixels_per_draw"])
        assert work.setdefault((width, mode), counts) == counts, f"Changed work per draw in {name}"
        runs.append(dict(order=order, build=build, **row))
    return dict(conditions=conditions, warmup_updates=24, idle_ms=1000, runs=runs)


def capture_run(path, binary, width, mode, hz):
    # Retry only a positively identified interruption. Preserve any genuine
    # performance miss, missing callback or failed presentation for grading.
    for attempt in range(2):
        try:
            capture_case(path, binary, width, 24, mode, hz, "confirmed", wheel=True)
            return
        except InterruptedError as error:
            if attempt:
                raise
            print(f"{error}. Retrying in a new window.", flush=True)
            path.unlink()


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
        for name, _, width, mode, hz, build in sequence():
            print(f"Capturing {name}", flush=True)
            capture_run(args.root / name, probes[build], width, mode, hz)
    report = verify(args.root)
    dest = args.root / "results.json"
    if args.check_recorded:
        assert json.loads(dest.read_text()) == report
    else:
        dest.write_text(json.dumps(report, indent=2) + "\n")
    print(f"Verified {len(report['runs'])} Metal wheel studies")


if __name__ == "__main__":
    main()
