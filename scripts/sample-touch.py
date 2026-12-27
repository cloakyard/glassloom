#!/usr/bin/env python3
"""Align native phone and tablet captures to the delivered SwiftUI touch phases."""
import argparse
import json
import subprocess
import tempfile
from itertools import groupby
from pathlib import Path

import numpy as np
from PIL import Image


def recording_geometry(conditions, width, height):
    # A windowed iPad capture may include other windows or be scaled. Never
    # treat pixels from one of those recordings as full-screen control points.
    scale = conditions["scale"]
    if (scale not in (2, 3) or (width, height) !=
            (round(conditions["width"]*scale), round(conditions["height"]*scale))):
        raise ValueError("Use an unscaled, full-screen portrait recording of the fixture")
    y = round(conditions["markerY"]*scale)
    if width < 320*scale or height < 480*scale or height <= width or not 2 <= y < height-2:
        raise ValueError("Fixture or marker outside portrait capture")
    return scale, y


def contacts(points):
    if (len(points) < 3 or points[0]["phase"] != "down" or points[-1]["phase"] != "up"
            or any(p["phase"] != "move" for p in points[1:-1])):
        raise ValueError("Incomplete or cancelled gesture")
    times = np.array([p["seconds"] for p in points])
    xy = np.array([[p["x"], p["y"]] for p in points])
    if (not np.isfinite(times).all() or not np.isfinite(xy).all() or times[0] != 0
            or np.any(np.diff(times) < 0) or times[-1] <= 0):
        raise ValueError("Invalid input timestamps or coordinates")
    # Use the measured path, even when a quick reversal ends back at the
    # starting coordinate. Stationary holds add no distance. Never interpolate
    # through the dwell before the first move or after the last one.
    travel = np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))
    if travel[-1] <= 0 or not np.isfinite(travel[-1]):
        raise ValueError("No measurable drag")
    half = travel[-1]/2
    i = int(np.searchsorted(travel, half))
    middle = times[i+1]
    if 0 < i < len(travel)-1:
        fraction = (half-travel[i-1])/(travel[i]-travel[i-1])
        middle = times[i]+fraction*(times[i+1]-times[i])
    return {"samples": len(points), "duration": float(times[-1]), "travelPt": float(travel[-1]),
            "firstMove": float(times[1]), "halfTravel": float(middle)}


def align_drag(trace, down, move, up):
    # Align the first move to its marker. Check all three markers independently
    # before comparing a control to a delivered input sample.
    if abs(trace["duration"]-(up-down)) > .1 or abs(trace["firstMove"]-(move-down)) > .1:
        raise ValueError("Contact and movie markers differ by over 100 ms")
    return min(up, move+(trace["halfTravel"]-trace["firstMove"]))


def drag_markers(runs, *, keep_gaps=False):
    # Taps can be shorter than a movie frame. Only a green move between
    # two releases identifies a missing down without borrowing a timestamp.
    return [(d if a == 0 else None, m, u)
            for (a, d), (b, m), (c, u) in zip(runs, runs[1:], runs[2:])
            if (b, c) == (1, 2) and (a == 0 or (keep_gaps and a == 2))]


def release_stop(pts, runs, up):
    """Keep only the continuous part of this blue marker, starting at lift."""
    stop = next((i for _, i in runs if i > up), len(pts))
    for i in range(up, stop):
        if not np.isfinite(pts[i]) or (i > up and pts[i] < pts[i-1]):
            return i
    return stop


def slider_drags(pts, runs, paths):
    names = {2: "beyond", 3: "return", 6: "steps", 7: "steps-return"}
    if len(paths) != 7 or len(drag_markers(runs)) != len(names):
        raise ValueError("Expected seven contacts and four visible slider drags")
    inputs = [(name, f"gesture-{i}.json", paths[i-1], 0, 1 if i in (2, 6) else -1)
              for i, name in names.items()]
    return sample_drags(pts, runs, inputs)


