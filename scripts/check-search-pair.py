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

taps = runpy.run_path(str(Path(__file__).with_name("check-search-tap-clock.py")))
timing = taps["drag"]
sessions = ("Web", "Native", "NativeDwell", "WebDwell")
tap_sessions = ("WebTaps", "NativeTaps", "NativeRepeat", "WebRepeat")
MATCHED_IDLE = 73  # Luma of the paired flat blue backdrop in the simulator movie.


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


def page_response(ms, marker, lift, page, *, submission=False):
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
    submission = submission or any("submission" in edge for edge in page["edges"])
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
        if submission:
            # A booked render can run before the contact's own rAF callback.
            # Compare animation timestamps to spot an extra frame. Neither
            # a JS draw nor a queue submission measures GPU completion.
            cycle = edge.get("submission")
            if not isinstance(cycle, dict) or cycle.get("backend") != page["backend"]:
                raise ValueError("Missing or mismatched overlay submission")
            first, last, tick = (cycle.get(k) for k in ("first", "last", "frame"))
            calls, blits, contacts = (cycle.get(k) for k in ("calls", "blits", "contacts"))
            leading = cycle.get("leadingBlits", 0)
            if (not all(type(t) in (float, int) and np.isfinite(t) for t in (first, last, tick))
                    or not all(type(n) is int for n in (calls, blits, contacts, leading))
                    or first < received or last < first or tick > first+1
                    or calls < 1 or not 0 <= leading <= blits or contacts not in (1, 2)
                    or (page["backend"] == "WebGPU" and blits)):
                raise ValueError("Invalid overlay submission")
            result[name].update(eventToFirstMs=round(first-stamp, 1), eventToLastMs=round(last-stamp, 1),
                                issueFrameDeltaMs=round(tick-frame, 1))
    if submission:
        down, up = (edge["submission"] for edge in page["edges"])
        if down["contacts"] == 2 or up["contacts"] == 2:
            if down != up:
                raise ValueError("Mismatched shared overlay submission")
        elif down["last"] > up["first"]:
            raise ValueError("Reordered overlay submissions")
    return result


def bridge_response(page, native, *, completion=False):
    """Map page events to the UIKit receipt clock using two independent batches."""
    # Each native timestamp was sampled between sending a WebKit message
    # and its return. Allow a millisecond on either side for quantized
    # page times. Do not presume equal transport time in both directions.
    clock = np.asarray(page.get("bridge"))
    edges = page["edges"]
    if (clock.shape != (2, 12, 3) or clock.dtype.kind not in "iuf"
            or not np.isfinite(clock).all() or np.any(clock < 0)
            or np.any(np.diff(clock[:, :, [0, 2]].reshape(-1)) < 0)
            or np.any(np.diff(clock[:, :, 1].reshape(-1)) <= 0)
            or clock[0, -1, 2] >= edges[0]["event"]
            or clock[1, 0, 0] < edges[-1]["received"] + 550):
        raise ValueError("Invalid or mistimed WebKit clock exchange")
    sent, sample, returned = clock.transpose(2, 0, 1)
    low = (sample-returned).max(axis=1) - 1
    high = (sample-sent).min(axis=1) + 1
    if max(low) > min(high) or max(high-low) > 3:
        raise ValueError("Unstable or imprecise WebKit clock offset")
    # Use the union for uncertainty, even though the two batches agree.
    lower, upper = float(min(low)), float(max(high))
    origin = (lower+upper)/2
    report = dict(uncertaintyMs=round((upper-lower)/2+1, 3))
    native = np.asarray(native)
    if (native.shape != (2, 2) or native.dtype.kind not in "iuf" or not np.isfinite(native).all()
            or not np.all(np.diff(native, axis=0) > 0)):
        raise ValueError("Expected down and up UIKit receipt and touch times")
    for key, edge, (receipt, touch) in zip(("down", "up"), edges, native, strict=True):
        # Check the independently stamped UITouch event against the
        # original pointer timestamp to reject a different app launch.
        if not lower-1 <= touch-edge["event"] <= upper+1:
            raise ValueError("Page event and UIKit touch clocks disagree")
        if receipt < touch or receipt > edge["received"] + upper + 1:
            raise ValueError("UIKit receipt falls outside the touch and page dispatch interval")

        def elapsed(value):
            return round(float(value+origin-receipt), 3)
        cycle = edge["submission"]
        row = dict(receivedMs=elapsed(edge["received"]), firstDrawMs=elapsed(cycle["first"]),
                   issuedMs=elapsed(cycle["last"]))
        if completion or "observed" in cycle or "fault" in cycle:
            observed = cycle.get("observed")
            if (type(observed) not in (int, float) or not np.isfinite(observed)
                    or not cycle["last"] <= observed <= clock[1, 0, 0] or "fault" in cycle
                    or (page["backend"] == "WebGL 2" and
                        (type(cycle.get("polls")) is not int or cycle["polls"] < 1))):
                raise ValueError("Missing or invalid queue completion observation")
            row["observedMs"] = elapsed(observed)
        report[key] = row
    return report


