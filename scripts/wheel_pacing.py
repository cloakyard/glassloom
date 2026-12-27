"""Compare confirmed redraws in both orders during a stream of local AppKit wheel events."""
from frame_study import capture_case, check_pacing, grade, misses_latency, p95, timestamp
from paired_frames import paired_cases, run_study, verify_runs


def sequence():
    cases = [(w, mode, hz) for w, mode in [(1920, "independent"), (3840, "shared"), (3840, "independent")]
             for hz in (60, 120)]
    return paired_cases(cases)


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
    report = verify_runs(root, sequence, measure)
    sizes = {}
    for row in report["runs"]:
        key, size = (row["width"], row["mode"]), row["pixels_per_draw"]
        assert sizes.setdefault(key, size) == size, "Backdrop transfer changed across pacing policies"
    return report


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
    report = run_study(__doc__, sequence, capture_run, verify)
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
