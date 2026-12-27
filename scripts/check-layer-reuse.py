"""Check Metal display-link reuse across ordinary AppKit layer requests."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from paired_frames import check_focus
from frame_study import capture_case, check_pacing, environment, grade, p95, timestamp


def measure(trace, hz, *, recreate=False, queued=False, ordered=False, width=1920, mode="independent"):
    """Resource counts span all 144 requests. Timing omits the first 24."""
    check_pacing(trace, "standard")
    result = grade(trace, width, 24, mode, hz, wheel=True)
    starts = {i: t for i, t, _ in trace["updates"]}
    wheels = trace["wheel_queued"]
    assert [i for i, _ in wheels] == list(starts), "Missing or reordered wheel events"
    for i, t in wheels:
        assert timestamp(t) and t <= starts[i] and (i == 1 or starts[i-1] < t), "Invalid wheel timing"
    assert trace["end"] - starts[144] >= 2490, "Incomplete post-wheel idle window"
    assert not result["idle_submissions"], "Submitted during the last idle second"
    assert result["presented"] == result["updates"], "A measured scene never reached the display"

    # A skip (zero) may have another drawable of the same scene. A missing
    # callback leaves order unknowable, even on a repeated or warm-up frame.
    first, transactions, work = {}, set(), set()
    last = 0
    for row in trace["drawables"]:
        assert "presented" in row, "Missing presentation callback"
        assert row["encoded"] >= last, "Reordered submissions"
        last = row["encoded"]
        assert type(row.get("transaction")) is bool, "Missing presentation path"
        work.add((row["copies"], row["copied_pixels"]))
        i = -row["x"] / trace["scale"]
        if i > 24:
            if row["transaction"]:
                transactions.add(i)
            if row["presented"]:
                first[i] = min(first.get(i, float("inf")), row["presented"])
    assert len(work) == 1, "Backdrop work changed during the run"
    copies, pixels = work.pop()
    if ordered or queued:
        assert not recreate and not any(d["transaction"] for d in trace["drawables"]), "Expected queued draws"
    else:
        assert transactions, "No measured layer transaction"

    # Count actual creations and drops, not the expected count inferred from
    # setNeedsDisplay calls. AppKit can coalesce multiple requests.
    layer = trace.get("layer")
    assert isinstance(layer, dict), "Missing layer counters"
    for name in ("requests", "callbacks", "created", "dropped", "live_start", "live_end"):
        assert type(layer.get(name)) is int and layer[name] >= 0, f"Invalid layer counter {name}"
    assert layer["requests"] == len(wheels), "Layer request rejected"
    if ordered:
        assert not queued and layer["callbacks"] == 0, "Unexpected AppKit callback during ordered input"
    else:
        assert layer["callbacks"] > 0, "No layer callbacks"
    assert layer["callbacks"] >= sum(d["transaction"] for d in trace["drawables"]), "Missing layer callbacks"
    assert layer["live_start"] == layer["live_end"] == 1, "Expected one live display link"
    expected = layer["callbacks"] if recreate else 0
    assert layer["created"] == layer["dropped"] == expected, "Unexpected display-link churn"

    enqueued = dict(wheels)
    return dict(**result, layer=layer, transaction_scenes=len(transactions),
                copies=copies, pixels_per_draw=pixels,
                queue_to_handler_p95_ms=p95([starts[i]-enqueued[i] for i in first]),
                queue_to_screen_p95_ms=p95([t-enqueued[i] for i, t in first.items()]))


def verify(after, before=None, *, queued=False, ordered=False):
    runs, conditions, work = [], None, None
    after_policy = "ordered" if ordered else "queued" if queued else "reuse"
    for policy, paths in (("recreate", before), (after_policy, after)):
        if paths is None:
            continue
        for hz, path in zip((60, 120), paths, strict=True):
            raw = path.read_text()
            trace = json.loads(raw)
            try:
                current = environment(trace)
                result = measure(trace, hz, recreate=policy == "recreate",
                                 queued=policy == "queued", ordered=policy == "ordered")
            except (AssertionError, KeyError, TypeError, ValueError) as error:
                raise ValueError(f"{path}: {str(error) or 'invalid frame study'}") from error
            if conditions is None:
                conditions = current
            assert current == conditions, f"Environment changed in {path}"
            workload = result["copies"], result["pixels_per_draw"]
            if work is None:
                work = workload
            assert workload == work, "Backdrop work differs between traces"
            runs.append(dict(policy=policy, trace_sha256=sha256(raw.encode()).hexdigest(), **result))
    return dict(conditions=conditions, warmup_updates=24, idle_ms=1000, runs=runs)


def capture(after, before, binary, reverse, *, queued=False, ordered=False):
    binary = binary.resolve(strict=True)
    paths = after + (before or [])
    if len(set(paths)) != len(paths) or any(p.exists() for p in paths):
        raise ValueError("Use distinct new trace paths")
    for index in ((1, 0) if reverse and not before else (0, 1)):
        hz = (60, 120)[index]
        policies = [(after[index], "ordered" if ordered else "queued" if queued else "1")]
        if before:
            policies.insert(0, (before[index], "recreate"))
            if bool(index) != reverse:
                policies.reverse()
        for path, layer in policies:
            path.parent.mkdir(exist_ok=True, parents=True)
            print(f"Capturing {path}", flush=True)
            capture_case(path, binary, 1920, 24, "independent", hz, wheel=True, layer=layer)
            check_focus(path)


def require_rate(report, percent):
    """A slow producer can present every step and still miss the requested cadence."""
    if not 0 < percent <= 100:
        raise ValueError("Rate percentage must be in (0, 100]")
    errors = []
    for run in report["runs"]:
        hz = run["target_hz"]
        for key in ("update_hz", "delivered_hz"):
            if not run[key] >= hz * percent / 100:
                errors.append(f"{run['policy']} {hz} Hz {key}={run[key]}")
    if errors:
        raise ValueError(f"Below {percent:g}% of requested cadence: " + ", ".join(errors))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    if not __debug__:
        parser.error("Run without -O to validate the frame study")
    parser.add_argument("after", type=Path, nargs=2, help="Candidate traces at 60 then 120 Hz")
    parser.add_argument("--before", type=Path, nargs=2, help="GLASS_FRAME_LAYER=recreate at 60 then 120 Hz")
    parser.add_argument("--capture", type=Path, metavar="PROBE")
    parser.add_argument("--reverse", action="store_true", help="Reverse paired launch order, or rates if unpaired")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--ordered", action="store_true", help="Require input wakes on the regular display queue")
    mode.add_argument("--queued", action="store_true", help="Test reuse with queued presentation instead of transactions")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--output", type=Path)
    action.add_argument("--check-recorded", type=Path)
    parser.add_argument("--min-rate-percent", type=float,
                        help="Check both updated and displayed rates as a percentage of each target")
    args = parser.parse_args()
    if args.min_rate_percent is not None and not 0 < args.min_rate_percent <= 100:
        parser.error("Use a --min-rate-percent above zero and at most 100")
    if args.capture:
        if args.check_recorded or (args.output and args.output.exists()):
            parser.error("Capture needs fresh paths and an optional new --output")
        capture(args.after, args.before, args.capture, args.reverse, queued=args.queued, ordered=args.ordered)
    elif args.reverse:
        parser.error("Use --reverse with --capture")
    report = verify(args.after, args.before, queued=args.queued, ordered=args.ordered)
    if args.check_recorded:
        assert report == json.loads(args.check_recorded.read_text()), "Recorded layer study differs"
    elif args.output:
        with args.output.open("x") as output:
            print(json.dumps(report, indent=2), file=output)
    else:
        print(json.dumps(report, indent=2))
    # Preserve the measured trace and ordinary report even on a cadence miss.
    if args.min_rate_percent is not None:
        try:
            require_rate(report, args.min_rate_percent)
        except ValueError as error:
            raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
