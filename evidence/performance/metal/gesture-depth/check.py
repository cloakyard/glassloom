"""Test whether a paused Metal queue can safely shorten before the next gesture."""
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
    repeat = [(w, f"{mode}-to-120", 120) for w in (1920, 3840) for mode in ("independent", "shared")]
    changes = [(w, f"{mode}-to-{180-hz}", hz) for w, mode in ((1920, "independent"), (3840, "shared"))
               for hz in (120, 60)]
    return paired_cases(repeat + changes)


def capture(path, binary, width, name, hz):
    mode, returning = name.split("-to-")
    env = dict(os.environ, GLASS_FRAME_DRAWABLES="3", GLASS_FRAME_PACING="standard",
               GLASS_FRAME_WHEEL="1", GLASS_FRAME_LAYER="ordered", GLASS_FRAME_LINK="0",
               GLASS_EXP_PRESENT="default", GLASS_RETURN_HZ=returning)
    subprocess.run([binary, "--frame-study", path.resolve(), str(width), "24", mode, str(hz)],
                   env=env, check=True, timeout=40, cwd=ROOT)
    trace = json.loads(path.read_text())
    if trace.get("interrupted"):
        raise InterruptedError(path.name)
    trace["case"] = dict(width=width, count=24, mode=mode, hz=hz)
    path.write_text(json.dumps(trace, separators=(",", ":")) + "\n")


def decision(trace, starts):
    """Replay the probe using only information available before the restart."""
    d = trace["decision"]
    stamp = d["stamp"]
    assert starts[72] + 295 <= stamp <= starts[73] - 115
    rows = trace["drawables"][:d["count"]]
    assert len(rows) == sum(r["encoded"] <= stamp for r in trace["drawables"])
    first = {}
    for r in rows:
        i = int(-r["x"] / trace["scale"])
        assert 1 <= i <= 72
        if r["presented"]:
            first[i] = min(first.get(i, math.inf), r["presented"])
    complete = (all(0 < r["presented"] <= stamp for r in rows) and len(first) == 72
                and all(first[i] > first[i-1] for i in range(2, 73)))
    slow = sum(first.get(i, 0) - starts[i] > 1000/30 for i in range(49, 73))
    period = (starts[72] - starts[48]) / 24
    assert d["complete"] == complete and d["slow"] == slow and math.isclose(d["period"], period)
    assert d["eligible"] == (complete and period < 12 and slow >= 4)
    return d["eligible"]


def segment(first, starts, queued, lo, hi, hz):
    shown = {i: first[i] for i in range(lo, hi+1) if i in first}
    missing = sorted(set(range(lo, hi+1)) - shown.keys())
    times = [r["presented"] for r in shown.values()]
    if len(times) < 2:
        return dict(missing=missing)
    gaps = [b - a for a, b in zip(times, times[1:])]
    return dict(
        missing=missing,
        first=round(shown[lo]["presented"] - queued[lo], 3) if lo in shown else None,
        enqueue=p95([r["presented"] - queued[i] for i, r in shown.items()]),
        update=p95([r["presented"] - starts[i] for i, r in shown.items()]),
        wait=p95([r["drawable_wait_ms"] for r in shown.values()]),
        gpu=p95([r["gpu_ms"] for r in shown.values()]),
        post_gpu=p95([r["presented"] - r["gpu_end"] for r in shown.values()]),
        interval=p95(gaps), longest=round(max(gaps), 3),
        missed=sum(max(0, math.floor(round(gap * hz / 1000, 2) + .5) - 1) for gap in gaps),
        late=sum(r["presented"] - starts[i] > 1000/hz for i, r in shown.items()))


