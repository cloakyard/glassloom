"""Compare drawable depth, startup redraws and presentation policies for ordered wheel input."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess

from frame_study import capture_case, check_pacing, environment, grade, misses_latency, p95, timestamp, warmup_metrics
from paired_frames import check_focus, receipt


VARIANTS = ("scheduled", "timed", "transaction", "flush")
CADENCE_WINDOWS = ((1920, "independent"), (3840, "shared"))
CADENCE_POLICIES = {120: ("default", "pause"), 60: ("default", "pause", "spacing", "phase")}


def cadence_sequence():
    return paired_orders([(width, mode, hz, 3, policy)
                          for width, mode in CADENCE_WINDOWS
                          for hz, policies in CADENCE_POLICIES.items() for policy in policies])


def cadence_metrics(first, hz):
    # Use consecutive first-visible scenes, including gaps across lost updates.
    # These are estimates against the panel maximum, not actual scanout counts.
    times = [first[i]["presented"] for i in sorted(first)]
    gaps = [b-a for a, b in zip(times, times[1:])]
    metrics = dict(gap_error_p95_ms=p95([abs(g-1000/hz) for g in gaps]) if gaps else None)
    if hz == 60:
        # Quantize to the closest tick and combine three or more into one bucket.
        tick_ms = 1000/120
        ticks = [1 if g < 1.5*tick_ms else 2 if g < 2.5*tick_ms else 3 for g in gaps]
        paired = sum(t == 3 and (before == 1 or after == 1)
                     for before, t, after in zip([0]+ticks, ticks, ticks[1:]+[0]))
        metrics.update(short_gaps=ticks.count(1) if gaps else None,
                       nominal_gaps=ticks.count(2) if gaps else None,
                       long_gaps=ticks.count(3) if gaps else None,
                       long_with_short_neighbor=paired if gaps else None)
    return metrics


def fixed_sequence():
    # The normal release probe needs no experimental presentation patches.
    return paired_orders([(width, mode, hz, limit, "default")
                          for width in (1920, 3840) for mode in ("independent", "shared")
                          for hz in (120, 60) for limit in (3, 2)])


def throughput(queued, first, hz, complete):
    # Measure all 119 intervals, including stalls in the producer. A partial
    # sequence cannot claim a full-window rate using its surviving endpoints.
    enqueues = [queued[i] for i in range(25, 145)]
    gaps = [b-a for a, b in zip(enqueues, enqueues[1:])]
    duration = enqueues[-1] - enqueues[0]
    visible = first[144]["presented"] - first[25]["presented"] if complete else None
    return dict(enqueue_span_ms=round(duration, 6), enqueue_hz=round(119000/duration, 2),
                enqueue_gap_p95_ms=p95(gaps), long_enqueue_gaps=sum(g > 1500/hz for g in gaps),
                visible_span_ms=round(visible, 6) if complete else None,
                **cadence_metrics(first, hz))


def startup_sequence():
    # Both queue depths at both rates. Extra diagnostic policies only at
    # the default depth in the 1080p window. Always repeat in reverse.
    cases = []
    for width, mode in ((1920, "independent"), (3840, "shared")):
        for hz in (120, 60):
            for limit in (3, 2):
                cases.extend((width, mode, hz, limit, p) for p in ("default", "startup"))
                if limit == 3 and width == 1920:
                    cases.extend((width, mode, hz, limit, p) for p in ("minimum", "unsynced"))
    return paired_orders(cases)


def sequence():
    cases = []
    for width in (1920, 3840):
        for mode in ("independent", "shared"):
            for hz in (120, 60):
                cases.extend((width, mode, hz, limit, "default") for limit in (3, 2))
                if width == 1920 and mode == "independent":
                    cases.extend((width, mode, hz, 3, policy) for policy in VARIANTS)
    return paired_orders(cases)


def paired_orders(cases):
    for order, rows in (("forward", cases), ("reverse", reversed(cases))):
        for width, mode, hz, limit, policy in rows:
            name = f"{order}-{width}-{mode}-{hz}-{limit}-{policy}.json"
            yield name, order, width, mode, hz, limit, policy


def measure(trace, width, mode, hz, limit, policy="default", *, startup=False, cadence=False, fixed=False):
    """Retain explicit skips and unsubmitted steps. Unknown callbacks invalidate ordering."""
    assert width in (1920, 3840) and mode in ("independent", "shared") and hz in (60, 120)
    assert startup + cadence + fixed <= 1
    if fixed:
        assert trace["max_hz"] == 120 and policy == "default"
        policies = ()
    elif cadence:
        assert (width, mode) in CADENCE_WINDOWS and limit == 3 and trace["max_hz"] == 120
        policies = CADENCE_POLICIES[hz]
    else:
        policies = ("startup", "minimum", "unsynced") if startup else VARIANTS
    assert policy in ("default", *policies), "Unknown presentation policy"
    if policy in ("minimum", "unsynced"):
        assert (width, mode, limit) == (1920, "independent", 3), "Unexpected diagnostic window"
    assert "metal_link" not in trace, "Unexpected display driver"
    result = grade(trace, width, 24, mode, hz, wheel=True, record_failed_delivery=True)
    check_pacing(trace, "standard", limit=limit, synchronized=policy != "unsynced")
    starts = {i: t for i, t, _ in trace["updates"]}
    wheels = trace["wheel_queued"]
    assert [i for i, _ in wheels] == list(starts), "Missing or reordered wheel events"
    for i, t in wheels:
        assert timestamp(t) and t <= starts[i] and (i == 1 or starts[i-1] < t), "Invalid wheel timing"
    assert trace["end"] - starts[144] >= 2490 and not result["idle_submissions"], "Invalid idle window"
    # A transaction policy changes how the renderer presents. Input still
    # wakes the normal display callback, never AppKit's layer delegate.
    layer = trace.get("layer")
    expected = dict(requests=144, callbacks=0, created=0, dropped=0, live_start=1, live_end=1)
    assert isinstance(layer, dict) and all(type(layer.get(k)) is int and layer[k] == n
                                           for k, n in expected.items()), "Unexpected layer counters"

    transaction = policy in ("transaction", "flush")
    first, work, submitted, repeats = {}, set(), set(), []
    warmup = {}
    last = total_gpu = 0
    for row in trace["drawables"]:
        assert "presented" in row, "Missing presentation callback"
        if fixed:
            assert "policy" not in row, "Expected the unmodified presentation path"
        else:
            assert row.get("policy") == policy, "Wrong presentation policy"
        assert row.get("transaction") is transaction, "Wrong presentation path"
        assert not {"link_tick", "link_target", "link_deadline"}.intersection(row), "Unexpected linked drawable"
        work.add((row["lenses"], row["copies"], row["copied_pixels"]))
        # The main thread encodes the scene before handling the next wheel.
        i = int(-row["x"] / trace["scale"])
        assert last <= row["encoded"] and (i == 144 or row["encoded"] < starts[i+1]), "Reordered submission"
        last = row["encoded"]
        if i <= 24:
            if cadence or fixed:
                warmup.setdefault(i, []).append(row["presented"])
            continue
        total_gpu += row["gpu_ms"]
        if i in submitted:
            repeats.append((i, row))
        submitted.add(i)
        if row["presented"] and (i not in first or row["presented"] < first[i]["presented"]):
            first[i] = row

    assert len(work) == 1, "Missing or inconsistent backdrop workload"
    lenses, copies, pixels = work.pop()
    measured = range(25, 145)
    queued = dict(wheels)
    missing = sorted(set(measured) - first.keys())
    assert len(missing) == result["unsubmitted"] + result["unseen"]
    complete = result["order_valid"] and not missing
    if not result["order_valid"]:
        first.clear()

    # Dispatch can be measured even for a scene that was never displayed.
    # Every display-dependent stage uses the same first visible drawable.
    def visible_p95(duration):
        return p95([duration(i, row) for i, row in first.items()]) if first else None

    if startup or cadence:
        assert type(trace.get("pre_input")) is int and trace["pre_input"] >= 0
        result.update(pre_input=trace["pre_input"], first_dispatch_ms=round(starts[1]-queued[1], 3))
    if cadence:
        delay = trace.get("delay_ms")
        assert timestamp(delay) and (0 < delay < 1000 if policy == "default" else delay > 1000), \
            "Unexpected startup delay"
        result.update(delay_ms=delay, **cadence_metrics(first, hz))
    if fixed:
        result.update(throughput(queued, first, hz, complete))
        if not complete:
            result["delivered_hz"] = None
    if cadence or fixed:
        result.update(warmup_metrics(warmup, first, queued[1], result["order_valid"], complete))
    return dict(**result, limit=limit, policy=policy, layer=layer,
                lenses=lenses, copies=copies, pixels_per_draw=pixels,
                missing_updates=missing, last_presented=max(first, default=None),
                delivery_complete=complete, within_budget=complete and not misses_latency(result),
                repeated=len(repeats), endpoint_repeats=sum(i == 144 for i, _ in repeats),
                repeated_gpu_ms=round(sum(row["gpu_ms"] for _, row in repeats), 3),
                total_gpu_ms=round(total_gpu, 3),
                queue_to_handler_p95_ms=p95([starts[i]-queued[i] for i in measured]),
                queue_to_screen_p95_ms=visible_p95(lambda i, r: r["presented"]-queued[i]),
                update_to_encode_p95_ms=visible_p95(lambda i, r: r["encoded"]-starts[i]),
                drawable_wait_p95_ms=visible_p95(lambda i, r: r["drawable_wait_ms"]),
                encoded_to_gpu_p95_ms=visible_p95(lambda i, r: r["gpu_start"]-r["encoded"]),
                first_gpu_p95_ms=visible_p95(lambda i, r: r["gpu_ms"]),
                post_gpu_p95_ms=visible_p95(lambda i, r: r["presented"]-r["gpu_end"]))


def study_sequence(startup, cadence, fixed):
    assert startup + cadence + fixed <= 1
    if fixed:
        return fixed_sequence()
    if cadence:
        return cadence_sequence()
    return startup_sequence() if startup else sequence()


def capture(root, binary, *, startup=False, cadence=False, fixed=False):
    matrix = study_sequence(startup, cadence, fixed)
    binary = binary.resolve(strict=True)
    digest = sha256(binary.read_bytes()).hexdigest()
    root.mkdir(parents=True, exist_ok=False)
    receipts = []
    for name, _, width, mode, hz, limit, policy in matrix:
        path = root/name
        print(f"Capturing {name}", flush=True)
        if fixed:
            capture_case(path, binary, width, 24, mode, hz, wheel=True, layer="ordered", limit=limit)
            check_focus(path)
            trace = json.loads(path.read_text())
        else:
            subprocess.run([binary, "--frame-study", path.resolve(), str(width), "24", mode, str(hz)],
                           env={**os.environ, "GLASS_FRAME_DRAWABLES": str(limit), "GLASS_FRAME_PACING": "standard",
                                "GLASS_FRAME_WHEEL": "1", "GLASS_FRAME_LAYER": "ordered", "GLASS_FRAME_LINK": "0",
                                "GLASS_EXP_PRESENT": policy}, check=True, timeout=40)
            trace = json.loads(path.read_text())
            if trace.get("interrupted"):
                raise InterruptedError(f"Interrupted capture at {name}")
            check_focus(path)
            trace["case"] = dict(width=width, count=24, mode=mode, hz=hz)
            path.write_text(json.dumps(trace, separators=(",", ":"))+"\n")
        measure(trace, width, mode, hz, limit, policy, startup=startup, cadence=cadence, fixed=fixed)
        receipts.append(receipt(path, digest))
    assert sha256(binary.read_bytes()).hexdigest() == digest, "Changed probe"
    (root/"captures.json").write_text(json.dumps(receipts, indent=2)+"\n")


def verify(root, *, startup=False, cadence=False, fixed=False):
    matrix = study_sequence(startup, cadence, fixed)
    records = json.loads((root/"captures.json").read_text())
    assert records, "No capture receipts"
    digest = records[0]["probe_sha256"]
    assert len(digest) == 64 and bytes.fromhex(digest).hex() == digest
    runs, work, conditions = [], {}, None
    for record, (name, order, width, mode, hz, limit, policy) in zip(records, matrix, strict=True):
        path = root/name
        assert record == receipt(path, digest), f"Changed probe, trace or order at {name}"
        trace = json.loads(path.read_text())
        if conditions is None:
            conditions = environment(trace)
        assert conditions == environment(trace), f"Changed environment in {name}"
        result = measure(trace, width, mode, hz, limit, policy, startup=startup, cadence=cadence, fixed=fixed)
        shape = result["lenses"], result["copies"], result["pixels_per_draw"]
        assert work.setdefault((width, mode), shape) == shape, f"Changed workload in {name}"
        runs.append(dict(order=order, **result))
    failures = dict(incomplete_runs=sum(not r["delivery_complete"] for r in runs),
                    missing_updates=sum(len(r["missing_updates"]) for r in runs),
                    ties=sum(len(r["ties"]) for r in runs),
                    regressions=sum(len(r["regressions"]) for r in runs))
    if cadence or fixed:
        failures.update(full_incomplete_runs=sum(not r["full_delivery_complete"] for r in runs),
                        warmup_missing=sum(r["warmup_missing"] for r in runs),
                        warmup_unsubmitted=sum(r["warmup_unsubmitted"] for r in runs),
                        warmup_skipped=sum(r["warmup_skipped"] for r in runs),
                        warmup_skipped_drawables=sum(r["warmup_skipped_drawables"] for r in runs))
    return dict(conditions=conditions, probe_sha256=digest, warmup_updates=24, idle_ms=1000,
                failures=failures, runs=runs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    if not __debug__:
        parser.error("Run without -O to validate the study")
    parser.add_argument("root", type=Path)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--capture", type=Path, metavar="PROBE", help="Use the regular trace build for --fixed and the experimental probe otherwise")
    action.add_argument("--check-recorded", action="store_true")
    experiment = parser.add_mutually_exclusive_group()
    experiment.add_argument("--startup", action="store_true", help="Use the startup and synchronization experiment")
    experiment.add_argument("--cadence", action="store_true", help="Compare delayed startup and 60 Hz spacing")
    experiment.add_argument("--fixed", action="store_true", help="Compare fixed depths with the regular release probe")
    args = parser.parse_args()
    if args.capture:
        capture(args.root, args.capture, startup=args.startup, cadence=args.cadence, fixed=args.fixed)
    report = verify(args.root, startup=args.startup, cadence=args.cadence, fixed=args.fixed)
    dest = args.root/"results.json"
    if args.check_recorded:
        assert json.loads(dest.read_text()) == report, "Recorded results differ"
    else:
        dest.write_text(json.dumps(report, indent=2)+"\n")
    if args.fixed:
        for hz in (120, 60):
            for limit in (3, 2):
                group = [r for r in report["runs"] if r["target_hz"] == hz and r["limit"] == limit]
                def rate(field):
                    if any(r[field] is None for r in group):
                        return "incomplete"
                    return f"{119000*len(group)/sum(r[field] for r in group):.2f} Hz"
                print(f"{hz} Hz · {limit} drawables · enqueued {rate('enqueue_span_ms')} · "
                      f"presented {rate('visible_span_ms')} · "
                      f"{sum(r['long_enqueue_gaps'] for r in group)} long enqueue gaps")
    if args.cadence:
        for r in report["runs"]:
            gaps = (f" · short/nominal/long {r['short_gaps']}/{r['nominal_gaps']}/{r['long_gaps']}"
                    f" · long next to short {r['long_with_short_neighbor']}" if r["target_hz"] == 60 else "")
            print(f"{r['order']} {r['width']} px {r['target_hz']} Hz {r['policy']} · "
                  f"warmup unsubmitted {r['warmup_unsubmitted_updates']}, skipped {r['warmup_skipped_updates']} · "
                  f"first visible step {r['first_visible_step']} after {r['first_queue_to_first_visible_ms']} ms · "
                  f"{r['presented']}/120 measured visible{gaps} · p95 gap error {r['gap_error_p95_ms']} ms · "
                  f"step 1/p95 queue to screen {r['first_queue_to_screen_ms']}/{r['queue_to_screen_p95_ms']} ms")
    for limit, policy in dict.fromkeys((r["limit"], r["policy"]) for r in report["runs"]):
        group = [r for r in report["runs"] if (r["limit"], r["policy"]) == (limit, policy)]
        full = (f"{sum(r['full_delivery_complete'] for r in group)}/{len(group)} complete including warmup · "
                f"{sum(r['warmup_skipped_drawables'] for r in group)} warmup drawables skipped · measured "
                if args.cadence or args.fixed else "")
        print(f"{limit} drawables · {policy} · {full}{sum(r['delivery_complete'] for r in group)}/{len(group)} complete · "
              f"{sum(len(r['ties']) for r in group)} ties · {sum(len(r['regressions']) for r in group)} reversals · "
              f"{sum(r['skipped'] for r in group)} skipped drawables · "
              f"{sum(r['within_budget'] for r in group)}/{len(group)} complete within p95 update budget")


if __name__ == "__main__":
    main()