def check_page(page, contacts, *, stationary=False):
    events = page["events"]
    target = "guide" if stationary else "route"
    if (page["viewport"] != [820, 1180, 2] or page["stage"] != "tabs" or page["selected"] != target
            or not page["live"] or page["backend"] not in ("WebGL 2", "WebGPU")):
        raise ValueError("Missing live glass or incorrect final tab")
    if ([e[0] for e in events] != ["pointerdown"] + ["pointermove"]*(len(events)-2) + ["pointerup"]
            or any(e[4:] != ["touch", "guide", "selected", page["backend"]] for e in events)):
        raise ValueError("Premature page change, cancellation or lost glass")
    if stationary:
        if (len(events) != 2 or any(e[2:4] != [304, 54] for e in events)
                or not np.isclose(events[-1][1]-events[0][1], contacts[-1][3], atol=3)):
            raise ValueError("Page tap differs from the stationary touch")
        return
    # The page can coalesce packets. Match the actual path, endpoint and
    # delivered time span without requiring every UIKit move to reach JS.
    xs = np.array([e[2] for e in events])
    turn = np.argmax(xs)
    if (not 0 < turn < len(xs)-1 or not np.allclose(xs[[0, turn, -1]], [304, 465.5, 383.5], atol=.5)
            or min(np.diff(xs[:turn+1])) < 0 or max(np.diff(xs[turn:])) > 0
            or any(e[3] != 54 for e in events) or min(np.diff([e[1] for e in events])) < 0
            or abs(events[-1][1]-events[0][1]-contacts[-1][3]) > 3):
        raise ValueError("Page touch path differs from the scheduled turn")


def cap_visible(ms, lift, pixels, matched):
    if matched is None:
        cap = pixels.mean(axis=(1, 2))
        if cap[0]-cap[-1] < 45 or np.any(cap[ms < lift-40] < cap[-1]+40):
            raise ValueError("Missing initial cap or early dismissal")
        return cap > cap[-1]+30
    # Only the matched capture has the same flat background on both
    # platforms. A dark cap and the empty background have nearly equal
    # means. Require the Search glyph with the correct contrast polarity
    # and a surrounding surface, then require the whole patch to clear.
    if matched == "dark":
        glyph, surround = pixels > 180, pixels < 140
    elif matched == "light":
        glyph, surround = pixels < 40, pixels > 110
    else:
        raise ValueError("Unknown matched appearance")
    present = (glyph.mean(axis=(1, 2)) >= .05) & (surround.mean(axis=(1, 2)) >= .5)
    visible = (abs(pixels.astype(np.int16)-MATCHED_IDLE) > 15).mean(axis=(1, 2)) >= .05
    visible |= abs(pixels.mean(axis=(1, 2))-MATCHED_IDLE) > 3
    if not present[0] or not present[ms < lift-40].all() or visible[-1]:
        raise ValueError("Missing matched cap, early dismissal or uncleared background")
    return visible


