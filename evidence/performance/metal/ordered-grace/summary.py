"""Regrade the ordered input guard and the separate rate preference experiment."""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3]))
from check import verify
from ordered_repeats import analyze
from metal_deadlines import diagnose


def read(file):
    return json.loads(file.read_text())


def compare(names, probes, conditions):
    builds = {}
    for trial in names:
        folder = HERE / trial
        study = analyze(folder)
        assert study["status"] == "ordered" and study["probes"] == probes
        assert study["conditions"] == conditions
        assert study == read(HERE / f"{trial}-counts.json")
        scores = read(folder / "results.json")
        if trial == "pause" or trial in ("rate", "confirm"):
            assert verify(folder, hint=trial != "pause") == scores
        for name, row in zip(study["windows"], scores["runs"], strict=True):
            trace = read(folder / name)
            if trial in ("live", "repeat"):
                assert "restart_ms" not in trace and "rate_hint" not in trace
            assert name.endswith(f'-{row["build"]}.json')
            work = study["windows"][name]
            key = row["build"]
            arm = builds.setdefault(key, dict(counts=Counter(), readings={}, duplicates=[]))
            arm["counts"].update(work["counts"])
            arm["duplicates"].extend(e["gpu_ms"] for e in work["events"] if e["kind"] == "duplicates")
            cell = f'{row["width"]}-{row["target_hz"]}'
            sample = arm["readings"].setdefault(cell, dict(queue=[], pending=Counter(), resume=[]))
            sample["queue"].append(row["queue_to_screen_p95_ms"])
            sample["pending"].update(work["prior_pending_at_enqueue"])
            stages, _, _ = diagnose(trace, row)
            arm["counts"].update(measured=stages["updates"], over=stages["over_budget"],
                                 after_gpu_over=stages["after_gpu_only"] + stages["both"],
                                 execution_over=stages["execution_over"])
            if trial == "pause":
                times = [r["presented"] for r in trace["drawables"] if r["x"] == -146 and r["presented"]]
                sample["resume"].append(round(min(times) - dict(trace["wheel_queued"])[73], 3))
            if "rate_hint" in trace:
                arm["counts"]["rate_callbacks"] += trace["rate_hint"]["callbacks"]
    for arm in builds.values():
        arm["duplicate_gpu_ms"] = round(sum(arm.pop("duplicates")), 4)
        for sample in arm["readings"].values():
            sample["median_p95_ms"] = round(median(sample["queue"]), 4)
            if not sample["resume"]:
                sample.pop("resume")
    return builds


def summarize():
    live = read(HERE / "live/results.json")
    probes, conditions = live["probes"], live["conditions"]
    rate = read(HERE / "rate/results.json")["probes"]
    assert rate["before"] == probes["after"] and rate["after"] not in probes.values()
    return dict(movement=compare(("live", "repeat"), probes, conditions),
                restart=compare(("pause",), probes, conditions),
                rate_request=compare(("rate", "confirm"), rate, conditions))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-recorded", action="store_true")
    if not __debug__:
        parser.error("Use assertions when verifying presentation records")
    args = parser.parse_args()
    report = summarize()
    if args.check_recorded:
        assert report == read(HERE / "summary.json")
    else:
        (HERE / "summary.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    for study, results in report.items():
        for arm, row in results.items():
            print(study, arm, dict(row["counts"]))
