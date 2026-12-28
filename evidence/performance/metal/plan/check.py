"""Regrade both presentation runs, including warmup, and check Metal readback results."""
import json
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / "scripts"))
from ordered_depth import measure
from ordered_wheel import sequence, verify


def offscreen(folder):
    # These replay the same scenes and Metal shader as the radial study.
    for name, count in (("margins.json", 41), ("circles.json", 156)):
        report = json.loads((folder/name).read_text())
        assert len(report) == count
        assert report == json.loads((HERE.parent/"radial"/"offscreen"/name).read_text())
    pairs = json.loads((folder/"transfers.json").read_text())
    assert len(pairs) == 8
    assert {(r["width"], r["layout"]) for r in pairs} == {
        (w, mode) for w in (1920, 1918, 3840, 3838) for mode in ("independent", "shared")}
    for r in pairs:
        assert r["max_rgb_error"] == 0 and r["passes"] == (8 if r["layout"] == "independent" else 3)
        assert [(t["offset_px"], t["first"]) for t in r["gpu_ms"]] == [
            (px, first) for px in range(0, 24, 2) for first in ("untrimmed", "planned")]
    print("Matched recorded results for 41 margins, 156 circle layouts and 192 photo pairs")


def timings(folder):
    report = verify(folder)
    assert report == json.loads((folder/"results.json").read_text())
    trials = []
    for name, _, width, mode, hz, build in sequence():
        trace = json.loads((folder/name).read_text())
        r = measure(trace, width, mode, hz, 3, fixed=True)
        assert r["delivery_complete"] and r["idle_submissions"] == 0
        if r["warmup_missing"]:
            print(folder.name, name, "missing warmup steps", r["warmup_missing_updates"])
        trials.append(dict(build=build, **r))
    return report, trials


def summarize(name, trials):
    for hz in (60, 120):
        for build in ("before", "after"):
            rows = [r for r in trials if r["build"] == build and r["target_hz"] == hz]
            rate = 119000 * len(rows) / sum(r["visible_span_ms"] for r in rows)
            print(f"{name} {hz} Hz {build} · {sum(r['presented'] for r in rows)} delivered · "
                  f"{sum(r['warmup_missing'] for r in rows)} missing warmups · "
                  f"{median(r['queue_to_screen_p95_ms'] for r in rows):.3f} ms enqueue p95 · "
                  f"{median(r['latency_p95_ms'] for r in rows):.3f} ms handler p95 · "
                  f"{rate:.2f}/s · {sum(r['estimated_missed_slots'] for r in rows)} estimated missed slots · "
                  f"{sum(r['within_budget'] for r in rows)}/{len(rows)} windows within p95 budget")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to verify the archive")
    offscreen(HERE/"offscreen")
    first, a = timings(HERE/"first")
    repeat, b = timings(HERE/"repeat")
    assert first["probes"] == repeat["probes"] and first["conditions"] == repeat["conditions"]
    startup = json.loads((HERE/"startup"/"results.json").read_text())
    assert startup["probes"] == first["probes"] and startup["conditions"] == first["conditions"]
    summarize("First", a)
    summarize("Repeat", b)
    summarize("Pooled", a+b)
