#!/usr/bin/env python3
"""Regrade Aperture's native and Web scene turns, including the rendered title handoffs."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "evidence/interaction/aperture/swiftui-27/turns"
timing = runpy.run_path(str(ROOT / "scripts/check-search-drag-clock.py"))
TABS = ["Whitewater", "Blue hour", "Spectrum"]
SAMPLES = [0, 180, 400, 480, 570, 750, 940, 1060, 1400, 1800]


def decode(movie, pad):
    scale = 2 if pad else 3
    x, y, width = (210, 0, 400) if pad else (0, 774, 402)
    # Keep a full clock strip and the scene bar. Average device pixels
    # into one RGB sample per point before counting accent pixels.
    filters = (f"split[a][b];[a]crop={width*scale}:{88*scale}:{x*scale}:{y*scale}[rail];"
               f"[b]crop={width*scale}:{24*scale}:0:{112*scale}[clock];[rail][clock]vstack,"
               f"scale={width}:112:flags=area,format=rgb24,showinfo")
    raw = subprocess.run(["ffmpeg", "-threads", "3", "-hide_banner", "-fflags", "+igndts", "-i", movie,
                          "-filter_threads", "2", "-vf", filters, "-fps_mode", "passthrough",
                          "-f", "rawvideo", "-"], check=True, capture_output=True)
    if b"time_base: 1/600," not in raw.stderr:
        raise ValueError("Expected a 600 Hz simulator media clock")
    pts = np.array([int(t) for t in re.findall(rb"\bn:\s*\d+\s+pts:\s*(\d+)", raw.stderr)])
    frames = np.frombuffer(raw.stdout, np.uint8).reshape(len(pts), 112, width, 3)
    cells = frames[:, 88:, 80:320].reshape(-1, 3, 8, 12, 20, 3)
    bits = cells[:, :, 2:6, :, 5:15, :].mean(axis=(2, 4, 5)).round().astype(np.uint8)
    counts = (bits[:, 2] > 128) @ (2**np.arange(12))
    active = np.all((bits <= 48) | (bits >= 207), axis=(1, 2)) & (counts > 0) & (counts < 128)
    spans = np.flatnonzero(np.diff(np.r_[False, active, False].astype(int))).reshape(-1, 2)
    (start, end), = [span for span in spans if span[1]-span[0] >= 50]
    if not start:
        raise ValueError("Missing idle frame")
    take = slice(start-1, end)
    return frames[take, :88], bits[take], pts[take]


def accent(rails, pad, web):
    # Compare the high-chroma cyan ink in the central part of each
    # destination. Keep the waves and the moving bevel out of the margins.
    r, g, b = rails.astype(np.int16).transpose(3, 0, 1, 2)
    ink = (b-r > 65) & (g-r > 38) & (b > 154)
    centers = [92, 206, 314] if pad else [110, 201, 292]
    y = (46 if web else 32) if pad else 48
    h = 10 if pad else 22
    return np.stack([ink[:, y-h:y+h+1, x-28:x+29].sum((1, 2)) for x in centers], axis=1)


def axes(folder):
    log = (folder / "run.log").read_text()
    if "** TEST EXECUTE SUCCEEDED **" not in log:
        raise ValueError("Missing successful XCTest result")
    tabs = re.findall(r"^(Scene tab|After turn) (.+?) \(([^)]+)\) (true|false)$", log, re.M)
    return [[stage, name, *map(float, rect.split(", ")), state == "true"]
            for stage, name, rect, state in tabs]


def record(folder, pad, web):
    tabs = axes(folder)
    rails, bits, pts = decode(folder / "movie.mov", pad)
    return dict(ax=tabs,
                contact=json.loads((folder / "contact.json").read_text()),
                clock=bits.reshape(len(bits), -1).tolist(), pts600=pts.tolist(),
                accent=accent(rails, pad, web).tolist()), rails


def validate_web(page, axes, pad):
    screen = [820, 1180, 2] if pad else [402, 874, 3]
    if (page["backend"] != "WebGL 2" or page["viewport"] != screen
            or page["selected"] != "scene-2" or page["caption"] != "Blue hour"):
        raise ValueError("Unexpected renderer, viewport or scene")
    events = page["events"]
    if (len(events) < 5 or [e[0] for e in events] != ["pointerdown"] + ["pointermove"]*(len(events)-2) + ["pointerup"]
            or any(e[4:] != ["touch", "scene-1", 3] for e in events)):
        raise ValueError("Expected live glass and no premature commit through pointerup")
    stamp, px, py = np.asarray([e[1:4] for e in events], dtype=float).T
    turn = np.argmax(px)
    if (not np.isfinite(stamp).all() or min(np.diff(stamp)) < 0 or abs(stamp[-1]-stamp[0]-1180) > 50
            or not np.allclose(px[[0, turn, -1]], [302, 524, 416] if pad else [110, 292, 201], atol=.5)
            or not np.all(py == (46 if pad else 822)) or np.any(np.diff(px[:turn+1]) < 0)
            or np.any(np.diff(px[turn:]) > 0)):
        raise ValueError("Page missed the outward leg, reversal or release")
    for i, stage in enumerate(["before", "after"]):
        if [group["id"] for group in page[stage]] != ["film", "finish", "shapes"]:
            raise ValueError("Incomplete scene and picker groups")
        for group in page[stage]:
            x, y, w, h = group["plate"]
            left, top, width, height = group["face"]
            targets = group["targets"]
            selected = targets[i if group["id"] == "film" else 0]
            if (not np.isfinite([group["plate"], group["face"], *targets]).all()
                    or any(t[1] != y+(0 if pad else 4) or t[3] != (44 if pad else 54) for t in targets)
                    or any(abs(a[0]+a[2]-b[0]) > .1 for a, b in zip(targets, targets[1:]))):
                raise ValueError(("Unexpected gap, overlap or target size", group))
            if (len(targets) != 3 or any(min(t[2:]) < 44 for t in targets) or h != (44 if pad else 62)
                    or top-y != 4 or height != h-8 or abs(left-selected[0]) > .1 or abs(width-selected[2]) > .1
                    or abs(targets[0][0]-x-4) > .1 or abs(targets[-1][0]+targets[-1][2]-x-w+4) > .1):
                raise ValueError(("Inconsistent plate, face or target", group))
            if group["id"] == "film":
                for dom, ax in zip(targets, axes[3*i:3*i+3], strict=True):
                    # WebKit rounds outward to integral accessibility pixels.
                    if not np.allclose(dom, ax[2:6], atol=2):
                        raise ValueError(("Accessible frame differs from the visible tab", dom, ax))


def contact_path(trace, pad, web):
    axes = trace["ax"]
    if ([a[0] for a in axes] != ["Scene tab"]*3 + ["After turn"]*3 or [a[1] for a in axes] != TABS*2
            or [a[-1] for a in axes] != [True, False, False, False, True, False]):
        raise ValueError("Expected one selection before and after release")
    bounds = np.array([a[2:6] for a in axes])
    expected_height = (44 if web else 36) if pad else 54
    if (not np.isfinite(bounds).all() or not np.array_equal(bounds[:3], bounds[3:])
            or not np.all(bounds[:, 3] == expected_height)):
        raise ValueError("Accessibility frames moved or changed size")
    raw = np.array(trace["contact"], dtype=float)
    app, x, y, touch, phase = raw.T
    turn = np.argmax(x)
    path = [302, 524, 416] if pad else [110, 292, 201]
    for (left, top, width, height), point in zip(bounds[:3], sorted(path), strict=True):
        if not (left < point < left+width and top < y[0] < top+height):
            raise ValueError("Missed the tab's accessible frame")
    if (not np.isfinite(raw).all() or len(x) < 5 or not np.allclose(x[[0, turn, -1]], path, atol=.5)
            or not np.all(y == (46 if pad else 822)) or np.any(np.diff(x[:turn+1]) < 0)
            or np.any(np.diff(x[turn:]) > 0) or min(np.diff(app)) <= 0 or min(np.diff(touch)) <= 0
            or phase.tolist() != [0] + [1]*(len(x)-2) + [3]):
        raise ValueError("Expected one continuous turn")
    touch = (touch-touch[0])*1000
    if abs(touch[-1]-1180) > 50 or abs(touch[turn+1]-touch[turn]-200) > 50:
        raise ValueError("Wrong dwell or lift time")
    return np.column_stack(((app-app[0])*1000, x, y, touch))


def grade(trace, pad, web):
    received = contact_path(trace, pad, web)
    bits = np.asarray(trace["clock"]).reshape(-1, 3, 12)
    pts = np.asarray(trace["pts600"])
    if min(np.diff(pts)) <= 0 or len(pts) != len(bits) or bits.min() < 0 or bits.max() > 255:
        raise ValueError("Invalid display clock")
    quality = {}
    # The idle cells contain a photograph. Use its actual samples, not
    # a constant from the flat blue Search fixture.
    ms = timing["clock"](bits, received, pts, idle_level=bits[0], quality=quality)
    scores = np.asarray(trace["accent"])
    if (scores.shape != (len(ms), 3) or scores.min() < 0 or scores.max() > 57*(21 if pad else 45)
            or not np.issubdtype(scores.dtype, np.integer) or scores.max(axis=1).min() < 50):
        raise ValueError("Invalid accent observations")
    active = np.argmax(scores, axis=1)
    changes = np.flatnonzero(np.diff(active)) + 1
    order = active[np.r_[0, changes]].tolist()
    if order != [0, 1, 2, 1] or not (300 <= ms[changes[0]] < ms[changes[1]] <= 820 < ms[changes[2]] < received[-1, 0]):
        raise ValueError(("Unexpected scene sequence", order, ms[changes]))
    result = dict(frames=len(ms), clock=quality, contacts=len(received), liftMs=round(float(received[-1, 0]), 1),
                  transitionMs=ms[changes].round(1).tolist(), minimumAccent=int(scores.max(axis=1).min()))
    # Compare each observed handoff to the first delivered contact across
    # that divider. Event coalescing can shift the crossings between runs.
    _, _, left, _, width, *_ = trace["ax"][1]
    slots = np.searchsorted([left, left+width], received[:, 1], side="right")
    crossings = np.flatnonzero(np.diff(slots)) + 1
    windows = np.column_stack((ms[changes-1], ms[changes]))
    # A sparse path can skip a slot. Never pair a later contact with it.
    relative = windows - received[crossings, 0, None] if slots[np.r_[0, crossings]].tolist() == order else None
    return result, ms, windows, relative


def sweep_samples(ms, scores, frames):
    # The outgoing waves cover more pixels than a thin incoming icon.
    # Track the middle tab's own tint separately from the winning accent.
    # Report bracketing frames so a dropped frame can't imply precision.
    middle = np.asarray(scores)[:, 1]
    samples = {}
    for name, start, end in [("out", 300, 620), ("back", 820, 1180)]:
        ids = np.flatnonzero((ms >= start) & (ms < end))
        if not ids.size or ids[0] == 0:
            samples[name] = None
            continue
        peak = middle[ids].max()
        row = {"samples": len(ids)}
        for percent in (10, 50):
            hits = ids[middle[ids]*100 >= peak*percent]
            if peak >= 50 and hits.size:
                i = hits[0]
                if middle[i-1]*100 < peak*percent:
                    row[f"tint{percent}Ms"] = ms[i-1:i+1].round(1).tolist()
        # Ignore compression noise and count visible rail changes, not
        # simulator timestamps or WebGL calls. This is a diagnostic only.
        delta = np.abs(np.diff(frames[ids[0]-1:ids[-1]+1].astype(np.int16), axis=0))
        changed = (delta.max(axis=3) > 18).sum(axis=(1, 2)) >= 100
        row["visibleSteps"] = int(changed.sum())
        samples[name] = row
    return samples


def plate_error(strips, pad):
    """Compare median RGB away from the moving lens on the seven held frames."""
    colors = []
    for web, strip in enumerate(strips):
        frames = strip.reshape(len(SAMPLES), 88, -1, 3)
        y = (46 if web else 32) if pad else 48
        samples = []
        for t, frame in zip(SAMPLES, frames, strict=True):
            if not 180 <= t <= 1060:
                continue
            # Sample the opposite end after the outward crossing. On iPad,
            # use narrow bands above and below the full-width lettering.
            if pad:
                x = slice(292, 335) if t < 570 else slice(58, 103)
                area = np.vstack((frame[y-14:y-10, x], frame[y+10:y+14, x]))
            else:
                x = slice(255, 285) if t < 570 else slice(115, 142)
                area = frame[y-14:y+1, x]
            samples.append(np.median(area, axis=(0, 1)))
        colors.append(np.array(samples))
    return round(float(np.abs(colors[0]-colors[1]).mean()), 2)


def resting_selection_error(strips, index, center):
    """Compare equal bands above and below the resting iPad label."""
    colors = []
    for strip, y in zip(strips, (32, 46), strict=True):
        frame = strip.reshape(len(SAMPLES), 88, -1, 3)[index, :, center-26:center+26]
        area = np.vstack((frame[y-13:y-10], frame[y+10:y+13]))
        colors.append(np.median(area, axis=(0, 1)))
    return round(float(np.abs(colors[0]-colors[1]).mean()), 2)


def check(folder, pad, raw=None):
    name = "ipad" if pad else "iphone"
    path = folder / (name+".json")
    strip = folder / (name+".png")
    data = json.loads(path.read_text()) if raw is None else dict(
        html=(raw / "html.sha256").read_text().strip(), page=json.loads((raw / "Web/scene.web").read_text()))
    if not re.fullmatch("[a-f0-9]{64}", data["html"]):
        raise ValueError("Missing Web build")
    strips = []
    if raw is None:
        pixels = np.asarray(Image.open(strip).convert("RGB"))
        if pixels.shape != (88*len(SAMPLES), 800 if pad else 804, 3):
            raise ValueError("Unexpected frame strip size")
        strips = np.hsplit(pixels, 2)
    for engine in ["Native", "Web"]:
        web = engine == "Web"
        if raw is not None:
            data[engine], frames = record(raw / engine, pad, web)
        trace = data[engine]
        result, ms, windows, relative = grade(trace, pad, web)
        ids = [0] + [int(np.argmin(abs(ms-t))) for t in SAMPLES[1:]]
        result["sampleMs"] = ms[ids].round(1).tolist()
        # First observed is an upper bound. A missing frame can make
        # two changes look ordered even when their intervals overlap.
        print(name, engine, result, "transition windows (ms)", windows.round(1).tolist())
        if relative is not None:
            print(name, engine, "tint windows relative to contact crossing (ms)", relative.round(1).tolist())
        if raw is not None:
            print(name, engine, "sweeps", sweep_samples(ms, trace["accent"], frames))
            strips.append(np.vstack(frames[ids]))
            trace["result"] = result
        else:
            crops = strips[int(web)].reshape(len(ids), 88, -1, 3)
            if trace["result"] != result or not np.array_equal(
                    accent(crops, pad, web), np.asarray(trace["accent"])[ids]):
                raise ValueError("Grade or frame strip differs from sampled accents")
    validate_web(data["page"], data["Web"]["ax"], pad)
    if raw is not None:
        folder.mkdir(parents=True, exist_ok=True)
        Image.fromarray(np.hstack(strips)).save(strip)
        data["stripSha256"] = hashlib.sha256(strip.read_bytes()).hexdigest()
        path.write_text(timing["render"](data))
    if hashlib.sha256(strip.read_bytes()).hexdigest() != data["stripSha256"]:
        raise ValueError("Scene strip changed")
    print(name, "held plate mean absolute RGB difference / 255", plate_error(strips, pad))
    if pad:
        for label, index, center in [("Whitewater", 0, 92), ("Blue hour", -1, 204)]:
            print(name, label, "resting selection mean absolute RGB difference / 255",
                  resting_selection_error(strips, index, center))
    return data["html"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, help="parent directory containing iPad-A16 and iPhone-17 runs")
    parser.add_argument("--output", type=Path, default=DEFAULT)
    args = parser.parse_args()
    versions = {check(args.output, pad, args.capture / model if args.capture else None)
                for model, pad in [("iPad-A16", True), ("iPhone-17", False)]}
    if len(versions) != 1:
        raise ValueError("The two devices used different offline apps")