def slider_binding(path):
    """Compare the 252 pt fixture's delivered binding with relative finger travel."""
    if "bindings" not in path[0]:
        return None  # Older captures contain coordinates only.
    origin = path[0]["bindings"]["slider"]
    # Only the final contact in a coalesced packet has a binding reading.
    observed = [(p["x"]-path[0]["x"], p["bindings"]["slider"]) for p in path if "bindings" in p]
    if "bindings" not in path[-1] or len(observed) < 2:
        raise ValueError("Missing final slider binding")
    delta, values = np.array(observed).T
    if not np.isfinite(observed).all() or np.any((values < 0) | (values > 1)):
        raise ValueError("Invalid slider binding")
    predicted = np.clip(origin + np.sign(delta)*np.maximum(0, np.abs(delta)-10)/252, 0, 1)
    errors = 252*np.abs(values-predicted)
    moving = np.flatnonzero(values != origin)
    # Isolate recognition from subsequent travel. The first changed binding
    # appears to reflect the previous delivered move, with the one before
    # that serving as the origin. Test this hypothesis against later events.
    # Never use the release value or coalesced samples to choose the origin.
    response = None
    if len(moving) and 2 <= moving[0] < len(values)-1:
        first = moving[0]
        anchor = delta[first-2]
        prior = delta[first-1:-2]
        model = np.clip(origin + (prior-anchor)/252, 0, 1)
        residual = 252*np.abs(values[first:-1]-model)
        end = np.clip(origin + (delta[-1]-anchor)/252, 0, 1)
        response = {"originPt": round(float(anchor), 4), "moves": len(prior),
                    "maxErrorPt": round(float(residual.max()), 4),
                    "endErrorPt": round(float(252*abs(values[-1]-end)), 4)}

    # Keep the first threshold crossings separate. The physical contact can
    # cross 10 pt inside a packet before SwiftUI receives the delivered move.
    def crossing(delivered):
        for point in path:
            dx = point["x"] - path[0]["x"]
            if abs(dx) >= 10 and (not delivered or "bindings" in point):
                return round(dx, 4)
        return None
    return {"events": len(values), "start": origin, "end": float(values[-1]),
            "contactCrossingPt": crossing(False), "dispatchCrossingPt": crossing(True),
            "unappliedTravelPt": round(float(delta[-1] - 252*(values[-1]-origin)), 4),
            "firstChangePt": float(delta[moving[0]]) if len(moving) else None,
            "maxErrorPt": round(float(errors.max()), 4),
            "endErrorPt": round(float(errors[-1]), 4),
            "previousDispatch": response}


def probe_rows(ffmpeg, scale, marker_y, offsets=(80,)):
    """Read phase, sample index and horizontal sections in a single movie pass."""
    # TouchApp advances one 6 pt magenta cell for each recorded reading.
    # Decode only four scanlines per section even on a full-resolution iPad.
    sources = "".join(f"[s{i}]" for i in range(len(offsets)))
    strips = "".join(f"[s{i}]crop={320*scale}:4:(iw-ow)/2:ih/2{offset*scale-2:+}:exact=1[r{i}];"
                     for i, offset in enumerate(offsets))
    labels = "".join(f"[r{i}]" for i in range(len(offsets)))
    graph = (f"split={len(offsets)+1}[m]{sources};[m]crop={254*scale}:4:{18*scale}:{marker_y-2}:exact=1[tag];"
             f"{strips}[tag]{labels}hstack={len(offsets)+1}")
    raw = subprocess.check_output([*ffmpeg, "-vf", graph, "-fps_mode", "passthrough",
                                   "-pix_fmt", "rgb24", "-f", "rawvideo", "-"])
    width = (254 + 320*len(offsets))*scale
    rows = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 4, width, 3).mean(axis=1)
    phase = rows[:, 2*scale-2:2*scale+2].mean(axis=1)
    cells = rows[:, 14*scale:254*scale].reshape(-1, 40, 6*scale, 3)
    cells = cells[:, :, 2*scale:4*scale].mean(axis=2)
    magenta = (cells[:, :, 0] > 180) & (cells[:, :, 1] < 85) & (cells[:, :, 2] > 180)
    indices = np.where(magenta.sum(axis=1) == 1, magenta.argmax(axis=1), -1)
    return phase, indices, rows[:, 254*scale:]