def measure(trace, width, name, hz, build, work):
    mode, returning = name.split("-to-")
    returning = int(returning)
    assert trace["return_hz"] == returning and trace["final_limit"] == 3
    assert trace["max_hz"] >= 120 and "metal_link" not in trace
    assert trace["layer"] == dict(requests=144, callbacks=0, created=0, dropped=0, live_start=1, live_end=1)
    assert 0 < trace["delay_ms"] < 1000
    stats = grade(trace, width, 24, mode, hz, wheel=True, record_failed_delivery=True)
    starts = {i: t for i, t, _ in trace["updates"]}
    assert [i for i, _ in trace["wheel_queued"]] == list(starts)
    queued = dict(trace["wheel_queued"])
    assert all(timestamp(t) and t <= starts[i] and (i == 1 or starts[i-1] < t) for i, t in queued.items())
    assert trace["end"] - starts[144] >= 2490
    eligible = decision(trace, starts)
    switch = build == "after" and eligible
    groups, first, previous = {2: [], 3: []}, {}, 0
    for row in trace["drawables"]:
        assert "presented" in row and row["policy"] == "default" and not row["transaction"]
        i = int(-row["x"] / trace["scale"])
        assert previous <= row["encoded"] and (i == 144 or row["encoded"] < starts[i+1])
        previous = row["encoded"]
        active = trace["decision"]["stamp"] < previous < starts[144] + 250
        groups[2 if switch and active else 3].append(row)
        transfer = [row["lenses"], row["copies"], row["copied_pixels"]]
        assert work.setdefault((width, mode, i), transfer) == transfer
        if row["presented"] and (i not in first or row["presented"] < first[i]["presented"]):
            first[i] = row
    for limit, rows in groups.items():
        check_pacing(dict(trace, drawables=rows), "standard", limit=limit)
    # Include warmups and duplicate submissions. Separately count a
    # dropped drawable and the complete loss of a requested scene.
    skipped_draws = [int(-r["x"] / trace["scale"]) for r in trace["drawables"] if not r["presented"]]
    result = dict(skipped_draws=skipped_draws, width=width, mode=mode, hz=hz, returning=returning, build=build,
                  eligible=eligible, switched=switch, warmup_missing=sorted(set(range(1, 25)) - first.keys()),
                  presented=stats["presented"], idle=stats["idle_submissions"],
                  skipped=stats["skipped"], unsubmitted=stats["unsubmitted"],
                  ties=stats["ties"], regressions=stats["regressions"])
    if stats["order_valid"]:
        result["initial"] = segment(first, starts, queued, 25, 72, hz)
        result["resume"] = segment(first, starts, queued, 73, 144, returning)
    return result


def verify(root):
    hashes = check_receipts(root, sequence)
    runs, work, conditions = [], {}, None
    for name, order, w, mode, hz, build in sequence():
        trace = json.loads((root / name).read_text())
        if conditions is None:
            conditions = environment(trace)
        assert conditions == environment(trace)
        runs.append(dict(order=order, **measure(trace, w, mode, hz, build, work)))
    summary = []
    for hz, returning in ((120, 120), (120, 60), (60, 120)):
        for build in ("before", "after"):
            group = [r for r in runs if (r["hz"], r["returning"], r["build"]) == (hz, returning, build)]
            values = dict(hz=hz, returning=returning, build=build, count=len(group),
                          switched=sum(r["switched"] for r in group), idle=sum(r["idle"] for r in group))
            if all("enqueue" in r.get("resume", {}) for r in group):
                resumes = [r["resume"] for r in group]
                for key in ("first", "enqueue", "update", "wait", "gpu", "post_gpu", "interval"):
                    if all(r[key] is not None for r in resumes):
                        values[key] = round(median(r[key] for r in resumes), 4)
                values["missed"] = sum(r["missed"] for r in resumes)
            summary.append(values)
    # Keep a failed restart in the denominator even if the next update
    # arrived on time. A median over survivors can hide a missing onset.
    delivery = []
    for label, group in (
        ("fixed", [r for r in runs if r["build"] == "before"]),
        ("held", [r for r in runs if r["build"] == "after" and not r["switched"]]),
        ("switched", [r for r in runs if r["switched"]]),
    ):
        valid = [r for r in group if "resume" in r]
        delivery.append(dict(policy=label, windows=len(group), ordered=len(valid),
                             warmup_missing=sum(len(r["warmup_missing"]) for r in group),
                             skipped=sum(len(r["skipped_draws"]) for r in group),
                             resumed=sum(73 not in r["resume"]["missing"] for r in valid),
                             late=sum(r[k]["late"] for r in valid for k in ("initial", "resume") if "late" in r[k]),
                             presented=sum(r["presented"] for r in valid)))
    return dict(conditions=conditions, probes=hashes, summary=summary, delivery=delivery, runs=runs)


if __name__ == "__main__":
    study = run_study(__doc__, sequence, capture, verify)
    for row in study["summary"] + study["delivery"]:
        print(row)
