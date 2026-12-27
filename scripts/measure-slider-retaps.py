#!/usr/bin/env python3
"""Read stamped SwiftUI slider re-grips, or verify their native-scale capture sheets."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import tempfile

import numpy as np
from PIL import Image

scripts = Path(__file__).parent
geometry = runpy.run_path(str(scripts/"sample-touch.py"))["recording_geometry"]
section = runpy.run_path(str(scripts/"verify-interaction.py"))["cross_section"]
TAPS = (1, 1, 1, 2, 1, 2, 3, 1, 2, 1, 2, 3)
COLUMNS = 12


def read(path):
    return json.loads(path.read_text())


def decode(movie, settings, path):
    info = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
                      "-show_entries", "stream=width,height,nb_frames", "-of", "json", movie]))
    stream = info["streams"][0]
    scale, y = geometry(settings, stream["width"], stream["height"])
    w, h = 176*scale, 56*scale
    # Number decoded frames before splitting. The movie clock can restart.
    # Only the markers and the native input log supply observation times.
    graph = (f"[0:v]settb=1/60,setpts=N,split=3[a][b][c];"
             f"[a]crop={w}:4:{16*scale}:{y-25*scale-2}:exact=1[id];"
             f"[b]crop={w}:4:{16*scale}:{y-2}:exact=1[phase];"
             f"[c]crop={w}:{h}:(iw-ow)/2:(ih-oh)/2+{80*scale}:exact=1[cap];"
             "[id][phase][cap]vstack=inputs=3")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-threads", "4", "-i", movie,
                    "-filter_complex_threads", "1", "-filter_complex", graph, "-enc_time_base", "1:60",
                    "-fps_mode", "passthrough", "-pix_fmt", "rgb24", "-f", "rawvideo", path], check=True)
    frames = np.memmap(path, dtype=np.uint8, mode="r").reshape(-1, h+8, w, 3)
    if "nb_frames" in stream and len(frames) != int(stream["nb_frames"]):
        raise ValueError("Marker count differs from movie frame count")
    return frames


def markers(tags, scale):
    def cell(start, count):
        strips = tags[:, start:start+4, 16*scale:(16+6*count)*scale].reshape(-1, 4, count, 6*scale, 3)
        red, green, blue = strips[:, :, :, 2*scale:4*scale].mean(axis=(1, 3)).transpose(2, 0, 1)
        if start == 0:
            on = (red < 100) & (green > 150) & (blue > 150)
        else:
            on = (red > 180) & (green < 85) & (blue > 180)
        return np.where(on.sum(axis=1) == 1, on.argmax(axis=1), -1)
    phase = tags[:, 4:8, 4*scale-2:4*scale+2].mean(axis=(1, 2))
    colors = np.where(np.ptp(phase, axis=1) > 150, np.argmax(phase, axis=1), -1)
    return cell(0, len(TAPS)), colors, cell(4, 26)


def select(ids, phases, stamps):
    # The next appearance can start on the prior app's final blue frame.
    # Require an unmarked separator and reject a restart inside a sequence.
    starts = np.flatnonzero((ids == 0) & (phases == 0))
    if not len(starts) or starts[0] == 0 or ids[starts[0]-1] != -1:
        raise ValueError("No distinct start of slider hold")
    first = int(starts[0])
    residue = np.flatnonzero(ids[:first] >= 0)
    if np.any(ids[residue] != len(TAPS)-1) or np.any(phases[residue] != 2):
        raise ValueError("Unexpected marker before slider hold")
    chosen = []
    last = None
    for frame in range(first, len(ids)):
        key = (int(ids[frame]), int(phases[frame]), int(stamps[frame]))
        if key[0] < 0 or key[1] < 0:
            continue
        if key[1] == 1:
            raise ValueError("Unexpected move during stationary press")
        if last and key < last:
            raise ValueError("Out-of-order contact, phase or sample stamp")
        if key != last:
            chosen.append((frame, *key))
        last = key
    return residue.tolist(), chosen


def optics(face, scale):
    # Same blue-rail patch as sample-touch.check_slider_hold, and the
    # slider scanline and centering gate from verify-interaction.
    red, _, blue = face[27*scale:29*scale, 34*scale:38*scale].mean(axis=(0, 1))
    rim = section(Image.fromarray(face), scale, (44, 28), 4, (5, 38))
    width = rim["width"] if abs(rim["centerX"]-44) < 2 else None
    return round(float(blue-red), 2), width


def contact_log(contacts, settings):
    if (not settings.get("sliderRetaps") or not settings["releaseProbe"] or
            settings["reduceMotion"] or settings["reduceTransparency"]):
        raise ValueError("Expected the standard slider re-grip fixture")
    result = []
    previous_up = previous_dispatch = None
    for i, ((down, up), tap) in enumerate(zip(contacts, TAPS, strict=True)):
        if ((down["phase"], up["phase"]) != ("down", "up") or down["tapCount"] != tap or
                down["seconds"] != 0 or up["seconds"] <= 0 or
                abs(down["x"]-settings["width"]/2) > 1 or abs(down["y"]-settings["height"]/2-80) > 1 or
                (up["x"], up["y"]) != (down["x"], down["y"])):
            raise ValueError("Expected stationary touches on the middle of the slider")
        press, release = down["pressMotion"], up["releaseMotion"]
        for samples in (press, release):
            times = [0, *(p["elapsed"] for p in samples)]
            if not np.isfinite(times).all() or np.any(np.diff(times) <= 0):
                raise ValueError("Non-increasing phase clock")
        if i+1 == len(TAPS) or TAPS[i+1] == 1:
            if not release or release[-1]["elapsed"] < .4 or release[-1]["bindings"]["sliderEditing"]:
                raise ValueError("Independent sequence lacks a settled release")
        states = [p["bindings"] for p in (down, *press, up, *release)]
        if any(s["slider"] != .5 for s in states):
            raise ValueError("Unexpected slider value change")
        start = down["origin"]
        begin, end = start+down["delivered"], start+up["delivered"]
        if (not np.isfinite([start, begin, end, up["seconds"]]).all() or begin >= end or
                (i and (start < previous_up or begin <= previous_dispatch))):
            raise ValueError("Overlapping or invalid contact clocks")
        result.append(dict(tap=tap, durationMs=round(up["seconds"]*1000, 4),
                           inputGapMs=round((start-previous_up)*1000, 5) if i else None,
                           dispatchGapMs=round((begin-previous_dispatch)*1000, 4) if i else None,
                           editingReads=sum(s["sliderEditing"] for s in states), bindingReads=len(states),
                           press=[], release=[]))
        previous_up, previous_dispatch = start+up["seconds"], end
    return result


def measure(tags, faces, numbers, contacts, settings):
    records = contact_log(contacts, settings)
    scale = settings["scale"]
    ids, colors, stamps = markers(tags, scale)
    missing = 0
    for i, (record, events) in enumerate(zip(records, contacts, strict=True)):
        for phase, color, event in zip(("press", "release"), (0, 2), events, strict=True):
            clock = event[phase+"Motion"]
            observed = 0
            for index in np.flatnonzero((ids == i) & (colors == color)):
                stamp = int(stamps[index])
                if stamp >= len(clock):
                    raise ValueError("Movie stamp outside contact clock")
                # An unstamped transition is useful visually but has no
                # measured elapsed time. Never assign it a zero timestamp.
                elapsed = round(clock[stamp]["elapsed"]*1000, 3) if stamp >= 0 else None
                observed += stamp >= 0
                rail, width = optics(faces[index], scale)
                record[phase].append([numbers[index], stamp, elapsed, rail, width])
            missing += len(clock)-observed
    return dict(columns=["movieFrame", "stamp", "elapsedMs", "blueMinusRed", "rimWidthPt"],
                missingStamps=missing, contacts=records)


def pack(folder, output):
    settings = read(folder/"conditions.json")
    if len(list(folder.glob("gesture-*.json"))) != len(TAPS):
        raise ValueError("Expected exactly twelve slider contacts")
    contacts = [read(folder/f"gesture-{i+1}.json") for i in range(len(TAPS))]
    movie = folder.with_suffix(".mp4")
    scale = settings["scale"]
    with tempfile.TemporaryDirectory() as tmp:
        frames = decode(movie, settings, Path(tmp)/"raw.rgb")
        residue, chosen = select(*markers(frames[:, :8], scale))
        numbers = [f for f, *_ in chosen]
        tags = frames[numbers, :8]
        faces = frames[numbers, 8:, 44*scale:132*scale]
    report = measure(tags, faces, numbers, contacts, settings)
    # Wrap both full marker rows above each native-scale cap so the
    # sequence ID and clock can be re-read without the original video.
    h, w = 56*scale+16, 88*scale
    rows = (len(numbers)+COLUMNS-1)//COLUMNS
    sheet = np.zeros((rows*h, COLUMNS*w, 3), dtype=np.uint8)
    for i, (tag, face) in enumerate(zip(tags, faces, strict=True)):
        y, x = (i//COLUMNS)*h, (i%COLUMNS)*w
        sheet[y:y+16, x:x+w] = tag.reshape(16, w, 3)
        sheet[y+16:y+h, x:x+w] = face
    output.mkdir(parents=True, exist_ok=True)
    Image.fromarray(sheet).save(output/"frames.png")
    (output/"contacts.json").write_text(json.dumps(contacts, separators=(",", ":"))+"\n")
    index = dict(conditions=settings, movieSHA256=hashlib.sha256(movie.read_bytes()).hexdigest(),
                 ignoredPrelaunch=residue, frames=numbers)
    (output/"index.json").write_text(json.dumps(index, indent=2)+"\n")
    (output/"results.json").write_text(json.dumps(report, separators=(",", ":"))+"\n")


def check(folder):
    index = read(folder/"index.json")
    settings, numbers = index["conditions"], index["frames"]
    if not numbers or any(b <= a for a, b in zip(numbers, numbers[1:])):
        raise ValueError("Bad archive frame order")
    scale = settings["scale"]
    h, w = 56*scale+16, 88*scale
    with Image.open(folder/"frames.png") as image:
        rows = (len(numbers)+COLUMNS-1)//COLUMNS
        if image.mode != "RGB" or image.size != (COLUMNS*w, rows*h):
            raise ValueError("Unexpected capture sheet dimensions")
        sheet = np.asarray(image)
    cells = sheet.reshape(-1, h, COLUMNS, w, 3).transpose(0, 2, 1, 3, 4).reshape(-1, h, w, 3)[:len(numbers)]
    tags = cells[:, :16].reshape(-1, 8, 2*w, 3)
    keys = list(zip(*markers(tags, scale), strict=True))
    if (keys[0][:2] != (0, 0) or any(i < 0 or phase not in (0, 2) for i, phase, _ in keys)
            or any(a >= b for a, b in zip(keys, keys[1:]))):
        raise ValueError("Missing or unordered archived marker")
    result = measure(tags, cells[:, 16:], numbers, read(folder/"contacts.json"), settings)
    if result != read(folder/"results.json"):
        raise ValueError("Clock or pixel measurement differs from archive")
    print(folder, len(numbers), "marked frames,", result["missingStamps"], "missing stamps")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="light or dark capture, or an existing archive for --check")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output", type=Path, help="write a replayable archive and verify it")
    mode.add_argument("--check", action="store_true", help="verify archived clocks and pixels")
    args = parser.parse_args()
    if args.output:
        pack(args.folder, args.output)
    check(args.output or args.folder)
