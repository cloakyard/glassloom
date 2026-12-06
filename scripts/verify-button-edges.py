#!/usr/bin/env python3
"""Compare pointer admission, armed tracking and the visible rim of five desktop buttons."""
import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from toolbar_metrics import recorded_frames

SIZES = ("Mini", "Small", "Regular", "Large", "Extra Large")
WIDTH = (62.5, 75.5, 88, 92, 100)
HEIGHT = (13, 20, 24, 28, 36)
PHASES = """rest held side corner out back release second opposite corner-up third
outside cancel miss enter unarmed""".split()
PRESSED = {"held", "side", "corner", "back", "second", "opposite", "third"}
CLICKS = """top-left top-right bottom-left bottom-right inset-2 inset-3 inset-4 inset-5 inset-6
side top beyond-side above""".split()
RELEASES = ("release", "corner-up", "cancel", "unarmed")


def read(path):
    return json.loads((path/"edges.json").read_text())


def inputs(data):
    count = 0
    checks, points = {}, []
    for kind, names in (("events", PHASES), ("clicks", CLICKS)):
        assert [(e["row"], e["name"]) for e in data[kind]] == [(i, n) for i in range(5) for n in names]
        for e in data[kind]:
            row, name = e["row"], e["name"]
            points.append((row, name, e["x"], e["y"]))
            change = e["actions"] - count
            count = e["actions"]
            if kind == "events" and name not in RELEASES:
                assert not change, e
                continue
            # Each label has a different power-of-two callback weight.
            assert change in (0, 1 << (2*row+1)), e
            checks[row, kind, name] = bool(change)
    return points, checks


def spans(frames, row):
    # Strongest RGB transition within 3 pt of each expected side. Average
    # four center scanlines horizontally and twelve points vertically.
    result = []
    for strip, center, radius in ((frames[:, 48:52].mean(1), 120, round(WIDTH[row])),
                                  (frames[:, :, 108:132].mean(2), 50, HEIGHT[row])):
        gradient = np.linalg.norm(np.diff(strip, axis=1), axis=-1)
        edges = []
        for j in (center-radius, center+radius):
            band = gradient[:, j-6:j+6]
            assert np.all(band.max(1) > 5), (row, center, "missing rim")
            edges.append(band.argmax(1)+j-5)
        result.append((edges[1]-edges[0])/2)
    return np.stack(result, axis=1)


class Run:
    def __init__(self, folder, theme):
        self.data = data = read(folder)
        assert data["dark"] == (theme == "dark") and data["scale"] == 2
        assert not any(data[k] for k in ("reduceMotion", "increaseContrast", "reduceTransparency"))
        self.times = np.array(data["frames_ms"])
        assert len(self.times) > 1 and np.all(np.diff(self.times) > 0)
        self.points, self.checks = inputs(data)
        self.frames = recorded_frames(folder, len(self.times), compact=True, dimensions=(240, 600))
        self.events = {(e["row"], e["name"]): e for e in data["events"]}
        last = 0
        for e in data["events"]:
            assert last <= e["ms"] < e["end"]
            last = e["end"]
        assert self.times[0] < self.events[0, "held"]["ms"]
        self.rows = {}
        for i, size in enumerate(SIZES):
            start = self.events[i, "rest"]["ms"]
            end = self.events[i, "unarmed"]["end"]
            first = max(0, np.searchsorted(self.times, start, side="right")-1)
            stop = np.searchsorted(self.times, end, side="right")
            frames = self.frames[first:stop, 2+i*124:102+i*124]
            dims = spans(frames, i)
            assert np.all(np.abs(dims[0]-[WIDTH[i], HEIGHT[i]]) <= 1), (folder, size, dims[0])
            movement = np.abs(dims-dims[0]).max(0)
            assert max(movement) <= 1, (folder, size, movement)
            # On a dark capsule the strongest gradient can switch between
            # the inner and outer sides of one fixed, dark outline pixel.
            mid = frames[:, 48:52].mean((1, 3))
            w = round(WIDTH[i])
            sides = [mid[:, j-5:j+5].argmin(1)+j-5 for j in (120-w, 120+w)]
            stroke = (sides[1]-sides[0])/2
            assert np.ptp(stroke) <= .5, (folder, size, "outline moved")
            rest = self.at(i, "rest").astype(np.int16)
            # Sample inside the left padding, outside the glyphs and rim.
            x = 120-round(WIDTH[i])
            brightness = {}
            for phase in PHASES:
                diff = self.at(i, phase) - rest
                delta = float(np.median(diff[46:54, x+6:x+12]))
                expected = (20 if theme == "dark" else -20) if phase in PRESSED else 0
                assert abs(delta-expected) <= 3, (folder, size, phase, delta)
                brightness[phase] = delta
                # An unrequested keyboard ring is visible outside the left edge.
                assert np.abs(diff[48:52, x-6:x-3]).max() < 12, (folder, size, phase, "ring")
            self.rows[size] = dict(rest_pt=dims[0].tolist(), max_change_pt=movement.tolist(),
                                   outline_width_range_pt=float(np.ptp(stroke)),
                                   brightness=brightness, frames=len(frames))

    def at(self, row, phase, ms=None):
        event = self.events[row, phase]
        # ScreenCaptureKit may omit unchanged frames. Hold the last actual
        # presentation rather than interpolating a motion between events.
        t = event["end"] if ms is None else min(event["end"], event["ms"]+ms)
        idx = np.searchsorted(self.times, t, side="right")-1
        return self.frames[max(0, idx), 2+124*row:102+124*row]