def solid_cap(line, scale):
    """Locate the white slider cap on the striped chart, excluding the clear lens."""
    # During the fade the unfilled side can already look white while
    # blue ink still shows through the other side. A bright patch inside
    # the lens isn't an edge. Require rail contrast outside both ends.
    white = np.flatnonzero(line.min(axis=1) > 240)
    if (len(white) < 30*scale or np.any(np.diff(white) != 1) or
            white[0] < 34*scale or white[-1] >= 286*scale or
            max(line[white[0]-3*scale, 0], line[white[-1]+3*scale, 0]) > 215):
        return None

    def boundary(red, start):
        # Half contrast against the local rail. The two sides have
        # different backgrounds and the video edges are antialiased.
        level = (red[start] + red[start-3*scale])/2
        i = start
        while i > start-3*scale and red[i-1] > level:
            i -= 1
        return (i-.5+(level-red[i-1])/max(1, red[i]-red[i-1]))/scale

    left = boundary(line[:, 0], white[0])
    right = 320-boundary(line[::-1, 0], len(line)-1-white[-1])
    return {"widthPt": round(float(right-left), 3), "centerPt": round(float((left+right)/2), 3)}


def release_frames(indices, rails, scale, motion, up, stop):
    # Use the first frame bearing each sample. An omitted probe is a gap,
    # never a reason to reuse its neighbour or infer time from frame rate.
    readings = []
    last = -1
    for frame in range(up, stop):
        i = int(indices[frame])
        if i < 0 or i == last:
            continue
        if i < last or i >= len(motion):
            return {"excluded": "Release marker out of order or outside the contact log"}
        sample = motion[i]
        readings.append({"frame": frame, "probe": i, "elapsed": sample["elapsed"],
                         "slider": sample["bindings"]["slider"], "cap": solid_cap(rails[frame], scale)})
        last = i
    return {"observed": readings, "missing": len(motion)-len(readings)}


def control_drags(pts, runs, folder, probes=None):
    # Keep older single-pass studies readable. The tap, stationary picker
    # hold and final tap may have no visible down frame at all.
    repeat = (folder / "06-picker-repeat-forward.json").is_file()
    offsets = {"02-press": -80, "03-leave": -80}
    index = 4
    for control, offset in (("picker", 0), ("slider", 80)):
        for attempt in (("", "repeat-") if repeat else ("",)):
            for direction in ("forward", "return"):
                offsets[f"{index:02}-{control}-{attempt}{direction}"] = offset
                index += 1
        if control == "picker":
            index += 1  # Stationary hold
    for suffix in ("on", "off", "short"):
        offsets[f"{index:02}-switch-{suffix}"] = 195
        index += 1
    inputs = []
    for stem, offset in offsets.items():
        path = folder / (stem + ".json")
        direction = -1 if stem.endswith(("-return", "-off")) else 1
        inputs.append((stem[3:], path.name, json.loads(path.read_text()), offset, direction))
    timeline, selected = sample_drags(pts, runs, inputs, keep_gaps=True)
    # Input and binding share a clock even if the movie dropped frames.
    for (name, _, path, _, _), (_, _, up) in zip(inputs, drag_markers(runs, keep_gaps=True)):
        if name.startswith("slider-") and (binding := slider_binding(path)):
            timeline[name]["sliderBinding"] = binding
            print(name, "slider binding", binding)
            if probes is not None:
                stop = release_stop(pts, runs, up)
                report = release_frames(*probes, path[-1]["releaseMotion"], up, stop)
                timeline[name]["releaseFrames"] = report
                widths = [r["cap"]["widthPt"] for r in report.get("observed", []) if r["cap"]]
                print(name, "solid cap range, pt", (min(widths), max(widths)) if widths else "unobserved",
                      "missing probes", report.get("missing", report.get("excluded")))
    return timeline, selected


