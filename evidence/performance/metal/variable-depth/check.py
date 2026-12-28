"""Compare fixed and cadence-dependent drawable limits with a moving grid."""
import json
import math
import os
from pathlib import Path
from statistics import median
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
from frame_study import check_pacing, environment, grade, p95, timestamp
from paired_frames import check_receipts, paired_cases, run_study


def sequence():
    steady = [(w, mode, hz) for w in (1920, 3840) for mode in ("independent", "shared")
              for hz in (120, 60)]
    mixed = [(w, mode + "-mixed", hz) for w, mode in ((1920, "independent"), (3840, "shared"))
             for hz in (120, 60)]
    return paired_cases(steady + mixed)


def capture(path, binary, width, name, hz):
    mode = name.removesuffix("-mixed")
    env = dict(os.environ, GLASS_FRAME_DRAWABLES="3", GLASS_FRAME_PACING="standard",
               GLASS_FRAME_WHEEL="1", GLASS_FRAME_LAYER="ordered", GLASS_FRAME_LINK="0",
               GLASS_EXP_PRESENT="default")
    env.pop("GLASS_STUDY_MIXED", None)
    if mode != name:
        env["GLASS_STUDY_MIXED"] = "1"
    subprocess.run([binary, "--frame-study", path.resolve(), str(width), "24", mode, str(hz)],
                   env=env, check=True, timeout=40, cwd=ROOT)
    trace = json.loads(path.read_text())
    if trace.get("interrupted"):
        raise InterruptedError(path.name)
    trace["case"] = dict(width=width, count=24, mode=mode, hz=hz)
    path.write_text(json.dumps(trace, separators=(",", ":")) + "\n")


def limits(starts, adaptive, waits=None):
    """Independent reference from the observed input clock, including warmups."""
    depth = 3
    expected, changes = {1: depth}, []
    deltas = []
    for i in range(2, 145):
        deltas.append(starts[i] - starts[i - 1])
        count = 6 if depth == 3 else 4
        if adaptive and len(deltas) >= count:
            recent = deltas[-count:]
            blocked = waits is None or all(waits.get(j, 0) > 1000 / 480 for j in (i - 2, i - 1))
            if (depth == 3 and max(recent) < 12 and blocked) or (depth == 2 and min(recent) > 14):
                depth = 5 - depth
                changes.append([i, depth])
                deltas.clear()
        expected[i] = depth
    return expected, changes