def score(ms, frames, lift, *, record_late=False, matched=None):
    # Difference against this recording's own idle reference. Ignore small
    # codec changes. Report both localized feedback and a broad rail change.
    rail = frames[:, :, :350].astype(np.int16)
    area = lambda at: (abs(rail-rail[at]) > 15).mean(axis=(1, 2))
    initial, final = area(0), area(-1)
    cap = cap_visible(ms, lift, frames[:, 15:45, 543:573], matched)
    misses = np.flatnonzero((ms > lift+550) & (final > .005))
    late = len(misses)
    if matched == "dark" and initial[-1] < .05:
        # A low-opacity selection moves by less than 15 levels. On the
        # uniform fixture require the selection itself to move from the
        # magnifier to Saved. Sample clear patches above the glyphs.
        delta = rail[-1]-rail[0]
        saved = np.median(delta[16:21, 132:177])
        search = np.median(delta[16:21, 284:313])
        if (saved < 10 or search > -10 or (delta > 9).mean() < .05
                or np.median(abs(delta[16:21, 47:95])) > 3):
            raise ValueError("Missing selection change from Search to Saved")
    elif initial[-1] < .05:
        raise ValueError("Unchanged rail")
    if late and not record_late:
        raise ValueError("Unsettled rail")
    if late and (ms[-1] < lift+1000 or max(final[ms > lift+900]) > .005):
        raise ValueError("Cannot measure late settling without a stable tail")
    # The gap between the rail and cap should stay empty throughout.
    # Ignore shadows immediately next to either control.
    gap = frames[:, :, 350:512]
    changed = (abs(gap.astype(np.int16)-gap[0]) > 20).sum(axis=(1, 2))
    last = lambda mask: float(ms[np.flatnonzero(mask)[-1]+1]-lift)
    first = lambda fraction: float(ms[np.flatnonzero(initial > fraction)[0]])
    result = dict(firstMs=round(first(.005), 1), broadMs=round(first(.08), 1),
                  capGoneMs=round(last(cap), 1),
                  settledMs=round(last(final > .005), 1),
                  crossingFrames=int((changed >= 100).sum()), peakGapPixels=int(max(changed)))
    if record_late:
        result["lateFrames"] = late
        # Distinguish an on-time handoff from a gap in presentation.
        # Retain the actual observations either side of the deadline,
        # including samples below the failure threshold.
        result["settling"] = []
        for i in np.flatnonzero((ms >= lift+450) & (ms <= lift+700)):
            changed = abs(rail[i]-rail[-1]) > 15
            result["settling"].append(dict(
                afterLiftMs=round(float(ms[i]-lift), 3), pixels=int(changed.sum()),
                outsideGuide=int(changed[:, 124:].sum())))
        # A single missed frame can fall between the 450 and 580 ms
        # previews. Localize the real sample against its own settled rail.
        result["lateChanges"] = []
        for i in misses:
            y, x = np.nonzero(abs(rail[i]-rail[-1]) > 15)
            result["lateChanges"].append(dict(
                frame=int(i), afterLiftMs=round(float(ms[i]-lift), 3), pixels=len(x),
                outsideGuide=int(np.count_nonzero(x >= 124)),
                bounds=[230+int(x.min()), 24+int(y.min()), 1+int(np.ptp(x)), 1+int(np.ptp(y))]))
    return result


def tap_contacts(events, gesture):
    elapsed, duration = taps["contacts"](events)
    if (gesture == "tap" and 0 < duration < 150 and elapsed < 150
            or gesture == "hold" and abs(duration-300) < 20 and abs(elapsed-300) < 50):
        return [[0, *events[0][1:3], 0], [elapsed, *events[1][1:3], duration]]
    raise ValueError("Expected one tap and one 300 ms hold")


