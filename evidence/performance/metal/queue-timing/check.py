"""Record and verify a fixed-depth pause and restart, with callback clocks."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / "scripts"))
from frame_study import capture_case, environment
from paired_frames import check_focus, receipt
from ordered_depth import paired_orders


def sequence():
    return paired_orders([(width, mode, hz, limit, "restart")
                          for width in (1920, 3840) for mode in ("travel", "travel-shared")
                          for hz in (120, 60) for limit in (3, 2)])


def capture(root, probe):
    root.mkdir(parents=True, exist_ok=False)
    probe = probe.resolve(strict=True)
    digest = sha256(probe.read_bytes()).hexdigest()
    receipts = []
    for name, _, width, mode, hz, limit, _ in sequence():
        print("Capturing", name, flush=True)
        path = root / name
        capture_case(path, probe, width, 24, mode, hz, wheel=True, layer="ordered",
                     limit=limit, restart_ms=420)
        check_focus(path)
        receipts.append(receipt(path, digest))
    assert digest == sha256(probe.read_bytes()).hexdigest()
    (root / "captures.json").write_text(json.dumps(receipts, indent=2) + "\n")


def measure(trace, width, mode, hz, limit, cycles):
    from presentation_trace import inspect, summarize

    assert trace["case"] == dict(width=width, count=24, mode=mode, hz=hz)
    assert trace["drawables"][0]["limit"] == limit
    assert trace["restart_ms"] == 420 and trace["max_hz"] == 120 and "window_samples" not in trace
    assert trace["layer"] == dict(requests=144, callbacks=0, created=0, dropped=0, live_start=1, live_end=1)
    frames = inspect(trace)
    end = trace["end"]
    assert end - frames[-1]["handled"] >= 2490
    idle = sum(row["encoded"] >= end-1000 for row in trace["drawables"])
    assert not idle, "Submission in the final idle second"
    for row in trace["drawables"]:
        assert row["transaction"] is False
        assert "policy" not in row and "link_tick" not in row
        step = int(-row["x"]/trace["scale"])
        key = width, mode, step % 16
        work = row["copies"], row["copied_pixels"]
        assert cycles.setdefault(key, work) == work, "Changed transfer schedule across depths or repeats"
    assert 420 <= frames[72]["enqueued"] - frames[71]["handled"] < 550
    # Count only comparable adjacent intervals, excluding the intentional
    # pause. Report missing positions separately even at the restart.
    visible = {f["step"]: f["enqueued"] + f["queue_to_screen_ms"]
               for f in frames if "queue_to_screen_ms" in f}
    gaps = [visible[i] - visible[i-1] for i in range(26, 145)
            if i != 73 and i in visible and i-1 in visible]
    # Allow half a tick of jitter at the panel maximum. These are timestamp
    # gaps between adjacent visible inputs, not a physical refresh count.
    threshold = 1000/hz + 500/trace["max_hz"]
    restart = next((i for i in range(73, 145) if i in visible), None)
    assert restart is not None and 72 in visible and 144 in visible
    return dict(width=width, mode=mode, hz=hz, limit=limit,
                restart_gap_ms=round(frames[72]["enqueued"]-frames[71]["handled"], 3),
                first_after_pause=restart,
                first_change_ms=round(visible[restart]-frames[72]["enqueued"], 3),
                warmup_missing=summarize(frames[:24])["missing"],
                adjacent_intervals=len(gaps), long_intervals=sum(g >= threshold for g in gaps),
                idle_submissions=idle,
                extra_submissions=sum(max(0, f["submissions"] - 1) for f in frames),
                **summarize(frames[24:]))


def verify(root):
    from statistics import median
    from collections import Counter

    receipts = json.loads((root / "captures.json").read_text())
    digest = receipts[0]["probe_sha256"]
    assert len(digest) == 64 and all(c in "0123456789abcdef" for c in digest)
    assert len({r["trace_sha256"] for r in receipts}) == 32
    runs, conditions, cycles = [], None, {}
    for rec, (name, order, width, mode, hz, limit, _) in zip(receipts, sequence(), strict=True):
        assert rec == receipt(root / name, digest), name
        trace = json.loads((root / name).read_text())
        if not conditions:
            conditions = environment(trace)
        assert conditions == environment(trace), name
        runs.append(dict(order=order, **measure(trace, width, mode, hz, limit, cycles)))
    assert len(cycles) == 64, "Missing width, grouping or transfer phase"
    groups = []
    for hz in (120, 60):
        for limit in (3, 2):
            rows = [r for r in runs if r["hz"] == hz and r["limit"] == limit]
            counts = sum((Counter(r["earlier_presentations"]) for r in rows), Counter())
            groups.append(dict(hz=hz, limit=limit, windows=len(rows),
                               idle_submissions=sum(r["idle_submissions"] for r in rows),
                               extra_submissions=sum(r["extra_submissions"] for r in rows),
                               warmup_missing=sum(len(r["warmup_missing"]) for r in rows),
                               first_position_shown=sum(r["first_after_pause"] == 73 for r in rows),
                               first_change_ms=round(median(r["first_change_ms"] for r in rows), 3),
                               shown=sum(r["shown"] for r in rows), recovered=sum(len(r["recovered"]) for r in rows),
                               earlier_presentations=dict(sorted(counts.items())),
                               repeats=sum(r["repeats"] for r in rows),
                               adjacent=sum(r["adjacent_intervals"] for r in rows),
                               long_intervals=sum(r["long_intervals"] for r in rows),
                               median_p95_ms={k: round(median(r["p95_ms"][k] for r in rows), 4)
                                              for k in rows[0]["p95_ms"]}))
    return dict(conditions=conditions, probe_sha256=digest, groups=groups, runs=runs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--capture", type=Path, metavar="PROBE")
    action.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Enable assertions")
    if args.capture:
        capture(args.root, args.capture)
    result = verify(args.root)
    path = args.root / "results.json"
    if args.check_recorded:
        assert result == json.loads(path.read_text())
    else:
        path.write_text(json.dumps(result, indent=2) + "\n")
    for group in result["groups"]:
        print(group)