def sample_drags(pts, runs, inputs, *, keep_gaps=False):
    strokes = drag_markers(runs, keep_gaps=keep_gaps)
    moves = sum(color == 1 for color, _ in runs)
    if len(strokes) != len(inputs) or moves != len(inputs):
        raise ValueError(f"Expected {len(inputs)} complete drags, observed {len(strokes)} pairs and {moves} moves")
    timeline = {}
    selected = {}
    for (name, filename, path, offset, direction), (d, m, u) in zip(inputs, strokes):
        trace = contacts(path)
        if (path[-1]["x"]-path[0]["x"])*direction <= 0:
            raise ValueError(f"Unexpected drag direction in {filename}")
        if d is None:
            timeline[name] = {"file": filename, "input": trace, "frames": {},
                              "excluded": "Missing down marker between releases"}
            continue
        down, move, up = (float(pts[i]) for i in (d, m, u))
        info = {"file": filename, "input": trace,
                "down": down, "movementBegan": move, "up": up, "frames": {}}
        timeline[name] = info
        # A slow simulator can merge contacts or reorder presentation
        # timestamps. Keep the diagnostic, never invent a midpoint.
        if not np.isfinite(pts[d:u+1]).all() or np.any(np.diff(pts[d:u+1]) < 0):
            info["excluded"] = "Discontinuous movie clock"
            continue
        try:
            mid = align_drag(trace, down, move, up)
        except ValueError as error:
            info["excluded"] = str(error)
            continue
        # Restrict searches to this gesture. A distant frame in the next
        # press must never stand in for a missing release.
        stop = release_stop(pts, runs, u)
        for phase, lo, hi, moment in [("held", d, m, move-.08), ("mid", m, u, mid),
                                      ("dragged", m, u, up-.1), ("up", u, u+1, up),
                                      ("released", u, stop, up+.4)]:
            frame = lo + int(np.argmin(abs(pts[lo:hi]-moment)))
            if abs(pts[frame]-moment) <= .1:
                info["frames"][phase] = float(pts[frame])
                selected.setdefault(frame, []).append((name, phase, offset))
    return timeline, selected


def export_frames(ffmpeg, output, selected, scale, half_size=(160, 39)):
    if not selected:
        return
    dx, dy = (radius*scale for radius in half_size)
    with tempfile.TemporaryDirectory() as tmp:
        expression = "+".join(f"eq(n\\,{i})" for i in sorted(selected))
        subprocess.run([*ffmpeg, "-vf", "select="+expression, "-fps_mode", "passthrough",
                        f"{tmp}/%03d.png"], check=True)
        files = sorted(Path(tmp).glob("*.png"))
        if len(files) != len(selected):
            raise ValueError("Movie samples are incomplete")
        for index, file in zip(sorted(selected), files):
            with Image.open(file) as frame:
                for name, phase, offset in selected[index]:
                    x, y = frame.width/2, frame.height/2 + offset*scale
                    box = tuple(round(v) for v in (x-dx, y-dy, x+dx, y+dy))
                    frame.crop(box).save(output / f"{name}-{phase}.png")


def slider_hold(pts, runs, path):
    """Isolate the initial stationary grip even if later drag markers were lost."""
    if ([phase for phase, _ in runs[:3]] != [-1, 0, 2] or
            [point["phase"] for point in path] != ["down", "up"] or
            any(path[0][axis] != path[1][axis] for axis in ("x", "y"))):
        raise ValueError("Missing stationary first slider contact")
    down, up = runs[1][1], runs[2][1]
    grip = pts[down-1:up+1]
    if not np.isfinite(grip).all() or np.any(np.diff(grip) < 0):
        raise ValueError("Discontinuous movie clock during stationary grip")
    stop = release_stop(pts, runs, up)
    # Use the last red frame and a blue frame from the same release.
    # One held frame is useful for optics, never for response timing.
    released = up + int(np.argmin(abs(pts[up:stop] - (pts[up]+.45))))
    return {down-1: [("hold", "rest", 0)], up-1: [("hold", "lifted", 0)],
            released: [("hold", "released", 0)]}