def measure(trace, width, name, hz, build, work, pressure=False):
    mode = name.removesuffix("-mixed")
    mixed = name != mode
    assert bool(trace["mixed"]) == mixed and trace["final_limit"] == 3
    assert trace["max_hz"] >= 120 and "metal_link" not in trace
    assert trace["layer"] == dict(requests=144, callbacks=0, created=0, dropped=0, live_start=1, live_end=1)
    assert 0 < trace["delay_ms"] < 1000
    # The standard grader checks actual timestamps, skip reports and ordering.
    # Mixed trials must calculate their budgets and spacing per step below.
    stats = grade(trace, width, 24, mode, hz, wheel=True, record_failed_delivery=True)
    starts = {i: t for i, t, _ in trace["updates"]}
    assert [i for i, _ in trace["wheel_queued"]] == list(starts)
    queued = dict(trace["wheel_queued"])
    assert all(timestamp(t) and t <= starts[i] and (i == 1 or starts[i - 1] < t) for i, t in queued.items())
    assert trace["end"] - starts[144] >= 2490
    waits = None
    if pressure and build == "after":
        # The final submission of the preceding step is the last acquisition
        # seen on this thread. Do not consult waits from the step being chosen.
        waits = {int(-r["x"] / trace["scale"]): r["drawable_wait_ms"] for r in trace["drawables"]}
        assert waits.keys() == starts.keys()
    expected, changes = limits(starts, build == "after", waits)
    groups = {2: [], 3: []}
    first = {}
    previous = 0
    for row in trace["drawables"]:
        assert "presented" in row and row["policy"] == "default" and not row["transaction"]
        i = int(-row["x"] / trace["scale"])
        assert previous <= row["encoded"] and (i == 144 or row["encoded"] < starts[i + 1])
        previous = row["encoded"]
        # A late redraw of the final position can follow the idle reset.
        limit = 3 if i == 144 and i in first and previous - starts[144] >= 250 else expected[i]
        groups[limit].append(row)
        transfer = [row["lenses"], row["copies"], row["copied_pixels"]]
        assert work.setdefault((width, mode, i), transfer) == transfer
        if row["presented"] and (i not in first or row["presented"] < first[i]["presented"]):
            first[i] = row
    for limit, rows in groups.items():
        check_pacing(dict(trace, drawables=rows), "standard", limit=limit)

    def rate(step):
        # At step 48 the generator sets the new deadline for step 49.
        return 180 - hz if mixed and 49 <= step <= 96 else hz

    warm = sorted(set(range(1, 25)) - first.keys())
    shown = {i: first[i] for i in sorted(first) if i > 24}
    missing = sorted(set(range(25, 145)) - shown.keys())
    assert len(shown) == stats["timed_updates"]
    intervals = list(zip(list(shown)[:-1], list(shown)[1:]))
    result = dict(width=width, mode=mode, initial_hz=hz, mixed=mixed, build=build,
                  changes=changes, warmup_missing=warm, missing=missing,
                  presented=stats["presented"], idle=stats["idle_submissions"],
                  skipped=stats["skipped"], unsubmitted=stats["unsubmitted"],
                  ties=stats["ties"], regressions=stats["regressions"])
    if not stats["order_valid"] or not intervals:
        return result

    gaps = [shown[b]["presented"] - shown[a]["presented"] for a, b in intervals]
    late = sum(r["presented"] - starts[i] > 1000 / rate(i) for i, r in shown.items())
    result.update(
        enqueue=p95([r["presented"] - queued[i] for i, r in shown.items()]),
        dispatch=p95([starts[i] - queued[i] for i in range(25, 145)]),
        update=p95([r["presented"] - starts[i] for i, r in shown.items()]),
        wait=p95([r["drawable_wait_ms"] for r in shown.values()]),
        gpu=p95([r["gpu_ms"] for r in shown.values()]),
        post_gpu=p95([r["presented"] - r["gpu_end"] for r in shown.values()]),
        interval=p95(gaps), longest=round(max(gaps), 3),
        missed=sum(max(0, math.floor(round(gap * rate(b) / 1000, 2) + .5) - 1)
                   for (_, b), gap in zip(intervals, gaps, strict=True)),
        late=late, within_budget=not missing and late <= 6)
    if not mixed:
        assert result["missed"] == stats["estimated_missed_slots"]
        assert result["late"] == stats["over_budget"]
    return result


def verify(root, sequence=sequence, pressure=False):
    hashes = check_receipts(root, sequence)
    runs, work, conditions = [], {}, None
    for name, order, w, mode, hz, build in sequence():
        trace = json.loads((root / name).read_text())
        if conditions is None:
            conditions = environment(trace)
        assert conditions == environment(trace)
        runs.append(dict(order=order, **measure(trace, w, mode, hz, build, work, pressure)))
    summary = []
    for mixed in (False, True):
        for hz in (60, 120):
            if pressure and not mixed and hz == 60:
                continue
            for build in ("before", "after"):
                group = [r for r in runs if (r["mixed"], r["initial_hz"], r["build"]) == (mixed, hz, build)]
                assert len(group) == (4 if mixed else 8)
                values = dict(mixed=mixed, initial_hz=hz, build=build,
                              missing=sum(len(r["missing"]) for r in group),
                              warmup_missing=sum(len(r["warmup_missing"]) for r in group),
                              idle=sum(r["idle"] for r in group))
                if all("enqueue" in r for r in group):
                    values.update({k: round(median(r[k] for r in group), 4) for k in
                                   ("enqueue", "dispatch", "update", "wait", "gpu", "post_gpu", "interval")})
                    values["missed"] = sum(r["missed"] for r in group)
                summary.append(values)
    return dict(conditions=conditions, probes=hashes, summary=summary, runs=runs)


if __name__ == "__main__":
    study = run_study(__doc__, sequence, capture, verify)
    for row in study["summary"]:
        print(row)
