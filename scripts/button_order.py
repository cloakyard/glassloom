#!/usr/bin/env python3
"""Audit the 24 Brick trials from compare-button --presentation [--reverse]."""
import argparse
from itertools import groupby
import json
from math import isfinite
from pathlib import Path
import runpy

import numpy as np

from button_scroll_metrics import positions_for, reference
from toolbar_metrics import indexed_recordings

VERIFY = runpy.run_path(str(Path(__file__).with_name("verify-button-presentation.py")))
APPS = VERIFY["APPS"]
OFFSETS = VERIFY["OFFSETS"].tolist()
VERDICTS = ("ordered", "unverified", "failed", "regressed")


def regressions(samples):
    """Compare successive observations. Direction changes in the command itself are normal."""
    result = []
    for i, ((a, start, left), (b, end, right)) in enumerate(zip(samples, samples[1:])):
        # Distinct steps at one timestamp have no defensible internal order.
        # Do not bridge that ambiguity or resolve it from callback arrival.
        if a is None or b is None or a <= b:
            continue
        recovery = next((t for step, t, _ in samples[i+2:] if step is not None and step >= a), None)
        pair = dict(steps=[a, b], lost_steps=a-b, times_ms=[round(start, 3), round(end, 3)],
                    gap_ms=round(end-start, 3),
                    next_at_or_beyond_ms=round(recovery-end, 3) if recovery is not None else None)
        if left and right:
            pair["drawables"] = [[drawable(r) for r in rows] for rows in (left, right)]
            if len(left) == len(right) == 1:
                pair["encoding_lead_ms"] = round(left[0]["encoded_ms"]-right[0]["encoded_ms"], 3)
        result.append(pair)
    return result


def drawable(row):
    details = dict(id=row["id"], step=row["step"], offset_pt=-row["image_x_px"]/2,
                   transaction=row["transaction"],
                   path="transaction" if row["transaction"] else "command-buffer")
    for field in ("encoded_ms", "gpu_end_ms", "presented_ms", "callback_ms"):
        if field in row:
            details[field] = round(row[field], 3)
    return details


def metal_order(rows):
    """Step IDs come from the input trace. The existing verifier checks the independent image tag."""
    for row in rows:
        assert row["transaction"] in (0, 1), "Unknown presentation path"
        for k in ("encoded_ms", "gpu_end_ms", "presented_ms", "callback_ms"):
            if k in row:
                assert type(row[k]) in (int, float) and isfinite(row[k]) and row[k] >= 0, k
    shown = sorted((r for r in rows if r.get("presented_ms", 0)), key=lambda r: r["presented_ms"])
    samples, conflicts = [], []
    ties = 0
    for stamp, group in groupby(shown, key=lambda r: r["presented_ms"]):
        members = list(group)
        if len(members) > 1:
            ties += 1
        step = int(members[0]["step"])
        if any(r["step"] != step for r in members):
            conflicts.append(dict(ms=round(stamp, 3), ids=[r["id"] for r in members],
                                  steps=[r["step"] for r in members],
                                  transactions=[r["transaction"] for r in members]))
            step = None
        samples.append((step, stamp, members))
    return dict(tied_stamps=ties, ambiguous=conflicts, reversals=regressions(samples),
                missing_callback_clock=sum("presented_ms" in r and "callback_ms" not in r for r in rows),
                last_step=samples[-1][0] if samples else None)


def stream_order(path, chart, times):
    # Recover the whole sequence. The legacy first-appearance table intentionally
    # discards later visits, including the stale frames we need to locate.
    atlas, index = indexed_recordings([path], path/"frames.webp", (224, 80))
    offsets, _ = positions_for(atlas, chart, path)
    stream = offsets[index[path]].tolist()
    changes = VERIFY["changes"](stream, times)
    # Keep the last repeated crop before a jump for the inter-sample gap.
    steps = {stamp: step for step, stamp in changes}
    samples, current = [], 0
    for stamp in times:
        current = steps.get(stamp, current)
        samples.append((current, stamp, None))
    return regressions(samples)


def latency(series):
    values = list(series.values())
    return dict(positions=len(values), median_ms=round(float(np.median(values)), 3) if values else None,
                p95_ms=round(float(np.percentile(values, 95)), 3) if values else None)


