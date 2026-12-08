#!/usr/bin/env python3
"""Compare repeated held crossings with SwiftUI using unshifted presentation times."""
import argparse
import json
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image

from switch_recording import Recording, edge_error, rim

CROSSINGS = [f"{direction}-{i}" for i in range(6) for direction in ("out", "back")]
TURNS = [90, 150, 230]
PHASES = ["off", "lift", *CROSSINGS,
          *(f"{leg}-{ms}" for ms in TURNS for leg in ("turn", "return")),
          "cancel", "again", "commit", "released"]


def average(values):
    return round(float(np.mean(values)), 3)


def resting(frame, right):
    core = np.flatnonzero(frame[52].min(axis=1) > 235)
    assert 62 <= len(core) <= 66 and np.all(np.diff(core) == 1)
    assert abs((core[0]+core[-1]+1-160)/4 - (9 if right else -9)) <= 1


def trace(run, name, duration=350):
    # Recording.at selects the last already presented image. Never shift one
    # renderer in time to minimize a discrepancy or smooth over skipped frames.
    return np.array([rim(run.at(name, ms)) for ms in range(0, duration+1, 10)])


def crossing(run, name, timing=False):
    sign = 1 if name.startswith("out-") else -1
    dt = run.times-run.events[name]["ms"]
    ids = np.flatnonzero((dt >= 0) & (dt <= 700))
    assert len(ids) >= 12 and dt[ids[-1]] >= 350, name
    centers, spans = np.array([rim(run.frames[i]) for i in ids]).T
    centers *= sign
    assert centers[0] < -7 and abs(centers[-1]-9) <= 0.5, name
    assert 9.5 <= centers.max() <= 11, name
    assert spans.max() > spans[-1] and spans.max() <= 54, name
    first = int(np.flatnonzero(centers >= 0)[0])
    last = int(np.flatnonzero(abs(centers-9) > .5)[-1])
    result = dict(crossing_ms=round(float(dt[ids[first]]), 2),
                  settled_ms=round(float(dt[ids[last+1]]), 2),
                  peak_span_pt=float(spans.max()), held_span_pt=float(spans[-1]),
                  overshoot_pt=float(centers.max()-9))
    if timing:
        # The midpoint could have been reached anywhere inside this interval.
        # ScreenCaptureKit spacing is not a GPU frame-time measurement.
        result["midpoint_interval_ms"] = round(float(dt[ids[first]]-dt[ids[first-1]]), 2)
    return result


def inspect(run, timing=False):
    last = 0
    for name, event in run.events.items():
        assert last <= event["ms"] < event["end"]
        last = event["end"]
        expected = int(name == "released")
        assert (event["value"], event["changes"]) == (expected, expected), event
        if name in ("off", "cancel", "released"):
            resting(run.at(name, last-event["ms"]), expected)
        if name in CROSSINGS:
            assert last - event["ms"] >= 700
    early = run.events["released"]["ms"]-run.events["commit"]["ms"]
    assert 90 <= early <= 145
    held = rim(run.at("lift", 395))
    assert abs(held[0]+9) < 1 and 48 <= held[1] <= 53
    legs = {name: crossing(run, name, timing) for name in CROSSINGS}
    turns = {}
    for delay in TURNS:
        name = f"return-{delay}"
        actual = run.events[name]["ms"] - run.events[f"turn-{delay}"]["ms"]
        assert abs(actual-delay) < 40
        positions = trace(run, name, 400)[:, 0]
        assert np.ptp(positions) > 4 and abs(rim(run.at(name, 700))[0]+9) < 1
        turns[str(delay)] = dict(outward_ms=round(actual, 2), peak_pt=float(positions.max()))
    return dict(os=run.os, changes=1, held_span_pt=held[1], crossings=legs, turns=turns,
                median_crossing_ms=round(float(np.median([r["crossing_ms"] for r in legs.values()])), 2))


def motion_error(ref, other):
    errors = abs(ref-other)
    return dict(center_mae_pt=average(errors[:, 0]), span_mae_pt=average(errors[:, 1]))


def compare(root, theme, turns=False):
    apps = ["swiftui", "gpui"]
    if (root/theme/"previous").is_dir():
        apps.insert(1, "previous")
    runs = {app: Recording(root/theme/app, theme, PHASES) for app in apps}
    scores = {app: inspect(run, turns) for app, run in runs.items()}
    native = runs["swiftui"]
    for app in apps[1:]:
        run, score = runs[app], scores[app]
        assert native.os == run.os
        for name, leg in score["crossings"].items():
            leg.update(motion_error(trace(native, name), trace(run, name)))
            leg["crossing_error_ms"] = round(abs(leg["crossing_ms"]-scores["swiftui"]["crossings"][name]["crossing_ms"]), 2)
            if turns:
                leg["held"] = edge_error(native.at(name, 700), run.at(name, 700), name.startswith("out-"))
        for key, turn in score["turns"].items():
            name = "return-"+key
            turn.update(motion_error(trace(native, name, 400), trace(run, name, 400)))
        for metric in ("center_mae_pt", "span_mae_pt", "crossing_error_ms"):
            score[metric] = average([r[metric] for r in score["crossings"].values()])
        # Full held crop, including the side strokes and the reflected edge.
        score["held_mae_255"] = average([abs(native.at(name, 700).astype(float)-run.at(name, 700))[16:88, 10:150]
                                         for name in CROSSINGS])
    return scores, runs