def compare(root, theme, video):
    a, b = [Run(root/theme/app, theme) for app in ("swiftui", "gpui")]
    assert all(a.data[k] == b.data[k] for k in ("os", "keyboardNavigation"))
    assert a.points == b.points
    mismatches = [key for key, hit in a.checks.items() if b.checks[key] != hit]
    assert not mismatches, (theme, mismatches)
    rows = {}
    for i, size in enumerate(SIZES):
        clicks = [n for n in CLICKS if a.checks[i, "clicks", n]]
        drags = [n for n in RELEASES if a.checks[i, "events", n]]
        inset = (2, 2, 3, 5, 6)[i]
        assert clicks == [f"inset-{j}" for j in range(inset, 7)] + ["side", "top"], (size, clicks)
        assert drags == ["release", "corner-up"], (size, drags)
        rows[size] = dict(first_inset_pt=inset, accepted_clicks=clicks, accepted_drags=drags,
                          swiftui=a.rows[size], gpui=b.rows[size])
    result = dict(os=a.data["os"], clicks=5*len(CLICKS), drags=5*len(RELEASES),
                  matched=len(a.checks), rows=rows)
    previous = root/"baseline"/theme/"gpui"
    if (previous/"edges.json").exists():
        old = read(previous)
        assert all(a.data[k] == old[k] for k in ("os", "scale", "dark", "keyboardNavigation",
                                                  "reduceMotion", "increaseContrast", "reduceTransparency"))
        points, checks = inputs(old)
        assert points == a.points
        misses = [key for key, hit in a.checks.items() if checks[key] != hit]
        result["previous_matches"] = len(a.checks)-len(misses)
        result["previous_mismatches"] = misses
        assert misses
    if video:
        movie(root/theme, a, b)
    return result