def check_slider_hold(rest, lifted, released, scale):
    """Check the rail, both chart stripes and the upper rim of SliderStudy."""
    def rows(frame, x, y):
        # Relative to the continuous slider centre in a 312 × 206 pt crop.
        x, y = x+156, y+43
        return frame[y*scale:(y+2)*scale, x*scale:(x+4)*scale, :3].mean(axis=1)

    def patch(frame, x, y):
        return rows(frame, x, y).mean(axis=0)

    if any(frame.shape[:2] != (206*scale, 312*scale) for frame in (rest, lifted, released)):
        raise ValueError("Unexpected slider chart crop")
    if any(patch(frame, -10, -1).min() < 230 for frame in (rest, released)):
        raise ValueError("Missing white cap before or after grip")
    red, _, blue = patch(lifted, -10, -1)
    if blue-red < 140:
        raise ValueError("No blue rail visible through the thumb")
    def stripes(y):
        return patch(lifted, 3, y) - patch(lifted, -7, y)
    chart, face = stripes(-33), stripes(-9)
    if np.linalg.norm(chart) < 30 or face @ chart < .3 * (chart @ chart):
        raise ValueError("Backdrop stripes lost through the thumb")
    # A missing cap also exposes the chart and rail. Require a separate
    # edge response above the resting silhouette before accepting the crop.
    # A dark outline and its bright reflection can cancel in a signed
    # patch mean. Average along the edge before measuring row contrast.
    edge = rows(lifted, -7, -19) - rows(rest, -7, -19)
    if np.max(abs(edge).mean(axis=0)) < 8:
        raise ValueError("Missing lifted slider rim")


def slider_fill_end(frame, scale):
    """Locate the blue rail endpoint in the Controls.swift stripe fixture."""
    line = frame[39*scale-1:39*scale+1].mean(axis=0)
    # The blue track is visible through the raised thumb. Even the blue
    # chart stripes have less than half its blue-to-red contrast.
    filled = np.flatnonzero(line[:, 2] - line[:, 0] > 120)
    if not len(filled):
        raise ValueError("Missing blue slider rail")
    end = (int(filled[-1]) + 1) / scale
    if not 34 <= end <= 286:
        raise ValueError("Slider fill outside the rail")
    return end


def held_spacing(name, frame, scale):
    """Measure the Controls.swift chart through a held lens, in points."""
    if frame.shape != (78*scale, 320*scale, 3):
        raise ValueError("Unexpected control crop")
    # Stay on the flat face, above and below the rail or label.
    if name.startswith("slider-"):
        # The return starts where the previous drag actually settled.
        # A mirrored gesture position can put a stripe outside the lens.
        center = slider_fill_end(frame, scale)
        span, row, radius = 30, 9, 18
        left = round((center - span / 2) / 10) * 10
        if abs(center - (left + span / 2)) > 3:
            raise ValueError("Slider stripes too close to the bevel")
    elif name.startswith("picker-"):
        left, span, row, radius = 220 if name.endswith("-return") else 60, 40, 9, 22
    elif name in ("switch-on", "switch-short"):
        left, span, row, radius = 140, 20, 4, 19
    else:
        # The opaque green on-track hides the stripes on switch-off.
        return None

    # A bare chart has exactly the expected slider spacing. Require the
    # upper reflection independently of how much the face bends the light.
    x = left + span//2
    rim = frame[(37-radius)*scale:(42-radius)*scale, (x-5)*scale:(x+5)*scale]
    if np.ptp(rim, axis=0).mean() < 10:
        raise ValueError("Missing raised rim")
    dark = frame[:6*scale].mean() < 128
    channel = 2 if dark else 0

    # A full 10 pt window on a slider can include the start of the
    # bevel, whose highlight is unrelated to the edge of the stripe.
    half = 3 if name.startswith("slider-") else 5

    def edge(y, x):
        line = frame[(y-1)*scale:(y+1)*scale, (x-half)*scale:(x+half)*scale, channel]
        direction = (1 if x % 20 else -1) * (-1 if dark else 1)
        slope = np.maximum(0, direction * np.diff(np.median(line, axis=0)))
        if slope.sum() < 20:
            raise ValueError(f"Missing stripe at ({x}, {y})")
        return x-half + float(np.average(np.arange(1, len(slope)+1), weights=slope)) / scale

    # Check both absolute positions to reject misaligned captures, even
    # when a translated chart happens to have the right pitch.
    if any(abs(edge(6, x) - x) > .5 for x in (left, left+span)):
        raise ValueError("Misaligned stripe chart")
    return [round(edge(y, left+span) - edge(y, left), 3) for y in (39-row, 39+row)]


