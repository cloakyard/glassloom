#!/usr/bin/env python3
"""Grade visible Search rail changes against the in-frame iPad touch clock."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess

import numpy as np
from PIL import Image

timing = runpy.run_path(str(Path(__file__).with_name("check-search-drag-clock.py")))
sessions = ("Web", "Native", "NativeDwell", "WebDwell")


def decode(movie):
    # Same 820 × 1180 pt display, 2×. Keep x 230–820, y 24–84 and
    # the display clock below it. One 600 Hz media timebase for both.
    raw = subprocess.run(["ffmpeg", "-hide_banner", "-fflags", "+igndts", "-i", movie,
                          "-vf", "crop=1180:224:460:48,format=gray,showinfo",
                          "-fps_mode", "passthrough", "-f", "rawvideo", "-"],
                         check=True, capture_output=True)
    if b"time_base: 1/600," not in raw.stderr:
        raise ValueError("Unexpected movie timebase")
    pts = np.array([int(t) for t in re.findall(rb"\bn:\s*\d+\s+pts:\s*(\d+)", raw.stderr)])
    frames = np.frombuffer(raw.stdout, np.uint8).reshape(len(pts), 224, 1180)
    cells = frames[:, 176:, 120:600].reshape(-1, 3, 16, 12, 40)
    bits = cells[:, :, 4:12, :, 10:30].mean(axis=(2, 4)).round().astype(np.uint8)
    counts = (bits[:, 2] > 128) @ (2**np.arange(12))
    active = np.all((bits <= 48) | (bits >= 207), axis=(1, 2)) & (counts > 0) & (counts < 128)
    spans = np.flatnonzero(np.diff(np.r_[False, active, False].astype(int))).reshape(-1, 2)
    for start, end in spans:
        if start and end-start >= 50:
            take = slice(start-1, end)
            image = Image.fromarray(np.vstack(frames[take, :120])).reduce(2)
            # Center of the page's 80 × 16 pt contact marker, avoiding
            # compression along its edges. No marker in the SwiftUI app.
            marker = frames[take, 140:156, 160:280].mean(axis=(1, 2))
            yield pts[take], bits[take], np.array(image).reshape(-1, 60, 590), marker


def page_response(ms, marker, lift, page):
    # Both intervals use one clock each. Never subtract a JavaScript
    # timestamp from a movie PTS or a UIKit receipt.
    changes = np.flatnonzero(np.diff(np.r_[False, marker > 128, False].astype(int)))
    if len(changes) != 2 or len(marker) != len(ms) or not np.isfinite(marker).all():
        raise ValueError("Missing or interrupted page contact marker")
    on, off = changes
    if (on == 0 or off == len(ms) or ms[on] < 0 or ms[on] >= lift or ms[off] < lift
            or np.any((marker > 48) & (marker < 207))):
        raise ValueError("Invalid page contact marker")
    result = {}
    for name, edge, event, visible in zip(("down", "up"), page["edges"],
                                          (page["events"][0], page["events"][-1]),
                                          (ms[on], ms[off]-lift), strict=True):
        times = [edge.get(k, float("nan")) for k in ("event", "received", "frame", "callback")]
        stamp, received, frame, callback = times
        if (not np.isfinite(times).all() or stamp != event[1] or received < stamp-1
                or callback < received or frame > callback+1):
            raise ValueError("Invalid page dispatch timing")
        result[name] = dict(dispatchMs=round(received-stamp, 1),
                            callbackMs=round(callback-received, 1),
                            markerMs=round(float(visible), 1))
    return result


def check_page(page, contacts):
    events = page["events"]
    if (page["viewport"] != [820, 1180, 2] or page["stage"] != "tabs" or page["selected"] != "route"
            or not page["live"] or page["backend"] not in ("WebGL 2", "WebGPU")):
        raise ValueError("Missing live glass or final middle tab")
    if ([e[0] for e in events] != ["pointerdown"] + ["pointermove"]*(len(events)-2) + ["pointerup"]
            or any(e[4:] != ["touch", "guide", "selected", page["backend"]] for e in events)):
        raise ValueError("Premature page change, cancellation or lost glass")
    # The page can coalesce packets. Match the actual path, endpoint and
    # delivered time span without requiring every UIKit move to reach JS.
    xs = np.array([e[2] for e in events])
    turn = np.argmax(xs)
    if (not 0 < turn < len(xs)-1 or not np.allclose(xs[[0, turn, -1]], [304, 465.5, 383.5], atol=.5)
            or min(np.diff(xs[:turn+1])) < 0 or max(np.diff(xs[turn:])) > 0
            or any(e[3] != 54 for e in events) or min(np.diff([e[1] for e in events])) < 0
            or abs(events[-1][1]-events[0][1]-contacts[-1][3]) > 3):
        raise ValueError("Page touch path differs from the scheduled turn")


def score(ms, frames, lift):
    # Difference against this recording's own idle reference. Ignore small
    # codec changes. Report both localized feedback and a broad rail change.
    rail = frames[:, :, :350].astype(np.int16)
    area = lambda at: (abs(rail-rail[at]) > 15).mean(axis=(1, 2))
    initial, final = area(0), area(-1)
    cap = frames[:, 15:45, 543:573].mean(axis=(1, 2))
    if (cap[0]-cap[-1] < 45 or np.any(cap[ms < lift-40] < cap[-1]+40)
            or max(final[ms > lift+550]) > .005 or initial[-1] < .05):
        raise ValueError("Missing initial cap, early dismissal, unchanged or unsettled rail")
    # The gap between the rail and cap should stay empty throughout.
    # Ignore shadows immediately next to either control.
    gap = frames[:, :, 350:512]
    changed = (abs(gap.astype(np.int16)-gap[0]) > 20).sum(axis=(1, 2))
    last = lambda mask: float(ms[np.flatnonzero(mask)[-1]+1]-lift)
    first = lambda fraction: float(ms[np.flatnonzero(initial > fraction)[0]])
    return dict(firstMs=round(first(.005), 1), broadMs=round(first(.08), 1),
                capGoneMs=round(last(cap > cap[-1]+30), 1),
                settledMs=round(last(final > .005), 1),
                crossingFrames=int((changed >= 100).sum()), peakGapPixels=int(max(changed)))


def grade(folder, name, baseline, press=False):
    web = name.startswith("Web")
    schedules = timing["DWELL"] if name.endswith("Dwell") else timing["drag"]["TIMES"]
    log = (folder / "run.log").read_text()
    if "** TEST EXECUTE SUCCEEDED **" not in log:
        raise ValueError("Failed XCTest")
    events = sorted(json.loads(p.read_text()) for p in (folder / "receipts").glob("*.json"))
    pages = [json.loads(p.read_text()) for p in (folder / "receipts").glob("*.web")]
    if web:
        pages.sort(key=lambda p: p["events"][0][1]-p["events"][-1][1])
        if len(pages) != 2 or re.findall(r"^Web turn (\d)", log, re.M) != ["1","2"]:
            raise ValueError("Missing page events")
    else:
        runs = [json.loads(s) for s in re.findall(r"^Search turn (.*)$", log, re.M)]
        if ([r["ms"] for r in runs] != schedules or any(r["field"] or r["keyboard"]
                or r["selected"] != ["Saved"] for r in runs)):
            raise ValueError("SwiftUI selection or schedule changed")
    movie = folder / "movie.mov"
    report = dict(sha256=hashlib.sha256(movie.read_bytes()).hexdigest(), takes=[])
    previews = []
    for i, (schedule, received, data) in enumerate(zip(schedules, events, decode(movie), strict=True)):
        pts, bits, frames, marker = data
        contacts = timing["contacts_for"](received, {"ms": schedule})
        if web:
            check_page(pages[i], contacts)
        if min(np.diff(pts)) <= 0:
            raise ValueError("Unordered presentation timestamps")
        ms = timing["clock"](bits, contacts, pts, idle_level=63 if web else 74)
        lift = contacts[-1][0]
        if ms[0] >= 0 or ms[-1] < lift+600:
            raise ValueError("Incomplete recording")
        result = score(ms, frames, lift)
        if web and ("edges" in pages[i] or (folder.parent / "page-marker").exists()):
            if "edges" not in pages[i]:
                raise ValueError("Missing page contact receipts")
            result["response"] = page_response(ms, marker, lift, pages[i])
        if result["crossingFrames"] and not (baseline and web):
            raise ValueError(f"Detached Search crossed the gap in {name} take {i+1}: {result}")
        print(name, i+1, result, flush=True)
        # The simulator can omit unchanged frames for the entire idle
        # pause. Always retain the last actual frame before the press.
        times = ([ms[0], 15, 30, 45, 60, 75, 90, 120, 170, 235] if press else
                 [-50, 0, 50, 80, 110, 140, 180, 240, 350, 500])
        relative = ms if press else ms-lift
        indices = [int(np.argmin(abs(relative-t))) for t in times]
        previews.append(np.vstack(frames[indices]))
        report["takes"].append(dict(schedule=schedule, frames=len(pts), touchCount=len(contacts),
                                    liftMs=lift, page=pages[i] if web else None,
                                    previewMs=relative[indices].round(1).tolist(), **result))
    return report, previews


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--baseline", action="store_true", help="record Web crossings in the previous build")
    parser.add_argument("--press", action="store_true", help="sample the first 235 ms after contact instead of lift")
    args = parser.parse_args()
    module, = set(re.findall("glassloom-[a-f0-9]{16}", (args.capture / "SHA256SUMS").read_text()))
    data, sheets = {"module": module}, {}
    if args.press:
        data["origin"] = "press"
    for name in sessions:
        data[name], sheets[name] = grade(args.capture / name, name, args.baseline, args.press)
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "results.json").write_text(json.dumps(data, separators=(",", ":"))+"\n")
    for suffix in ("", "Dwell"):
        combined = np.vstack([np.hstack(columns) for columns in zip(sheets["Native"+suffix], sheets["Web"+suffix])])
        Image.fromarray(combined).save(args.output / ("turns"+suffix+".png"))
