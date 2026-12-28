#!/usr/bin/env python3
"""Pair each marked SwiftUI picker frame with its delivered touch sample."""
import argparse
import json
from pathlib import Path
import runpy
import subprocess

import numpy as np

touch = runpy.run_path(str(Path(__file__).with_name("sample-touch.py")))


def frames(movie, conditions):
    shape = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
                                     "-show_entries", "stream=width,height", "-of", "csv=p=0", movie])
    width, height = map(int, shape.split(b","))
    scale, y = touch["recording_geometry"](conditions, width, height)
    # Read the marker strip and a slice above the text in the same decoded frame.
    # Exact crop avoids rounding an odd scan line to the chroma grid.
    # Stamps, not movie time, identify contacts. Renumber the decoded frames
    # for the raw muxer because recordings can repeat presentation times.
    offset = (width - 320 * scale) // 2
    filters = (f"split[a][b];[a]crop={width}:{36*scale}:0:{y-31*scale}:exact=1[p];"
               f"[b]crop={width}:{10*scale}:0:{height//2-16*scale}:exact=1[r];[p][r]vstack,setpts=N/(60*TB)")
    command = ["ffmpeg", "-v", "error", "-i", movie, "-filter_complex", filters,
               "-fps_mode", "passthrough", "-enc_time_base", "1:60", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
    size = width * scale * 46 * 3
    with subprocess.Popen(command, stdout=subprocess.PIPE) as proc:
        while data := proc.stdout.read(size):
            rgb = np.frombuffer(data, dtype=np.uint8).reshape((46*scale, width, 3))
            if rgb[31*scale, 20*scale, 1] < 180 or rgb[31*scale, 20*scale, 0] > 80:
                continue
            r, g, b = rgb[6*scale].T
            seq = np.flatnonzero((r < 80) & (g > 180) & (b > 180))
            if not len(seq):
                continue
            r, g, b = rgb[18*scale].T
            flag = np.flatnonzero((r > 175) & (g < 95) & (b > 175))
            if not len(flag):
                continue
            gesture = round(((seq.mean()+.5)/scale-35)/6)+1
            index = round(((flag.mean()+.5)/scale-17.5)/3)
            yield gesture, index, rgb[36*scale:, offset:offset+320*scale]
        if proc.wait():
            raise ValueError("Picker movie decoding failed")


def outline(crop, scale):
    # The contact is known, not the face position. Find two strong, separated
    # gradients without predicting a center from the spring under test.
    centers, widths = [], []
    for dy in range(12, 6, -1):
        line = crop[(16-dy)*scale].astype(float)
        edges = np.linalg.norm(np.diff(line, axis=0), axis=1)
        a = int(edges.argmax())
        edges[max(0, a-70*scale):a+70*scale] = 0
        b = int(edges.argmax())
        centers.append((a+b+2)/(2*scale))
        widths.append(abs(a-b)/scale)
    center = float(np.median(centers))
    if sum(abs(x-center) < 1.25 for x in centers) < 3 or not 96 <= widths[-1] <= 116:
        raise ValueError(f"Unstable rim at {centers}, widths {widths}")
    return [round(center, 3), round(widths[-1], 3)]


def measure(folder):
    conditions = json.loads((folder/"conditions.json").read_text())
    assert conditions["pickerSampleProbe"] and conditions["fixture"] == "controls"
    assert not any(conditions[k] for k in ("reduceMotion", "reduceTransparency", "increaseContrast"))
    runs = []
    speeds = (140, 270, 420) if conditions.get("pickerValidation") else (180, 100, 360)
    for i, speed in enumerate(speed for speed in speeds for _ in range(2)):
        points = json.loads((folder/f"gesture-{i+1}.json").read_text())
        path = touch["contacts"](points)
        assert abs(path["travelPt"] - 168) < 1e-6 and 16+3*len(points) <= conditions["width"]
        start = 0 if i%2 == 0 else 2
        assert all(p["bindings"]["selection"] == start for p in points[:-1] if "bindings" in p)
        assert points[-1]["afterRelease"]["bindings"]["selection"] == 2-start
        samples = [[round(p["seconds"]*1000, 4), round(p["x"]-conditions["width"]/2+160, 4),
                    "delivered" in p] for p in points]
        runs.append(dict(speed=speed, start=start, samples=samples, frames=[]))

    last = (0, 0)
    for gesture, index, crop in frames(folder.with_suffix(".mp4"), conditions):
        if last == (gesture, index):
            continue
        assert last < (gesture, index) and 1 <= gesture <= 6
        last = gesture, index
        run = runs[gesture-1]
        assert 0 < index < len(run["samples"])-1 and run["samples"][index][2]
        run["frames"].append([index, *outline(crop, conditions["scale"])])
    for run in runs:
        assert len(run["frames"]) >= (len(run["samples"])-2) * .5
    return dict(conditions=conditions, runs=runs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(measure(parser.parse_args().folder), separators=(",", ":")))
