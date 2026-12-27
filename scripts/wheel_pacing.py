"""Compare confirmed redraws in both orders during a stream of local AppKit wheel events."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from frame_study import capture_case, check_pacing, environment, grade, misses_latency, p95, timestamp


def sequence():
    cases = [(w, mode, hz) for w, mode in [(1920, "independent"), (3840, "shared"), (3840, "independent")]
             for hz in (60, 120)]
    for order, cells, builds in [("forward", cases, ("before", "after")),
                                ("reverse", reversed(cases), ("after", "before"))]:
        for width, mode, hz in cells:
            for build in builds:
                name = f"{order}-{width}-{mode}-{hz}-{build}.json"
                yield name, order, width, mode, hz, build


def probe_hashes(probes):
    hashes = {build: sha256(path.read_bytes()).hexdigest() for build, path in probes.items()}
    if hashes["before"] == hashes["after"]:
        raise ValueError("The two wheel probes are identical")
    return hashes


def receipt(path, digest):
    # Read as text so a checkout with CRLF can also verify the archive.
    return dict(name=path.name, probe_sha256=digest, trace_sha256=sha256(path.read_text().encode()).hexdigest())


def check_receipts(root):
    receipts = json.loads((root / "captures.json").read_text())
    builds = {}
    for item, (name, *_, build) in zip(receipts, sequence(), strict=True):
        digest = item["probe_sha256"]
        builds.setdefault(build, digest)
        assert len(digest) == 64 and digest == builds[build], "Probe changed during capture"
        assert item == receipt(root / name, digest), f"Trace or launch order changed at {name}"
    assert builds["before"] != builds["after"], "The two wheel probes are identical"
    return builds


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
    first, encoded = {}, {}
    duplicates = []
    positions = set()
    previous = 0
    for d in trace["drawables"]:
        assert d["transaction"] is False, "Transaction presentation changed repeat scheduling"
        assert d["encoded"] >= previous, "Out-of-order submissions"
        previous = d["encoded"]
        i = -d["x"] / trace["scale"]
        if i <= 24:
            continue
        positions.add((d["lenses"], d["copies"], d["copied_pixels"]))
        if i in encoded:
            duplicates.append(d)
        encoded.setdefault(i, d["encoded"])
        if d.get("presented"):
            first[i] = min(d["presented"], first.get(i, float("inf")))
    assert len(positions) == 1, "Backdrop workload changed"
    assert len(duplicates) == result["submissions"] - len(encoded)
    lenses, copies, pixels = positions.pop()

    # Compare the same 119 intervals at each stage. Keep missing submissions
    # in the report, even if this leaves too few timestamps to measure a gap.
    def longest(times):
        return round(max(times[i]-times[i-1] for i in range(26, 145)), 3) if len(times) == 120 else None

    return dict(**result, lenses=lenses, copies=copies, pixels_per_draw=pixels,
                longest_dispatch_interval_ms=longest({i: t for i, t in wheels if i > 24}),
                longest_handler_interval_ms=longest({i: t for i, t in starts.items() if i > 24}),
                longest_encode_interval_ms=longest(encoded),
                repeated=len(duplicates), repeated_gpu_ms=round(sum(d["gpu_ms"] for d in duplicates), 3),
                endpoint_repeats=sum(-d["x"] / trace["scale"] == 144 for d in duplicates),
                queue_to_handler_p95_ms=p95([starts[i]-queued[i] for i in starts if i > 24]),
                queue_to_screen_p95_ms=p95([stamp-queued[i] for i, stamp in first.items()]))


def verify(root):
    builds = check_receipts(root)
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
    return dict(conditions=conditions, probes=builds, warmup_updates=24, idle_ms=1000, runs=runs)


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
        hashes = probe_hashes(probes)
        receipts = []
        args.root.mkdir(parents=True, exist_ok=False)
        for name, _, width, mode, hz, build in sequence():
            print(f"Capturing {name}", flush=True)
            capture_run(args.root / name, probes[build], width, mode, hz)
            receipts.append(receipt(args.root / name, hashes[build]))
        assert hashes == probe_hashes(probes), "Probe changed during capture"
        (args.root / "captures.json").write_text(json.dumps(receipts, indent=2) + "\n")
    report = verify(args.root)
    dest = args.root / "results.json"
    if args.check_recorded:
        assert json.loads(dest.read_text()) == report
    else:
        dest.write_text(json.dumps(report, indent=2) + "\n")
    print(f"Verified {len(report['runs'])} Metal wheel studies")
    for hz in (60, 120):
        for build in ("before", "after"):
            runs = [r for r in report["runs"] if r["target_hz"] == hz and r["build"] == build]
            repeats = sum(r["repeated"] for r in runs)
            late = sum(r["estimated_missed_slots"] for r in runs)
            within = sum(not misses_latency(r) for r in runs)
            print(f"{hz} Hz {build} · {repeats} repeats · {late} estimated missed intervals · "
                  f"{within}/{len(runs)} within p95 latency budget")


if __name__ == "__main__":
    main()
