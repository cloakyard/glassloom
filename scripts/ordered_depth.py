"""Compare drawable depth, startup redraws and presentation policies for ordered wheel input."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess

from frame_study import check_pacing, environment, grade, misses_latency, p95, timestamp
from paired_frames import check_focus, receipt


VARIANTS = ("scheduled", "timed", "transaction", "flush")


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


def measure(trace, width, mode, hz, limit, policy="default", *, startup=False):
    """Retain explicit skips and unsubmitted steps. Unknown callbacks invalidate ordering."""
    assert width in (1920, 3840) and mode in ("independent", "shared") and hz in (60, 120)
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
    last = total_gpu = 0
    for row in trace["drawables"]:
        assert "presented" in row, "Missing presentation callback"
        assert row.get("policy") == policy and row.get("transaction") is transaction, "Wrong presentation path"
        assert not {"link_tick", "link_target", "link_deadline"}.intersection(row), "Unexpected linked drawable"
        work.add((row["lenses"], row["copies"], row["copied_pixels"]))
        # The main thread encodes the scene before handling the next wheel.
        i = int(-row["x"] / trace["scale"])
        assert last <= row["encoded"] and (i == 144 or row["encoded"] < starts[i+1]), "Reordered submission"
        last = row["encoded"]
        if i <= 24:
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

    if startup:
        assert type(trace.get("pre_input")) is int and trace["pre_input"] >= 0
        result.update(pre_input=trace["pre_input"], first_dispatch_ms=round(starts[1]-queued[1], 3))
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


def capture(root, binary, *, startup=False):
    matrix = startup_sequence if startup else sequence
    binary = binary.resolve(strict=True)
    digest = sha256(binary.read_bytes()).hexdigest()
    root.mkdir(parents=True, exist_ok=False)
    receipts = []
    for name, _, width, mode, hz, limit, policy in matrix():
        path = root/name
        print(f"Capturing {name}", flush=True)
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
        measure(trace, width, mode, hz, limit, policy, startup=startup)
        receipts.append(receipt(path, digest))
    assert sha256(binary.read_bytes()).hexdigest() == digest, "Changed probe"
    (root/"captures.json").write_text(json.dumps(receipts, indent=2)+"\n")


def verify(root, *, startup=False):
    matrix = startup_sequence if startup else sequence
    records = json.loads((root/"captures.json").read_text())
    assert records, "No capture receipts"
    digest = records[0]["probe_sha256"]
    assert len(digest) == 64 and bytes.fromhex(digest).hex() == digest
    runs, work, conditions = [], {}, None
    for record, (name, order, width, mode, hz, limit, policy) in zip(records, matrix(), strict=True):
        path = root/name
        assert record == receipt(path, digest), f"Changed probe, trace or order at {name}"
        trace = json.loads(path.read_text())
        if conditions is None:
            conditions = environment(trace)
        assert conditions == environment(trace), f"Changed environment in {name}"
        result = measure(trace, width, mode, hz, limit, policy, startup=startup)
        shape = result["lenses"], result["copies"], result["pixels_per_draw"]
        assert work.setdefault((width, mode), shape) == shape, f"Changed workload in {name}"
        runs.append(dict(order=order, **result))
    failures = dict(incomplete_runs=sum(not r["delivery_complete"] for r in runs),
                    missing_updates=sum(len(r["missing_updates"]) for r in runs),
                    ties=sum(len(r["ties"]) for r in runs),
                    regressions=sum(len(r["regressions"]) for r in runs))
    return dict(conditions=conditions, probe_sha256=digest, warmup_updates=24, idle_ms=1000,
                failures=failures, runs=runs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    if not __debug__:
        parser.error("Run without -O to validate the study")
    parser.add_argument("root", type=Path)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--capture", type=Path, metavar="PROBE", help="Requires the instrumented depth probe")
    action.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--startup", action="store_true", help="Use the startup and synchronization experiment")
    args = parser.parse_args()
    if args.capture:
        capture(args.root, args.capture, startup=args.startup)
    report = verify(args.root, startup=args.startup)
    dest = args.root/"results.json"
    if args.check_recorded:
        assert json.loads(dest.read_text()) == report, "Recorded results differ"
    else:
        dest.write_text(json.dumps(report, indent=2)+"\n")
    for limit, policy in dict.fromkeys((r["limit"], r["policy"]) for r in report["runs"]):
        group = [r for r in report["runs"] if (r["limit"], r["policy"]) == (limit, policy)]
        print(f"{limit} drawables · {policy} · {sum(r['delivery_complete'] for r in group)}/{len(group)} complete · "
              f"{sum(len(r['ties']) for r in group)} ties · {sum(len(r['regressions']) for r in group)} reversals · "
              f"{sum(r['skipped'] for r in group)} skipped drawables · "
              f"{sum(r['within_budget'] for r in group)}/{len(group)} complete within p95 update budget")


if __name__ == "__main__":
    main()
