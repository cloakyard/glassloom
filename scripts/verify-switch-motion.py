#!/usr/bin/env python3
"""Measure the switch after a change of direction using actual frame presentation times."""
import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from switch_recording import Recording, rim

PHASES = """off lift out-90 back-90 out-150 back-150 out-230 back-230 cancel
lift-again start-on release-on lift-on start-off release-off""".split()
DELAYS = (90, 150, 230)


def white(frame):
    return np.flatnonzero(frame[52].min(axis=1) > 235)


def center(frame):
    # During the drag the old reduced-motion build still lifts a glass lens.
    core = white(frame)
    return (core[0]+core[-1]+1-160)/4 if len(core) else rim(frame)[0]


def measure(run, reduced, previous):
    count, last = 0, 0
    for name, event in run.events.items():
        count += name in ("release-on", "release-off")
        assert (event["changes"], event["value"]) == (count, count % 2), event
        assert last <= event["ms"] < event["end"]
        last = event["end"]
        frame = run.stop(name, require_update=name.startswith("lift") and not reduced and not previous)
        if name in ("off", "cancel", "release-on", "release-off"):
            assert 62 <= len(white(frame)) <= 66 and abs(center(frame)-(9 if count == 1 else -9)) <= 1
        if name.startswith("back-"):
            assert abs(center(frame)+9) < 1
        if name.startswith("lift") and not previous:
            if reduced:
                assert len(white(frame)) == 64
            else:
                assert not len(white(frame)) and 48 <= rim(frame)[1] <= 53
    widths = (run.frames[:, 52].min(axis=2) > 235).sum(axis=1)/2
    if reduced and not previous:
        assert widths.min() >= 31 and widths.max() <= 33
    metrics = dict(changes=count, phases=len(PHASES), min_white_width_pt=float(widths.min()), turns={})
    metrics["early_release"] = {}
    for side, sign in (("on", 1), ("off", -1)):
        name = "release-"+side
        elapsed = run.events[name]["ms"] - run.events["start-"+side]["ms"]
        assert 90 <= elapsed < 145
        core = white(run.at(name, 0))
        # The thumb is still glass in standard motion and white in reduced motion.
        if not previous:
            assert (len(core) >= 62) == reduced
        remaining = 9 - sign*center(run.at(name, 0))
        if not previous:
            assert remaining > 3, (side, remaining)
        widths = [len(white(run.at(name, t))) for t in range(250, 551, 10)]
        assert min(widths) >= 60
        metrics["early_release"][side] = dict(held_ms=round(elapsed, 1), distance_left_pt=float(remaining))
    traces = {}
    for delay in DELAYS:
        name = f"back-{delay}"
        elapsed = run.events[name]["ms"] - run.events[f"out-{delay}"]["ms"]
        assert abs(elapsed-delay) < 40
        # Keep the instantaneous turn as the origin. No fitted time shift.
        trace = np.array([center(run.at(name, t)) for t in range(0, 401, 10)])
        traces[delay] = trace
        if not previous:
            assert np.ptp(trace) > 4 and len(np.unique(trace)) >= 6, (name, trace)
        metrics["turns"][delay] = dict(outward_ms=round(elapsed, 1), peak_center_pt=float(trace.max()),
                                        peak_after_turn_ms=int(trace.argmax())*10)
    return metrics, traces


def compare(root, theme, reduced):
    records, scores, traces = {}, {}, {}
    for app in ("swiftui", "gpui", "previous"):
        folder = root/theme/app
        if app == "previous" and not folder.exists():
            continue
        run = Recording(folder, theme, PHASES, reduced)
        records[app] = run
        scores[app], traces[app] = measure(run, reduced, app == "previous")
        assert run.os == records["swiftui"].os
        if app == "swiftui":
            continue
        errors = []
        for delay in DELAYS:
            error = float(abs(traces[app][delay]-traces["swiftui"][delay]).mean())
            scores[app]["turns"][delay]["center_mae_pt"] = round(error, 3)
            errors.append(error)
        scores[app]["center_mae_pt"] = round(float(np.mean(errors)), 3)
        if app == "gpui":
            assert max(errors) < 2.5 and np.mean(errors) < 1.5, errors
    return scores, records


def movie(root, theme, rows):
    font = ImageFont.load_default(size=25)
    label = ImageFont.load_default(size=21)
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "664x556",
           "-r", "30", "-i", "-", "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", str(root/f"{theme}.mp4")]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as writer:
        for phase, title, start, stop in [
                ("lift", "Press and hold", -100, 400),
                ("back-90", "Reverse after 90 ms", -150, 550),
                ("back-150", "Reverse after 150 ms", -200, 550),
                ("back-230", "Reverse after 230 ms", -300, 550),
                ("cancel", "Release on the starting side", 0, 380),
                ("lift-again", "Press again", 0, 310),
                ("release-on", "Release during travel", -140, 520)]:
            for t in np.arange(start, stop, 1000/60):
                sheet = Image.new("RGB", (664, 556), "#faf9f6")
                pen = ImageDraw.Draw(sheet)
                pen.text((332, 23), title, font=font, anchor="mm", fill="#202321")
                for row, (mode, heading) in enumerate((("standard", "Standard"), ("reduced", "Reduce Motion"))):
                    y = 44+250*row
                    for i, (app, name) in enumerate((("swiftui", "SwiftUI"), ("gpui", "GPUI"))):
                        x = 8+328*i
                        pen.text((x+160, y+18), f"{name} · {heading}", font=label, anchor="mm", fill="#202321")
                        frame = rows[mode][app].at(phase, t)
                        sheet.paste(Image.fromarray(frame).resize((320, 208), Image.Resampling.LANCZOS), (x, y+38))
                if phase == "back-150" and 40 < t < 55:
                    sheet.save(root/f"{theme}.png")
                writer.stdin.write(sheet.tobytes())
        writer.stdin.close()
        assert writer.wait() == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    flags = parser.add_mutually_exclusive_group()
    flags.add_argument("--system-reduced", action="store_true")
    flags.add_argument("--paired", action="store_true", help="Read standard/ and reduced/ under the same parent")
    parser.add_argument("--video", action="store_true")
    args = parser.parse_args()
    if args.video and not args.paired:
        parser.error("--video requires --paired")
    results = {}
    for theme in ("light", "dark"):
        rows = {}
        results[theme] = {}
        for reduced in ([False, True] if args.paired else [args.system_reduced]):
            mode = "reduced" if reduced else "standard"
            folder = args.root/mode if args.paired else args.root
            results[theme][mode], rows[mode] = compare(folder, theme, reduced)
        if args.video:
            movie(args.root, theme, rows)
    (args.root/"results.json").write_text(json.dumps(results, indent=2)+"\n")
    print("Switch interruption checks passed", args.root)
