"""Compare ordered AppKit wheel delivery after short and long startup pauses."""
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "scripts"))
from frame_study import environment, timestamp
from ordered_depth import measure
from paired_frames import check_receipts, run_study


def sequence():
    # The 1080p layout stays fixed. Reverse both timer order and binary order.
    cases = [(delay, hz) for delay in (450, 1500, 3000) for hz in (120, 60)]
    for order, rows, builds in (("forward", cases, ("before", "after")),
                                ("reverse", reversed(cases), ("after", "before"))):
        for delay, hz in rows:
            for build in builds:
                yield f"{order}-{delay}-{hz}-{build}.json", order, delay, "independent", hz, build


def capture(path, binary, delay, mode, hz):
    env = dict(os.environ, GLASS_FRAME_DRAWABLES="3", GLASS_FRAME_PACING="standard",
               GLASS_FRAME_WHEEL="1", GLASS_FRAME_LAYER="ordered", GLASS_FRAME_LINK="0",
               GLASS_EXP_PRESENT="default" if delay == 450 else "pause", GLASS_STUDY_DELAY_MS=str(delay))
    subprocess.run([binary, "--frame-study", path.resolve(), "1920", "24", mode, str(hz)],
                   env=env, check=True, timeout=40, cwd=ROOT)
    trace = json.loads(path.read_text())
    if trace.get("interrupted"):
        raise InterruptedError(f"Interrupted at {path.name}")
    trace["case"] = dict(width=1920, count=24, mode=mode, hz=hz)
    path.write_text(json.dumps(trace, separators=(",", ":")) + "\n")


def verify(root, *, work=(24, 8, 884736)):
    hashes = check_receipts(root, sequence)
    rows = []
    conditions = None
    for name, order, delay, mode, hz, build in sequence():
        trace = json.loads((root / name).read_text())
        if conditions is None:
            conditions = environment(trace)
        assert environment(trace) == conditions, name
        policy = "default" if delay == 450 else "pause"
        result = measure(trace, 1920, mode, hz, 3, policy, cadence=True)
        # A zero Metal timestamp is an observed skip. Preserve its identity.
        assert (result["lenses"], result["copies"], result["pixels_per_draw"]) == work, name
        assert result["pre_input"] > 0 and delay <= trace["delay_ms"] < delay + 500, name
        assert timestamp(trace["quiet_ms"]) and 0 < trace["quiet_ms"] <= trace["delay_ms"], name
        assert result["order_valid"] and not result["missing_callbacks"], name
        rows.append(dict(order=order, launch_ms=delay, quiet_ms=round(trace["quiet_ms"], 3),
                         build=build, **result))
    summary = []
    for delay in (450, 1500, 3000):
        for build in ("before", "after"):
            group = [r for r in rows if r["launch_ms"] == delay and r["build"] == build]
            assert len(group) == 4
            summary.append(dict(launch_ms=delay, build=build,
                                pre_input=sum(r["pre_input"] for r in group),
                                missing_initial=sum(r["warmup_missing"] for r in group),
                                visible_step_one=sum(r["first_visible_step"] == 1 for r in group),
                                first_movement_ms=round(median(r["first_queue_to_first_visible_ms"]
                                                               for r in group), 3),
                                measured_visible=sum(r["presented"] for r in group),
                                idle=sum(r["idle_submissions"] for r in group)))
    return dict(conditions=conditions, probes=hashes, summary=summary, runs=rows)


if __name__ == "__main__":
    report = run_study(__doc__, sequence, capture, verify)
    for summary in report["summary"]:
        print(summary)
    for hz in (60, 120):
        for build in ("before", "after"):
            group = [r for r in report["runs"] if r["target_hz"] == hz and r["build"] == build]
            print(hz, build, "median window p95 from enqueue and handler, ms",
                  *(round(median(r[k] for r in group), 3)
                    for k in ("queue_to_screen_p95_ms", "latency_p95_ms")))