def movie(path, runs):
    # Quarter-speed excerpts, always using the first pair of crossings.
    assert list(runs) == ["swiftui", "previous", "gpui"]
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", "480x104", "-r", "30", "-i", "-", "-c:v", "libx264", "-crf", "14",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path.with_suffix(".mp4"))]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as writer:
        for name, count in [("lift", 48), ("out-0", 84), ("back-0", 84), ("turn-150", 78)]:
            for index in range(count):
                images = [run.at(name, index*1000/120) for run in runs.values()]
                frame = np.concatenate(images, axis=1)
                if name == "out-0" and index == 18:
                    Image.fromarray(frame).save(path.with_suffix(".png"))
                writer.stdin.write(frame.tobytes())
        writer.stdin.close()
        assert writer.wait() == 0


def summarize(trials):
    result = {}
    for app in ("previous", "gpui"):
        result[app] = {}
        for theme in ("light", "dark", "both"):
            rows = [row[app] for trial in trials for key, row in trial.items() if theme in (key, "both")]
            legs = [leg for row in rows for leg in row["crossings"].values()]
            metrics = {k: average([leg[k] for leg in legs]) for k in
                       ("center_mae_pt", "span_mae_pt", "crossing_error_ms", "settled_ms", "peak_span_pt")}
            metrics.update(count=len(legs), worst_crossing_ms=max(leg["crossing_error_ms"] for leg in legs),
                           held_mae_255=average([r["held_mae_255"] for r in rows]),
                           reversals={str(delay): {k: average([r["turns"][str(delay)][k] for r in rows])
                                                   for k in ("center_mae_pt", "span_mae_pt")} for delay in TURNS})
            result[app][theme] = metrics
    return result


def turn_summary(trials):
    summary = summarize(trials)
    for app in ("swiftui", "previous", "gpui"):
        rows = [row[app] for trial in trials for row in trial.values()]
        legs = [leg for row in rows for leg in row["crossings"].values()]
        gaps = [leg["midpoint_interval_ms"] for leg in legs]
        assert len(gaps) == 48 and min(gaps) > 0
        summary.setdefault(app, {})["midpoint_intervals_ms"] = dict(
            median=round(float(np.median(gaps)), 2), largest=max(gaps),
            over_25_ms=sum(gap > 25 for gap in gaps))
        if app == "swiftui":
            continue
        summary[app]["both"]["turn_mae_pt"] = average(
            [turn["center_mae_pt"] for row in rows for turn in row["turns"].values()])
        for theme in ("light", "dark"):
            by_side = {}
            for prefix in ("out", "back"):
                held = [leg["held"] for trial in trials
                        for name, leg in trial[theme][app]["crossings"].items() if name.startswith(prefix)]
                assert len(held) == 12
                by_side[prefix] = {key: average([item[key] for item in held]) for key in held[0]}
            summary[app][theme]["held"] = by_side
    summary["turn_target_met"] = summary["gpui"]["both"]["turn_mae_pt"] < summary["previous"]["both"]["turn_mae_pt"]
    return summary


def check_turns(summary):
    before, after = [summary[app] for app in ("previous", "gpui")]
    for side in ("out", "back"):
        a, b = [report["dark"]["held"][side] for report in (before, after)]
        for key in ("reflection", "crop"):
            assert b[key] < a[key], (side, key, a, b)
        assert abs(a["interior"] - b["interior"]) < .1
    assert abs(before["light"]["held_mae_255"] - after["light"]["held_mae_255"]) < .1



def check_series(trials, summary):
    for trial in trials:
        for theme in ("light", "dark"):
            row = trial[theme]
            assert row["gpui"]["span_mae_pt"] < row["previous"]["span_mae_pt"]
            assert abs(row["gpui"]["held_mae_255"] - row["previous"]["held_mae_255"]) < 0.1
    before, after = [summary[app]["both"] for app in ("previous", "gpui")]
    assert before["count"] == after["count"] == 48
    for metric in ("center_mae_pt", "span_mae_pt", "crossing_error_ms"):
        assert after[metric] < before[metric], (metric, before[metric], after[metric])


def save(path, data, check):
    if check:
        assert data == json.loads(path.read_text()), path
    else:
        path.write_text(json.dumps(data, indent=2)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--video", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--turns", action="store_true", help="grade the braking and dark reflection series")
    mode.add_argument("--series", action="store_true", help="compare first and reverse-order trials")
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    trials = []
    for folder in (["first", "repeat"] if args.series or args.turns else ["."]):
        study = args.root/folder
        result = {}
        for theme in ("light", "dark"):
            result[theme], runs = compare(study, theme, args.turns)
            if args.video and folder != "repeat":
                movie(study/theme, runs)
            print(study.name, theme, result[theme]["gpui"]["median_crossing_ms"], "ms median")
        save(study/"results.json", result, args.check_recorded)
        trials.append(result)
    if args.series or args.turns:
        if args.turns:
            summary = turn_summary(trials)
            check_turns(summary)
            print("Reversal target:", "met" if summary["turn_target_met"] else "missed")
        else:
            summary = summarize(trials)
            check_series(trials, summary)
        save(args.root/"summary.json", summary, args.check_recorded)
        print("Verified 48 paired switch crossings and 12 reversals")
