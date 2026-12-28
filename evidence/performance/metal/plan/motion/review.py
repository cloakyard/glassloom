"""Regrade both travel captures and group per-window results by input rate."""
import json
from pathlib import Path
import runpy
from statistics import median

HERE = Path(__file__).resolve().parent
verify = runpy.run_path(str(HERE.parents[1] / "travel/check.py"))["verify"]


def load(folder):
    report = verify(folder, same_plan=True)
    assert report == json.loads((folder / "results.json").read_text()), folder
    return report


def review(first, repeat):
    for key in ("conditions", "probes", "cycles"):
        assert first[key] == repeat[key], f"Changed {key} between trials"
    assert first["probes"]["before"] != first["probes"]["after"]
    for title, report in [("First", first), ("Repeat", repeat)]:
        print(title)
        for hz in (60, 120):
            for build in ("before", "after"):
                rows = [r for r in report["runs"] if r["target_hz"] == hz and r["build"] == build]
                assert len(rows) == 4
                assert all(r["mode"] == "travel" and r["presented"] == 120 and
                           not r["missing_steps"] and not r["idle_submissions"] for r in rows)
                values = [median(r[k] for r in rows) for k in (
                    "queue_to_screen_p95_ms", "post_gpu_p95_ms", "first_gpu_p95_ms", "delivered_hz")]
                print(hz, build, "queue p95, post-GPU p95, GPU p95, positions/s",
                      *(round(v, 4) for v in values),
                      "missing warmups", sum(len(r["missing_warmups"]) for r in rows),
                      "estimated missed slots", sum(r["estimated_missed_slots"] for r in rows),
                      "within budget", sum(r["within_budget"] for r in rows))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions to verify captures")
    trials = [HERE / name for name in ("live", "repeat")]
    traces = [{r["trace_sha256"] for r in json.loads((path / "captures.json").read_text())}
              for path in trials]
    assert len(traces[0] | traces[1]) == 32, "Repeated traces"
    review(*(load(path) for path in trials))
