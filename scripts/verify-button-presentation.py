#!/usr/bin/env python3
"""Trace a 48 pt Brick reversal from local wheel input through presentation and capture."""
import argparse
import json
from pathlib import Path

import numpy as np

from button_scroll_metrics import positions_for, reference, still
from toolbar_metrics import recorded_frames

OFFSETS = np.r_[1:49, 47:-1:-1]
APPS = {"swiftui": "swiftui", "gpui": "default", "layer": "layer"}


def changes(offsets, times):
    """Decode the two legs from position alone, without assuming one frame per event."""
    assert len(times) == len(offsets) and max(offsets) == 48
    peak = offsets.index(48)
    steps = []
    previous = 0
    for i, (x, ms) in enumerate(zip(offsets, times, strict=True)):
        if x != previous:
            steps.append((x if i <= peak else 96-x, ms))
        previous = x
    return steps


def measure(path, theme, app, chart, check_repeats=False):
    data = json.loads((path/"timeline.json").read_text())
    assert data["schedule"] == APPS[app] and data["key"] and data["scale"] == 2
    assert data["input"] == "wheel" and data["photo"] == "brick" and data["dark"] == (theme == "dark")
    assert data["actions"] == 0 and data["focus"] == -1
    assert not any(data[k] for k in ("increaseContrast", "reduceMotion", "reduceTransparency", "keyboardNavigation"))
    events, receipts, views = (data[k] for k in ("events", "receipts", "views"))
    assert [e["offset"] for e in events] == OFFSETS.tolist()
    assert [e["offset"] for e in receipts] == OFFSETS.tolist()
    assert all(r["kind"] == 2 and r["step"] == i+1 and events[i]["ms"] <= r["ms"]
               for i, r in enumerate(receipts))
    assert all(a["ms"] < b["ms"] for a, b in zip(receipts, events[1:]))
    assert events[48]["ms"] - events[47]["ms"] >= 95
    if app in ("layer", "deferred"):
        assert all(r["layer_us"] >= 0 for r in receipts)
    assert np.all(np.diff([v["step"] for v in views]) > 0)
    assert all(1 <= v["step"] <= 96 and v["offset"] == OFFSETS[v["step"]-1]
               and v["ms"] >= receipts[v["step"]-1]["ms"] for v in views)
    times = data["frames_ms"]
    assert times[0] < 0 and np.all(np.diff(times) > 0)
    images = recorded_frames(path, len(times), compact=True, dimensions=(224, 80))
    positions, correlation = positions_for(np.concatenate((images, still(path/"return.png")[None])), chart, path)
    assert positions[0] == 0
    stream = changes(positions[:-1].tolist(), times)
    last = events[-1]["ms"]
    result = dict(os=data["os"], view_count=len(views), stream_steps=len(stream), min_correlation=round(correlation, 5),
                  final=dict(view=views[-1]["offset"], stream=int(positions[-2]), still=int(positions[-1])),
                  last_stream_ms=round(times[-1]-last, 3))
    issues = []
    timings = {}
    def evaluate(stage, steps):
        ids = [i for i, _ in steps]
        if not np.all(np.diff(ids) > 0):
            issues.append(stage+" out of order")
        if any(ms < events[i-1]["ms"] for i, ms in steps):
            issues.append(stage+" before input")
        timings[stage] = {i: ms-events[i-1]["ms"] for i, ms in steps}
        result[stage+"_missing"] = sorted(set(range(1, 97))-set(ids))
        result[stage+"_return_ms"] = next((round(ms-last, 3) for step, ms in steps if step == 96), None)
    evaluate("stream", stream)
    if app == "swiftui":
        assert "drawables" not in data
    else:
        rows = data["drawables"]
        assert rows and np.all(np.diff([r["id"] for r in rows]) > 0)
        assert np.all(np.diff([r["encoded_ms"] for r in rows]) > 0)
        assert all(0 <= -r["image_x_px"] <= 96 and r["image_x_px"] % 2 == 0 for r in rows)
        shown = sorted((r for r in rows if r.get("presented_ms", 0) > 0), key=lambda r: r["presented_ms"])
        assert shown
        for stage, frames, stamp in (("encoded", rows, "encoded_ms"), ("metal", shown, "presented_ms")):
            offsets = [int(-r["image_x_px"]/2) for r in frames]
            result["final"][stage] = offsets[-1]
            evaluate(stage, changes(offsets, [r[stamp] for r in frames]))
        if any(r["step"] < 1 or r["step"] > 96 or r["step"] != int(r["step"]) for r in rows):
            raise ValueError(f"Invalid step in {path}")
        if any(r["presented_ms"] < r["encoded_ms"] for r in shown):
            issues.append("presentation before encoding")
        if any(r["image_x_px"] != -2 * OFFSETS[int(r["step"])-1] for r in rows):
            issues.append("scene differs from latest input")
        if check_repeats:
            # Check the actual encoded positions. A trial label alone cannot
            # establish that the renderer used the experimental scheduling.
            result["repeats_under_32ms"] = sum(
                a["step"] == b["step"] and b["encoded_ms"] - events[int(b["step"])-1]["ms"] < 32
                for a, b in zip(rows, rows[1:]))
            if app == "deferred" and result["repeats_under_32ms"]:
                issues.append("early repeated submission")
        result.update(submitted=len(rows), transactions=int(sum(r["transaction"] for r in rows)),
                      transaction_skips=sum(r["transaction"] == 1 and r.get("presented_ms") == 0 for r in rows),
                      presented=len(shown), skipped=sum(r.get("presented_ms") == 0 for r in rows),
                      pending=sum("presented_ms" not in r for r in rows),
                      failed_buffers=sum(r.get("completed") != 1 for r in rows),
                      last_metal_ms=round(shown[-1]["presented_ms"]-last, 3))
        if result["failed_buffers"] or result["pending"]:
            issues.append("incomplete callbacks")
    issues.extend(stage+" final offset" for stage, offset in result["final"].items() if offset != 0)
    result["outside"] = issues
    return result, timings