def inspect(path, chart, *, queue_only=False):
    theme, app = path.parent.parent.name, path.parent.name
    result, timings = VERIFY["measure"](path, theme, app, chart)
    data = json.loads((path/"timeline.json").read_text())
    stream = stream_order(path, chart, data["frames_ms"])
    trial = dict(stream=latency(timings["stream"]), stream_reversals=stream,
                 final=result["final"], issues=list(result["outside"]))
    if app == "layer":
        # move_backdrop reports -1 for a declined request. A nonnegative
        # duration acknowledges acceptance or coalescing, not a presentation.
        costs = [r["layer_us"] for r in data["receipts"]]
        assert all(type(x) in (int, float) and isfinite(x) and x >= 0 for x in costs)
        trial["accepted_hints"] = len(costs)
    uncertain = False
    regressed = bool(stream)
    if app != "swiftui":
        metal = metal_order(data["drawables"])
        trial["metal"] = metal
        metal.update(latency(timings["metal"]))
        # Identify matching *positions*, not drawable identities, in the
        # independent window capture. Its timestamps cannot break Metal ties.
        first = {step: data["events"][step-1]["ms"]+delay for step, delay in timings["stream"].items()}
        for tie in metal["ambiguous"]:
            tie["first_window_steps"] = sorted(set(tie["steps"]) & first.keys(), key=first.get)
        for key in ("presented", "pending", "skipped", "failed_buffers", "transactions"):
            metal[key] = result[key]
        if queue_only and metal["transactions"]:
            trial["issues"].append("transaction on command-buffer-only path")
        regressed |= bool(metal["reversals"])
        uncertain = bool(metal["ambiguous"] or metal["missing_callback_clock"])
    # An unchanged initial image also has offset zero. Require an actual
    # return to the last command on each time-resolved signal.
    trial["returned"] = (all(value == 0 for value in trial["final"].values())
                         and all(len(OFFSETS) in series for series in timings.values())
                         and data["views"][-1]["step"] == len(OFFSETS)
                         and (app == "swiftui" or metal["last_step"] == len(OFFSETS)))
    if regressed:
        trial["verdict"] = "regressed"
    elif trial["issues"] or not trial["returned"]:
        trial["verdict"] = "failed"
    else:
        trial["verdict"] = "unverified" if uncertain else "ordered"
    return trial, result, timings


def severity(pairs):
    return dict(reversals=len(pairs), worst_steps=max((p["lost_steps"] for p in pairs), default=0),
                max_gap_ms=max((p["gap_ms"] for p in pairs), default=None))


def audit(root, *, queue_only=False):
    direction = (root/"reversed.txt").read_text().strip()
    assert direction in ("yes", "no"), "Unknown launch order"
    keys = [f"{theme}/{app}/brick-{i}" for theme in ("light", "dark") for app in APPS for i in range(1, 5)]
    folders = {str(p.parent.relative_to(root)) for theme in ("light", "dark")
               for p in (root/theme).glob("*/brick-*/timeline.json")}
    assert folders == set(keys), "Expected exactly 24 standard --presentation trials"
    chart = reference("brick")
    runs, results, timings, summary = {}, {}, {}, {}
    for key in keys:
        runs[key], results[key], timings[key] = inspect(root/key, chart, queue_only=queue_only)
    os, = {r["os"] for r in results.values()}
    for app in APPS:
        trials = [r for key, r in runs.items() if key.split("/")[1] == app]
        stats = VERIFY["summary"](results, timings, app)
        if app == "layer":
            stats["accepted_hints"] = sum(r["accepted_hints"] for r in trials)
            assert stats["accepted_hints"] == stats["requested"]
        stats["correct_returns"] = sum(r["returned"] for r in trials)
        stats["verdict"] = max((r["verdict"] for r in trials), key=VERDICTS.index)
        stats["stream"].update(severity([p for r in trials for p in r["stream_reversals"]]))
        if app != "swiftui":
            metal = [r["metal"] for r in trials]
            stats["metal"].update(severity([p for r in metal for p in r["reversals"]]),
                                  ambiguous_stamps=sum(len(r["ambiguous"]) for r in metal),
                                  tied_stamps=sum(r["tied_stamps"] for r in metal),
                                  missing_callback_clock=sum(r["missing_callback_clock"] for r in metal))
        summary[app] = stats
    return dict(os=os, input="local wheel", reversed=direction == "yes", queue_only=queue_only,
                timing="First appearance per step, including tied timestamps. Window samples and Metal "
                       "presentations measure different stages. Window positions cannot identify drawables.",
                order="Strict adjacent drops only. Mixed-step ties block a passing verdict. "
                      "Next at or beyond measures time from the stale sample to the next observed catch-up.",
                summary=summary, runs=runs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--queue-only", action="store_true",
                        help="Require ordered command-buffer presentation in both GPUI schedules")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--report-only", action="store_true", help="Retain failed trials for inspection")
    mode.add_argument("--check-recorded", action="store_true",
                      help="Reproduce order.json, preserving historical failures unless --queue-only is set")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Verification requires assertions")
    result = audit(args.root, queue_only=args.queue_only)
    output = args.root/"order.json"
    if args.check_recorded:
        assert json.loads(output.read_text()) == result, f"Changed button order results at {output}"
    else:
        output.write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")
    for app, stats in result["summary"].items():
        stream, metal = stats["stream"], stats.get("metal")
        line = (f"{app} {stats['verdict']} · {stats['correct_returns']}/{stats['trials']} returned · "
                f"stream {stream['reversals']} regressions, {stream['positions']}/{stats['requested']} steps")
        if metal:
            line += (f" · Metal {metal['reversals']} regressions, {metal['ambiguous_stamps']} mixed ties, "
                     f"{stats['pending']} pending, {stats['transactions']} transactions")
        if app == "layer":
            line += f" · {stats['accepted_hints']}/{stats['requested']} hints accepted"
        print(line)
    bad = [app for app, stats in result["summary"].items() if stats["verdict"] != "ordered"]
    queue_failure = args.queue_only and any(app != "swiftui" for app in bad)
    if not args.report_only and (queue_failure or (not args.check_recorded and bad)):
        raise SystemExit(f"Ordering failed or unverified. See {output}")


if __name__ == "__main__":
    main()
