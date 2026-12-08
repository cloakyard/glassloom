#!/usr/bin/env python3
"""Compare paired switch drags with no state query between pointer posts."""
import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image

from switch_recording import Recording, rim

DELAYS = [90, 150, 230, 230, 150, 90]
TURNS = {f"{side}-{i}": delay for side in ("left", "right") for i, delay in enumerate(DELAYS)}
PHASES = ["off", "lift", *[f"left-{i}" for i in range(len(DELAYS))], "across",
          *[f"right-{i}" for i in range(len(DELAYS))], "commit"]


def inspect(run):
    traces, elapsed = {}, {}
    last = 0
    for name, event in run.events.items():
        assert last <= event["ms"] < event["end"]
        last = event["end"]
        expected = int(name == "commit")
        assert (event["value"], event["changes"]) == (expected, expected)
        if name in ("off", "commit"):
            core = np.flatnonzero(run.at(name, last-event["ms"])[52].min(axis=1) > 235)
            assert 62 <= len(core) <= 66 and np.all(np.diff(core) == 1)
            assert abs((core[0]+core[-1]+1-160)/4 - (9 if expected else -9)) < 1
        if name not in TURNS:
            continue
        delay = event["turn"]-event["ms"]
        assert abs(delay-TURNS[name]) < 10 and last-event["turn"] >= 700, (name, delay)
        sign = 1 if name.startswith("left") else -1
        for t in (0, delay+700):
            center, span = rim(run.at(name, t))
            assert abs(center*sign+9) <= .75 and 48 <= span <= 53, (name, t, center, span)
        # Keep the actual post time, including any scheduling error. Measure
        # the latest available frame, without interpolating or time shifting.
        trace = np.array([rim(run.at(name, delay+t)) for t in range(0, 401, 10)])
        trace[:, 0] *= sign
        assert np.ptp(trace[:, 0]) > 4 and len(np.unique(trace[:, 0])) >= 6, name
        traces[name] = trace
        elapsed[name] = round(delay, 3)
    return traces, elapsed


def mean(values):
    return round(float(np.mean(values)), 3)


def summarize(rows):
    def score(items):
        return dict(count=len(items), center_mae_pt=mean([row["center_mae_pt"] for row in items]),
                    span_mae_pt=mean([row["span_mae_pt"] for row in items]),
                    worst_center_mae_pt=max(row["center_mae_pt"] for row in items),
                    max_post_difference_ms=max(row["post_difference_ms"] for row in items))
    return {"all": score(rows),
            "delays": {str(d): score([r for r in rows if r["delay_ms"] == d]) for d in sorted(set(DELAYS))},
            "starting_side": {side: score([r for r in rows if r["name"].startswith(side)])
                              for side in ("left", "right")}}


def movie(path, runs):
    # Replay both starting sides in input order, without shifting a single frame.
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", "480x104", "-r", "30", "-i", "-", "-c:v", "libx264", "-crf", "14",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path.with_suffix(".mp4"))]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as writer:
        for name in ("left-0", "left-1", "left-2", "across", "right-0", "right-1", "right-2"):
            for i in range(84):
                frame = np.concatenate([run.at(name, i*1000/120) for run in runs], axis=1)
                if name == "left-0" and i == 17:
                    Image.fromarray(frame).save(path.with_suffix(".png"))
                writer.stdin.write(frame.tobytes())
        writer.stdin.close()
        assert writer.wait() == 0


def compare(root, video=False):
    results = {"runs": {}, "summary": {}}
    apps = ["gpui"]
    if (root/"light"/"previous").is_dir():
        apps.insert(0, "previous")
    if (root/"light"/"strong").is_dir():
        apps.insert(0, "strong")
    for theme in ("light", "dark"):
        native = Recording(root/theme/"swiftui", theme, PHASES)
        reference, posts = inspect(native)
        scores = {"native_outward_ms": posts, "os": native.os}
        panels = [native]
        for app in apps:
            run = Recording(root/theme/app, theme, PHASES)
            assert run.os == native.os
            if app != "strong":
                panels.append(run)
            traces, elapsed = inspect(run)
            rows = []
            for name, delay in TURNS.items():
                diff = abs(reference[name]-traces[name])
                rows.append(dict(name=name, delay_ms=delay, outward_ms=elapsed[name],
                                 post_difference_ms=round(abs(elapsed[name]-posts[name]), 3),
                                 center_mae_pt=mean(diff[:, 0]), span_mae_pt=mean(diff[:, 1])))
            scores[app] = rows
        if video:
            assert len(panels) == 3, "video needs --previous captures"
            movie(root/theme, panels)
        results["runs"][theme] = scores
    for app in apps:
        results["summary"][app] = summarize([r for theme in results["runs"].values() for r in theme[app]])
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--video", action="store_true")
    args = parser.parse_args()
    report = compare(args.root, args.video)
    path = args.root/"results.json"
    if args.check_recorded:
        before, after = [report["summary"][app] for app in ("previous", "gpui")]
        assert before["all"]["count"] == after["all"]["count"] == 24
        assert max(row["all"]["max_post_difference_ms"] for row in (before, after)) < 3
        for key in ("center_mae_pt", "worst_center_mae_pt"):
            assert after["all"][key] < before["all"][key]
        assert after["delays"]["90"]["center_mae_pt"] < before["delays"]["90"]["center_mae_pt"]
        for side in ("left", "right"):
            assert after["starting_side"][side]["center_mae_pt"] < before["starting_side"][side]["center_mae_pt"]
        assert report == json.loads(path.read_text()), path
    else:
        path.write_text(json.dumps(report, indent=2)+"\n")
    print("Verified 24 switch reversals in both directions", report["summary"]["gpui"]["all"])