def summary(runs, timings, app):
    keys = [key for key in runs if key.split("/")[1] == app]
    trials = [runs[key] for key in keys]
    result = dict(trials=len(keys), requested=len(keys)*96, evaluated=sum(t["view_count"] for t in trials),
                  correct_returns=sum(all(x == 0 for x in t["final"].values()) for t in trials))
    for stage in (["stream"] if app == "swiftui" else ["stream", "encoded", "metal"]):
        values = [v for key in keys for v in timings[key][stage].values()]
        result[stage] = dict(positions=len(values), median_ms=round(float(np.median(values)), 3),
                             p95_ms=round(float(np.percentile(values, 95)), 3))
    if app != "swiftui":
        for name in ("submitted", "presented", "skipped", "pending", "failed_buffers", "transactions", "transaction_skips"):
            result[name] = sum(t[name] for t in trials)
        if "repeats_under_32ms" in trials[0]:
            result["repeats_under_32ms"] = sum(t["repeats_under_32ms"] for t in trials)
        result["stream_only"] = sum(len(set(t["metal_missing"])-set(t["stream_missing"])) for t in trials)
        result["metal_only"] = sum(len(set(t["stream_missing"])-set(t["metal_missing"])) for t in trials)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--defer-repeats", action="store_true")
    args = parser.parse_args()
    if args.defer_repeats:
        APPS["deferred"] = "deferred"
    assert (args.root/"light"/"deferred").exists() == args.defer_repeats, "Check --defer-repeats"
    chart = reference("brick")
    runs, timings = {}, {}
    for theme in ("light", "dark"):
        for app in APPS:
            for i in range(1, 5):
                key = f"{theme}/{app}/brick-{i}"
                runs[key], timings[key] = measure(args.root/key, theme, app, chart, args.defer_repeats)
    assert len({t["os"] for t in runs.values()}) == 1
    order = (args.root/"reversed.txt").read_text().strip()
    assert order in ("yes", "no")
    result = dict(reversed=order == "yes", runs=runs,
                  summary={app: summary(runs, timings, app) for app in APPS})
    output = args.root/"results.json"
    failures = {key: run["outside"] for key, run in runs.items() if run["outside"]}
    if args.check_recorded:
        assert json.loads(output.read_text()) == result, output
        print("Reproduced recorded presentation results", output, failures)
    else:
        output.write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")
        if failures:
            raise SystemExit(f"Presentation failures {failures}. Results saved in {output}")
        print("All recorded returns reached zero", output)