def movie(path, a, b):
    # Synchronize rows by input time. The dots show posted coordinates,
    # not a cursor from the recording. Play at one quarter speed.
    title = ImageFont.load_default(size=28)
    font = ImageFont.load_default(size=23)
    ink = "#202321"
    labels = ("At rest", "Press the center", "Move to the edge", "Drag to a corner",
              "Move outside", "Drag back in", "Release inside · fires",
              "Press again", "Drag to the opposite corner", "Release in the corner · fires",
              "Press again", "Move below the button", "Release outside · cancels",
              "Start in an empty corner", "Move to the center", "Release · no action")
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", "800x844", "-r", "30", "-i", "-", "-c:v", "libx264", "-crf", "14",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path.with_suffix(".mp4"))]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as writer:
        for phase, label in zip(PHASES, labels, strict=True):
            duration = min(r.events[i, phase]["end"]-r.events[i, phase]["ms"]
                           for r in (a, b) for i in range(5))
            for ms in np.arange(0, duration, 1000/120):
                page = Image.new("RGB", (800, 844), "#faf9f6")
                pen = ImageDraw.Draw(page)
                pen.text((400, 29), label, font=title, anchor="mm", fill=ink)
                for row, size in enumerate(SIZES):
                    y = 92+125*row
                    pen.text((76, y+60), size, font=font, anchor="mm", fill=ink)
                    for x, app, run in ((154, "SwiftUI", a), (480, "GPUI", b)):
                        if row == 0:
                            pen.text((x+160, 70), app, font=font, anchor="mm", fill=ink)
                        frame = Image.fromarray(run.at(row, phase, ms)[5:95])
                        page.paste(frame.resize((320, 120), Image.Resampling.LANCZOS), (x, y))
                        if phase != "rest":
                            e = run.events[row, phase]
                            cx = x+160+(e["x"]-270)*8/3
                            cy = y+60+(e["y"]-46-row*62)*8/3
                            pen.ellipse((cx-6, cy-6, cx+6, cy+6), outline="white", width=2,
                                        fill=ink if phase not in RELEASES else None)
                # Keep the last specimen above the player's native controls.
                pen.rectangle((0, 718, 800, 844), fill=ink)
                for x, text, down in ((56, "Pointer down", True), (322, "Pointer up", False)):
                    pen.ellipse((x, 765, x+16, 781), fill="white" if down else None, outline="white", width=2)
                    pen.text((x+30, 773), text, font=font, anchor="lm", fill="white")
                pen.text((742, 773), "Quarter speed", font=font, anchor="rm", fill="white")
                if phase == "corner" and 120 <= ms < 128:
                    page.save(path.with_suffix(".png"))
                writer.stdin.write(page.tobytes())
        writer.stdin.close()
        assert writer.wait() == 0


def linux(root, theme):
    runs = {}
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            p = root/f"{backend}-{scale}"
            data = read(p)
            assert (data["backend"], data["scale"]) == (backend, scale)
            # Last keyboard frame establishes the expected appearance, scale
            # and initial counter immediately before the four pointer gestures.
            assert json.loads((p/"focus-9.json").read_text())["status"] == "Actions 1023"
            with Image.open(p/"focus-9.png") as im:
                assert im.size == (360*scale, 340*scale)
                text = np.asarray(im.convert("RGB"))[285*scale:303*scale, 250*scale:290*scale]
                assert text.min() < 15 if theme == "light" else text.max() > 235
            checks = iter(data["checks"])
            assert len(data["checks"]) == 20
            count = 1023
            for row, (width, height) in enumerate(zip((63, 78, 92, 96, 104), HEIGHT)):
                center = [270, 46+62*row]
                corner = [270-(width-1)//2, center[1]-(height-1)//2]
                outside = [270+width//2+8, center[1]]
                for name, path in (("corner-in", [corner, center]), ("center-corner", [center, corner]),
                                   ("cancel", [center, outside]), ("reenter", [center, outside, center])):
                    if name in ("center-corner", "reenter"):
                        count += 1 << (2*row+1)
                    assert next(checks) == dict(row=row, gesture=name, path=path, status=f"Actions {count}"), (p, row, name)
            runs[p.name] = len(data["checks"])
    return dict(appearance=theme, checks=runs, matched=sum(runs.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--video", action="store_true")
    parser.add_argument("--linux", choices=("light", "dark"))
    args = parser.parse_args()
    results = linux(args.root, args.linux) if args.linux else {
        t: compare(args.root, t, args.video) for t in ("light", "dark")}
    name = "edge-results.json" if args.linux else "results.json"
    (args.root/name).write_text(json.dumps(results, indent=2)+"\n")
    print("Button edge checks passed", args.root)