def control_clock(pts, markers):
    """Find one continuous decoded clock containing the entire six-drag fixture."""
    if len(markers) != 6:
        raise ValueError(f"Expected six delivered down/move/up sequences, observed {len(markers)}")
    if not np.isfinite(pts).all():
        raise ValueError("Nonfinite presentation timestamp")
    # A simulator can restart the movie clock after recording SpringBoard.
    # Never sort timestamps or use a matching instant from another segment.
    first, last = markers[0][0], markers[-1][2]
    resets = np.flatnonzero(np.diff(pts) < 0) + 1
    lo = max((int(i) for i in resets if i <= first), default=0)
    hi = min((int(i) for i in resets if i > first), default=len(pts))
    if last >= hi or pts[lo] > pts[first] - .25 or pts[hi-1] < pts[last] + .55:
        raise ValueError("No continuous movie clock covers all six gestures and clip margins")
    return lo, pts[lo:hi]


def control_clip(ffmpeg, clock, offset, start, duration, filters, quality, output):
    # Time-based seeking is ambiguous across resets. Decode the same frame
    # range as the stills and rebase only the exported review clip.
    first, stop = np.searchsorted(clock, [start, start + duration])
    trim = f"trim=start_frame={offset+first}:end_frame={offset+stop},setpts=PTS-STARTPTS"
    subprocess.run([*ffmpeg, "-y", "-vf", f"{trim},{filters}", "-an", "-c:v", "libx264",
                    "-crf", str(quality), "-pix_fmt", "yuv420p", "-movflags", "+faststart", output], check=True)
    return clock[first]


