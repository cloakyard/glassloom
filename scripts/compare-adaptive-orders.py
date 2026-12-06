#!/usr/bin/env python3
"""Compare both adaptive launch orders after regrading their frame archives."""
import argparse
import json
from pathlib import Path
from statistics import median

APPS = ("swiftui", "gpui", "adaptive", "timeout")


def intervals(data):
    """Use actual dispatches. Omit the deliberate pause after step 432."""
    events = data["events"]
    receipts = data["receipts"]
    assert len(events) == len(receipts) == 433
    assert all(r["step"] == i and e["ms"] <= r["ms"] for i, (e, r) in enumerate(zip(events, receipts), 1))
    assert all(a["ms"] < b["ms"] for a, b in zip(receipts, events[1:]))
    return [b["ms"]-a["ms"] for a, b in zip(events[:431], events[1:432])]


def timing(data, gaps, step):
    i = step-1
    event = data["events"][i]
    return dict(step=step, prior_ms=round(gaps[i-1], 3) if i else None,
                next_ms=round(gaps[i], 3) if i < len(gaps) else None,
                dispatch_lag_ms=round(event["ms"]-event["callback_ms"], 3),
                receipt_lag_ms=round(data["receipts"][i]["ms"]-event["ms"], 3))


def inspect_trial(data, row):
    gaps = intervals(data)
    stages = {"view": {v["step"] for v in data["views"]}}
    if "drawables" in data:
        frames = data["drawables"]
        stages["encoded"] = {f["step"] for f in frames}
        stages["metal"] = {f["step"] for f in frames if f.get("presented_ms", 0) > 0}
    missing = []
    for step in range(1, 433):
        absent = [stage for stage, seen in stages.items() if step not in seen]
        if absent:
            missing.append(dict(**timing(data, gaps, step), absent=absent))
    for name, seen in stages.items():
        # The position decoder leaves the turn ambiguous if it missed
        # the peak. The instrumented input IDs still identify skipped steps.
        decoded = row[name]["missing"]
        if decoded is not None:
            assert decoded == sorted(set(range(1, 433))-seen), name
    # Exploratory split chosen after inspecting the two orders. The last
    # moving step has no following interval before the deliberate pause.
    short = {i for i, gap in enumerate(gaps, 1) if gap < 4}
    longer = set(range(1, len(gaps)+1)) - short
    return dict(missing=missing, min_gap_ms=round(min(gaps), 3),
                under_4_ms=dict(intervals=len(short), missed_views=len(short-stages["view"])),
                at_least_4_ms=dict(intervals=len(longer), missed_views=len(longer-stages["view"])),
                median_gap_ms=round(median(gaps), 3),
                step_61=timing(data, gaps, 61),
                first_stop_step=next((s["step"] for s in data.get("repeat_stops", [])), None))


def totals(rows):
    assert len(rows) == 4
    result = dict(window_changes=sum(r["window"]["positions"] for r in rows),
                  final_stills=sum(r["still"] == 335 for r in rows))
    if "metal" in rows[0]:
        rest = [phase for r in rows for phase in r["rest"].values()]
        isolated = [r["rest"]["isolated"]["first_ms"] for r in rows]
        result.update(moving_positions=sum(r["metal"]["positions"] for r in rows),
                      submissions=sum(r["submitted"] for r in rows),
                      resting_submissions=sum(p["submitted"] for p in rest),
                      confirmed_stops=sum(p["reason"] == "confirmed" for p in rest),
                      timeout_stops=sum(p["reason"] == "timeout" for p in rest),
                      isolated_median_ms=round(median(isolated), 3) if None not in isolated else None)
    return result


def compare(root):
    result = {}
    for order, folder in (("original", root), ("reverse", root/"repeat")):
        report = json.loads((folder/"results.json").read_text())
        assert report["reversed"] == (order == "reverse") and report["processes"] == 16
        runs = report["runs"]
        assert set(runs) == {f"{theme}/{app}/{rate}" for theme in ("light", "dark")
                             for app in APPS for rate in (60, 120)}
        trials = {}
        for key, row in runs.items():
            data = json.loads((folder/key/"timeline.json").read_text())
            assert row["process"] == data["process_id"]
            trials[key] = inspect_trial(data, row)
        summary = {app: totals([v for k, v in runs.items() if k.split("/")[1] == app]) for app in APPS}
        shifts = {}
        for theme in ("light", "dark"):
            for rate in (60, 120):
                a = runs[f"{theme}/adaptive/{rate}"]["rest"]["isolated"]["first_ms"]
                b = runs[f"{theme}/gpui/{rate}"]["rest"]["isolated"]["first_ms"]
                shifts[f"{theme}/{rate}"] = round(a-b, 3) if a is not None and b is not None else None
        result[order] = dict(summary=summary, trials=trials, adaptive_minus_default_ms=shifts)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    report = compare(args.root)
    output = args.root/"orders.json"
    if args.check_recorded:
        assert json.loads(output.read_text()) == report, output
        print("Reproduced both launch orders", output)
    else:
        output.write_text(json.dumps(report, indent=2, sort_keys=True)+"\n")
        print("Saved", output)