def grade(folder, name, baseline, press=False, *, record_late=False, late_strips=None):
    web = name.startswith("Web")
    schedules = timing["DWELL"] if name.endswith("Dwell") else timing["drag"]["TIMES"]
    stationary = name in tap_sessions
    if stationary:
        schedules = ["tap", "hold"]
    log = (folder / "run.log").read_text()
    if "** TEST EXECUTE SUCCEEDED **" not in log:
        raise ValueError("Failed XCTest")
    events = sorted(json.loads(p.read_text()) for p in (folder / "receipts").glob("*.json"))
    pages = [json.loads(p.read_text()) for p in (folder / "receipts").glob("*.web")]
    if stationary:
        prefix = "Web" if web else "Native"
        if (re.findall(rf"^{prefix} tap (\d)", log, re.M) != ["1", "2"]
                or len(pages) != (2 if web else 0)):
            raise ValueError("Expected a completed tap and hold")
        pages.sort(key=lambda p: p["events"][-1][1]-p["events"][0][1])
    elif web:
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
    matched = (folder.parent / "matched").is_dir()
    if matched:
        report["appearance"] = "dark" if name.endswith("Dwell") else "light"
    previews = []
    for i, (schedule, received, data) in enumerate(zip(schedules, events, decode(movie), strict=True)):
        pts, bits, frames, marker = data
        contacts = (tap_contacts(received, schedule) if stationary else
                    timing["contacts_for"](received, {"ms": schedule}))
        if web:
            check_page(pages[i], contacts, stationary=stationary)
        if min(np.diff(pts)) <= 0:
            raise ValueError("Unordered presentation timestamps")
        quality = {} if (folder.parent / "page-clock").exists() else None
        ms = timing["clock"](bits, contacts, pts, idle_level=MATCHED_IDLE if matched else (63 if web else 74),
                             quality=quality)
        lift = contacts[-1][0]
        if ms[0] >= 0 or ms[-1] < lift+600:
            raise ValueError("Incomplete recording")
        result = score(ms, frames, lift, record_late=record_late and stationary, matched=report.get("appearance"))
        if quality is not None:
            result["movieClock"] = quality
        if result.get("lateFrames"):
            print(f"FAIL {name} {i+1}: {result['lateFrames']} frames over the 550 ms limit")
            if late_strips is not None:
                final = frames[-1, :, :350]
                for sample in result["lateChanges"]:
                    source = frames[sample["frame"], :, :350]
                    mask = abs(source.astype(np.int16)-final) > 15
                    sample["strip"] = len(late_strips)
                    late_strips.append(np.hstack([source, final, mask.astype(np.uint8)*255]))
        if web and ("edges" in pages[i] or (folder.parent / "page-marker").exists()):
            if "edges" not in pages[i]:
                raise ValueError("Missing page contact receipts")
            result["response"] = page_response(ms, marker, lift, pages[i],
                                               submission=(folder.parent / "page-submission").exists())
            completion = (folder.parent / "page-completion").exists()
            if completion or (folder.parent / "page-clock").exists() or "bridge" in pages[i]:
                native = [[contact[0]*1000, contact[3]*1000] for contact in (received[0], received[-1])]
                result["nativeEdges"] = native
                result["aligned"] = bridge_response(pages[i], native, completion=completion)
        if result["crossingFrames"] and not (baseline and web):
            raise ValueError(f"Detached Search crossed the gap in {name} take {i+1}: {result}")
        print(name, i+1, result, flush=True)
        # The simulator can omit unchanged frames for the entire idle
        # pause. Always retain the last actual frame before the press.
        times = ([ms[0], 15, 30, 45, 60, 75, 90, 120, 170, 235] if press else
                 [-50, 0, 50, 80, 110, 140, 180, 240, 350, 500])
        relative = ms if press else ms-lift
        if stationary:
            # Press and lift each use their own UIKit receipt as the origin.
            # The preview records the true time of every nearest frame.
            relative = ms
            times = [ms[0], 15, 30, 45, 60, lift, lift+30, lift+60, lift+150, lift+450,
                     lift+580, lift+700]
        indices = [int(np.argmin(abs(relative-t))) for t in times]
        previews.append(np.vstack(frames[indices]))
        if stationary:
            result.setdefault("lateFrames", 0)
            result["touchMs"] = contacts[-1][3]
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
    parser.add_argument("--taps", action="store_true", help="compare both orders of a tap and a stationary hold")
    parser.add_argument("--record-late", action="store_true",
                        help="keep tap misses after 550 ms in the report, requiring a stable tail")
    args = parser.parse_args()
    if args.record_late and not args.taps:
        parser.error("--record-late is only supported with --taps")
    if args.taps and (args.press or args.baseline):
        parser.error("--taps requires a paired tap capture and checks both edges")
    module, = set(re.findall("glassloom-[a-f0-9]{16}", (args.capture / "SHA256SUMS").read_text()))
    data, sheets = {"module": module}, {}
    if (args.capture / "matched").is_dir():
        if args.taps:
            parser.error("Matched captures use the turn schedules")
        data["matched"] = True
    if args.press or args.taps:
        data["origin"] = "press"
    late_strips = []
    for name in tap_sessions if args.taps else sessions:
        data[name], sheets[name] = grade(args.capture / name, name, args.baseline, args.press,
                                         record_late=args.record_late, late_strips=late_strips)
    args.output.mkdir(parents=True, exist_ok=False)
    if late_strips:
        Image.fromarray(np.vstack(late_strips)).save(args.output / "late.png")
    (args.output / "results.json").write_text(json.dumps(data, separators=(",", ":"))+"\n")
    for suffix in ("Taps", "Repeat") if args.taps else ("", "Dwell"):
        combined = np.vstack([np.hstack(columns) for columns in zip(sheets["Native"+suffix], sheets["Web"+suffix])])
        stem = suffix.lower() if args.taps else "turns"+suffix
        Image.fromarray(combined).save(args.output / (stem+".png"))