def sample(movie, output, hold_only=False):
    def probe(*args):
        return json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
                                                   *args, "-of", "json", movie]))

    conditions = json.loads((output/"conditions.json").read_text())
    stream = probe("-show_entries", "stream=width,height")["streams"][0]
    scale, marker_y = recording_geometry(conditions, stream["width"], stream["height"])
    pts = np.array([float(f["best_effort_timestamp_time"]) for f in
                    probe("-show_entries", "frame=best_effort_timestamp_time")["frames"]])
    ffmpeg = ["ffmpeg", "-loglevel", "fatal", "-i", movie]
    probes = None
    if conditions.get("releaseProbe"):
        samples, indices, rails = probe_rows(ffmpeg, scale, marker_y)
        probes = (indices, rails, scale)
    else:
        marker = f"crop=4:4:{20*scale-2}:{marker_y-2},scale=1:1"
        samples = np.frombuffer(subprocess.check_output([*ffmpeg, "-vf", marker, "-fps_mode", "passthrough",
                                "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]), dtype=np.uint8).reshape(-1, 3)
    assert len(samples) == len(pts)
    colors = np.where(np.ptp(samples, axis=1) > 150, np.argmax(samples, axis=1), -1)
    runs = [(color, next(indices)[0]) for color, indices in groupby(enumerate(colors), key=lambda v: v[1])]
    if hold_only:
        if conditions.get("fixture") != "sliders":
            raise ValueError("Use a SliderStudy recording")
        selected = slider_hold(pts, runs, json.loads((output/"gesture-1.json").read_text()))
        export_frames(ffmpeg, output, selected, scale, (156, 103))
        frames = []
        for name in ("rest", "lifted", "released"):
            with Image.open(output/f"hold-{name}.png") as frame:
                frames.append(np.array(frame.convert("RGB")))
        check_slider_hold(*frames, scale)
        print("Visible slider rail, backdrop and rim at", scale, "×. Still frames only.")
        return
    if conditions.get("fixture") == "controls" and (output/"01-tap.json").exists():
        timeline, selected = control_drags(pts, runs, output, probes)
        export_frames(ffmpeg, output, selected, scale)
        optics = {}
        for name, entry in timeline.items():
            if "held" not in entry["frames"]:
                continue
            with Image.open(output/f"{name}-held.png") as frame:
                try:
                    spans = held_spacing(name, np.asarray(frame.convert("RGB")), scale)
                except ValueError as error:
                    optics[name] = {"excluded": str(error)}
                else:
                    if spans is not None:
                        optics[name] = {"abovePt": spans[0], "belowPt": spans[1]}
        report = {"scale": scale, "exploratory": True, "movieSeconds": timeline, "heldSpacing": optics}
        (output/"timeline.json").write_text(json.dumps(report, indent=2)+"\n")
        for name, entry in timeline.items():
            print(name, entry.get("excluded") or list(entry["frames"]))
        return
    if conditions.get("fixture") == "sliders":
        paths = sorted(output.glob("gesture-*.json"))
        if [p.name for p in paths] != [f"gesture-{n}.json" for n in range(1, 8)]:
            raise ValueError("Incomplete slider contact log")
        timeline, selected = slider_drags(pts, runs, [json.loads(p.read_text()) for p in paths])
        export_frames(ffmpeg, output, selected, scale, (156, 103))
        (output / "timeline.json").write_text(json.dumps({"scale": scale, "movieSeconds": timeline}, indent=2)+"\n")
        for name, entry in timeline.items():
            print(name, entry.get("excluded") or list(entry["frames"]))
        if not selected:
            raise ValueError("No aligned slider frames")
        return
    markers = drag_markers(runs)
    base, clock = control_clock(pts, markers)
    gestures = [(pts[d], pts[m], pts[u]) for d, m, u in markers]
    timeline = {}
    selected = {}
    for (name, offset), (down, move, up) in zip(
            [("button", -80), ("excursion", -80), ("selection", 0), ("slider", 80),
             ("switch-on", 195), ("switch-off", 195)], gestures):
        # Touch and video timestamps have different origins. Keep both clocks
        # so dropped presentation frames cannot masquerade as fast finger input.
        path = output/f"gesture-{len(timeline)+1}.json"
        trace = contacts(json.loads(path.read_text()))
        trace["file"] = path.name
        mid = align_drag(trace, down, move, up)
        raw = clock[(clock >= down-.12) & (clock <= up+.5)]
        timeline[name] = {"down": down, "movementBegan": move, "up": up, "frames": {},
                          "input": trace, "presentationSeconds": raw.tolist()}
        for phase, moment in [("rest", down-0.12), ("held", move-0.1), ("mid", mid),
                              ("dragged", up-0.12), ("releasing", up+0.06), ("released", up+0.5)]:
            index = base + int(np.argmin(abs(clock-moment)))
            timeline[name]["frames"][phase] = float(pts[index])
            selected.setdefault(index, []).append((name, phase, offset))
    export_frames(ffmpeg, output, selected, scale)
    start = gestures[4][0] - 0.25
    duration = gestures[5][2] + 0.55 - start
    # Preserve native pixels, with enough room for a drag past either end.
    crop = f"crop={round(120*scale)}:{round(64*scale)}:(iw-ow)/2:(ih-oh)/2+{round(195*scale)}"
    control_clip(ffmpeg, clock, base, start, duration, crop, 14, output/"switch.mp4")
    start = gestures[0][0] - 0.25
    duration = gestures[3][2] + 0.55 - start
    width, height = round(308*scale), round(232*scale)
    start = control_clip(ffmpeg, clock, base, start, duration,
                         f"crop={width}:{height},scale=616:464,setsar=1,fps=60", 18, output/"gestures.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(timeline["selection"]["frames"]["mid"]-start),
                    "-i", output / "gestures.mp4", "-frames:v", "1", output / "poster.png"], check=True)
    (output / "timeline.json").write_text(json.dumps({"scale": scale, "movieSeconds": timeline}, indent=2)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("movie", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--slider-hold", action="store_true",
                        help="Check stationary slider optics independently of drag timing")
    args = parser.parse_args()
    sample(args.movie, args.output, args.slider_hold)
