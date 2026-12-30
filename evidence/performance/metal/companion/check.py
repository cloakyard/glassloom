"""Capture synchronized wheel restarts beside a stationary or moving Core Animation layer."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
from time import monotonic, sleep

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / "scripts"))
from frame_study import capture_case, environment, p95
from paired_frames import check_focus, receipt
from presentation_trace import inspect, summarize


def sequence():
    # Reverse both the queue order and the order of the two companion states.
    rows = [(pause, hz, limit, mode)
            for pause in (420, 3000) for hz, limit in ((120, 3), (120, 2), (60, 3))
            for mode in ("still", "moving")]
    for order, cases in (("forward", rows), ("reverse", reversed(rows))):
        for pause, hz, limit, mode in cases:
            yield f"{order}-{pause}-{hz}-{limit}-{mode}.json", pause, hz, limit, mode


def check_panel(samples, mode):
    assert len(samples) >= 40
    # No AppKit window can steal focus during the measurement. Allow initial ordering.
    for i, (t, x, visible) in enumerate(samples):
        assert 0 < t < 35 and 17.99 <= x <= 178.01
        if i:
            assert 0 < t - samples[i-1][0] < .4
        if i >= 4:
            assert visible == 1
    # Reject paused or occluded animations even if the panel moved initially.
    for i in range(4, len(samples)-15, 8):
        xs = [s[1] for s in samples[i:i+16]]
        assert (max(xs) - min(xs) > 140 if mode == "moving" else min(xs) == max(xs) == 98)


def capture(root, probe, companion):
    root.mkdir(parents=True, exist_ok=False)
    checksum = sha256(probe.read_bytes()).hexdigest()
    helper = sha256(companion.read_bytes()).hexdigest()
    receipts = []
    for name, pause, hz, limit, mode in sequence():
        print("Capturing", name, flush=True)
        ready, done = root / "ready", root / "samples.json"
        with subprocess.Popen([companion.resolve(), mode, ready.resolve(), done.resolve()]) as panel:
            try:
                deadline = monotonic() + 5
                while not ready.exists():
                    if panel.poll() is not None or monotonic() > deadline:
                        raise RuntimeError("Companion panel did not start")
                    sleep(.02)
                capture_case(root/name, probe.resolve(), 1920, 24, "travel-shared", hz,
                             wheel=True, layer="ordered", limit=limit, restart_ms=pause)
                check_focus(root/name)
            finally:
                ready.unlink(missing_ok=True)
                if panel.wait(timeout=3):
                    raise RuntimeError("Companion panel terminated unexpectedly")
        samples = json.loads(done.read_text())
        check_panel(samples, mode)
        done.unlink()
        receipts.append(dict(**receipt(root/name, checksum), panel_sha256=helper, samples=samples))
        (root / "captures.json").write_text(json.dumps(receipts, separators=(",", ":")) + "\n")
    assert checksum == sha256(probe.read_bytes()).hexdigest()
    assert helper == sha256(companion.read_bytes()).hexdigest()


def measure(trace, hz, limit, pause, cycles):
    assert trace["case"] == dict(width=1920, count=24, mode="travel-shared", hz=hz)
    assert trace["restart_ms"] == pause and trace["max_hz"] == 120
    assert trace["key"] and all(active for _, _, active in trace["updates"])
    assert trace["scale"] == 2 and trace["screen_width"] >= 3000
    frames = inspect(trace)
    gap = frames[72]["enqueued"] - frames[71]["handled"]
    assert pause <= gap < pause + 150
    assert trace["end"] - frames[-1]["handled"] >= 2490
    for row in trace["drawables"]:
        assert row["limit"] == limit and row["transaction"] is False
        assert row["width"] == 1920 and row["height"] == 1080
        assert row["encoded"] < trace["end"] - 1000, "Idle submission"
        phase = int(-row["x"] / 2) % 16
        work = row["lenses"], row["copies"], row["copied_pixels"]
        assert cycles.setdefault(phase, work) == work, "Scene or transfer changed"
    scored = frames[24:]
    visible = [f for f in scored if "queue_to_screen_ms" in f]
    first = next(f for f in visible if f["step"] >= 73)
    # Charge every omitted input to the restart clock, even if the next
    # displayed drawable was submitted for a later position.
    change = first["enqueued"] - frames[72]["enqueued"] + first["queue_to_screen_ms"]
    first_draw = next(r for r in trace["drawables"] if r["x"] == -146)
    assert "queue_to_screen_ms" in frames[71] and "queue_to_screen_ms" in frames[-1]
    measured = summarize(scored)
    handled = [f["queue_to_screen_ms"] - f["dispatch_ms"] for f in visible]
    return dict(shown=measured["shown"], missing=measured["missing"],
                warmup_missing=summarize(frames[:24])["missing"], recovered=measured["recovered"],
                restart_ms=round(gap, 3), first_step=first["step"], first_change_ms=round(change, 3),
                first_gpu_ms=round(first_draw["gpu_end"] - frames[72]["enqueued"], 3),
                first_receipt_ms=round(first_draw["presented_callback"] - frames[72]["enqueued"], 3),
                extra_submissions=sum(max(0, f["submissions"] - 1) for f in frames),
                idle=0, p95_ms={**measured["p95_ms"], "update_to_screen": p95(handled)},
                within_budget=sum(delay <= 1000/hz for delay in handled))


def verify(root):
    receipts = json.loads((root/"captures.json").read_text())
    runs, conditions, cycles = {}, None, {}
    assert len({rec["trace_sha256"] for rec in receipts}) == len(receipts)
    for field in ("probe_sha256", "panel_sha256"):
        assert len({r[field] for r in receipts}) == 1
        assert len(bytes.fromhex(receipts[0][field])) == 32
    for rec, (name, pause, hz, limit, mode) in zip(receipts, sequence(), strict=True):
        assert receipt(root/name, rec["probe_sha256"]) == {
            k: rec[k] for k in ("name", "probe_sha256", "trace_sha256")}
        check_panel(rec["samples"], mode)
        trace = json.loads((root/name).read_text())
        if conditions is None:
            conditions = environment(trace)
        assert environment(trace) == conditions
        runs[name] = measure(trace, hz, limit, pause, cycles)
    assert len(cycles) == 16
    groups = {}
    for pause in (420, 3000):
        for mode in ("still", "moving"):
            subset = [runs[n] for n, p, _, _, m in sequence() if m == mode and p == pause]
            groups[f"{pause}-{mode}"] = dict(
                first_shown=sum(item["first_step"] == 73 for item in subset),
                missed=sum(len(item["missing"]) for item in subset),
                median_first_ms=round(median(item["first_change_ms"] for item in subset), 3))
    return dict(conditions=conditions, groups=groups, runs=runs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--capture", type=Path, nargs=2, metavar=("PROBE", "COMPANION"))
    parser.add_argument("--save", action="store_true", help="grade a previously captured directory once")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O to validate evidence")
    if args.capture:
        capture(args.root, *args.capture)
    results = verify(args.root)
    report = args.root/"results.json"
    if args.capture or args.save:
        with report.open("x") as output:
            output.write(json.dumps(results, indent=2, allow_nan=False)+"\n")
    assert results == json.loads(report.read_text())
    print(results["groups"])
