#!/usr/bin/env python3
"""Extract unscaled SwiftUI tap frames and verify each width against a recorded run."""
import argparse
import json
from pathlib import Path
import runpy
import subprocess
import tempfile

import numpy as np
from PIL import Image

study = runpy.run_path(str(Path(__file__).with_name("measure-button-press.py")))
touch = study["touch"]
DEFAULT = Path(__file__).resolve().parents[1]/"evidence/interaction/apple-27/buttons/retaps/validation"
BUTTONS = (("Go", 124), ("Soundings", 176), ("Save selected locations", 280))
COLUMNS = 4


def sequence(folder, family, row, group, pts, ids, colors, stamps, scale, size, count=3):
    """Match the first movie presentation of each cyan contact, phase and magenta clock cell."""
    label, span = BUTTONS[row]
    width, height = span * scale, 92 * scale
    left = (size[0]-width)//2
    top = (size[1]-height)//2 + study["OFFSETS"][row]*scale
    # Each button received a single, double and triple. Contact IDs in
    # the movie start at zero, while gesture filenames start at one.
    first = row*6 + (1, 2, 4)[count-1]
    index = row*3 + count-1
    if len(group["taps"]) != count:
        raise ValueError(f"Expected {count} taps for {label}")

    def cell(frame, position):
        return dict(x=position % COLUMNS * width, y=position // COLUMNS * height,
                    movieFrame=int(frame), ptsMs=pts[frame])

    rest = int(np.flatnonzero(ids == first-1)[0])-1
    taps, frames = [], []
    for tap, event in enumerate(group["taps"], 1):
        gesture = first + tap - 1
        contacts = json.loads((folder/f"gesture-{gesture}.json").read_text())
        taps.append({key: event[key] for key in ("down", "up", "actions")})
        for phase, color, edge, point in (("press", 0, "down", contacts[0]), ("release", 2, "up", contacts[-1])):
            matches = np.flatnonzero((ids == gesture-1) & (colors == color) & (stamps >= 0))
            seen = {}
            for frame in matches:
                seen.setdefault(int(stamps[frame]), int(frame))
            # An interrupted release can have no stamped frames. Never
            # borrow a frame from the next contact to fill such a gap.
            for (stamp, frame), (ms, measured) in zip(seen.items(), event[phase], strict=True):
                if round(1000*point[phase+"Motion"][stamp]["elapsed"], 2) != ms:
                    raise ValueError(f"Mismatched clock for {gesture} {phase} {stamp}")
                frames.append(dict(**cell(frame, len(frames)+1), atMs=round(event[edge]+ms, 3),
                                   tap=tap, phase=phase, elapsedMs=ms, width=measured,
                                   gesture=gesture, stamp=stamp))
    if not frames or any(a["movieFrame"] >= b["movieFrame"] or a["atMs"] >= b["atMs"]
                         for a, b in zip(frames, frames[1:])):
        raise ValueError(f"Missing or unordered frames for {label}")
    return dict(family=family, appearance=folder.name, group=index, label=label, scale=scale,
                atlas=f"{family}-{folder.name}-{index}.png", columns=COLUMNS, rows=len(frames)//COLUMNS+1,
                cellWidth=width, cellHeight=height, rest=group["rest"], restFrame=cell(rest, 0),
                taps=taps, frames=frames, crop=[left, top, width, height])


def check_atlas(path, item):
    """Re-measure the center four scanlines of every PNG cell, including the resting frame."""
    scale = item["scale"]
    w, h = item["cellWidth"], item["cellHeight"]
    with Image.open(path) as image:
        if image.mode != "RGB" or image.size != (item["columns"]*w, item["rows"]*h):
            raise ValueError(f"Unexpected atlas geometry in {path}")
        pixels = np.asarray(image)
    for frame in [item["restFrame"], *item["frames"]]:
        x, y = frame["x"], frame["y"]
        face = pixels[y:y+h, x:x+w]
        line = face[h//2-2:h//2+2].mean(axis=0)
        if study["width"](line, scale) != frame.get("width", item["rest"]):
            raise ValueError(f"Width differs from archive at {path} frame {frame['movieFrame']}")
        edge = np.concatenate([face[0], face[-1], face[:, 0], face[:, -1]])
        if np.max(abs(edge-np.median(edge, axis=0))) >= 28:
            raise ValueError(f"Clipped face or text at {path} frame {frame['movieFrame']}")


def render(movie, sequences, output):
    filters = [f"split={len(sequences)}"+"".join(f"[v{i}]" for i in range(len(sequences)))]
    files = []
    for row, item in enumerate(sequences):
        chosen = [item["restFrame"], *item["frames"]]
        select = "+".join(f"eq(n,{f['movieFrame']})" for f in chosen)
        left, top, w, h = item["crop"]
        scale = item["scale"]
        # Mirror probe_rows' 254 pt tag and three 320 pt strips during
        # YUV to RGB conversion. FFmpeg's rounding can change with the
        # buffer width. Remove this padding before packing the PNG.
        total = (254 + 3*320)*scale
        offset = (254 + (item["group"]//3)*320)*scale + (320*scale-w)//2
        filters.append(f"[v{row}]select='{select}',crop={w}:{h}:{left}:{top}:exact=1,"
                       f"pad={total}:{h}:{offset}:0,format=rgb24,crop={w}:{h}:{offset}:0,"
                       f"tile={COLUMNS}x{item['rows']}:nb_frames={len(chosen)}[atlas{row}]")
        files += ["-map", f"[atlas{row}]", "-frames:v", "1", "-threads", "2", "-compression_level", "9",
                  output/item["atlas"]]
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-threads", "4", "-i", movie,
                    "-filter_complex_threads", "3", "-filter_complex", ";".join(filters), *files], check=True)
    for item in sequences:
        check_atlas(output/item["atlas"], item)


def extract(folder, family, measurements, output, counts=(3,)):
    movie = folder.with_suffix(".mp4")
    settings = json.loads((folder/"conditions.json").read_text())
    archive = measurements/f"{family}-{folder.name}.json"
    data = json.loads(archive.read_text())
    platform = "iOS" if family == "phone" else "iPadOS"
    if (settings["platform"], settings["backdrop"], settings["fixture"]) != (platform, folder.name, "buttons"):
        raise ValueError(f"Unexpected fixture in {folder}")
    info = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
                       "-show_entries", "stream=width,height:frame=best_effort_timestamp_time", "-of", "json", movie]))
    stream = info["streams"][0]
    size = stream["width"], stream["height"]
    scale, y = touch["recording_geometry"](settings, *size)
    pts = [round(1000*float(f["best_effort_timestamp_time"]), 3) for f in info["frames"]]
    phase, stamps, rows = touch["probe_rows"](["ffmpeg", "-v", "fatal", "-i", movie], scale, y, study["OFFSETS"])
    colors = np.where(np.ptp(phase, axis=1) > 150, np.argmax(phase, axis=1), -1)
    ids = study["sequence_ids"](movie, scale, y)
    if len(pts) != len(phase) or study["retaps"](folder, settings, colors, stamps, rows, ids) != data:
        raise ValueError(f"Decoded contacts and widths do not reproduce {archive}")
    items = [sequence(folder, family, row, data["groups"][3*row+count-1], pts, ids,
                      colors, stamps, scale, size, count)
             for row in range(len(BUTTONS)) for count in counts]
    render(movie, items, output)
    print(f"{archive.name} · {sum(len(item['frames']) for item in items)} stamped frames verified", flush=True)
    return items


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phone", required=True, type=Path, help="iPhone compare-touch --retaps run directory")
    parser.add_argument("--tablet", required=True, type=Path, help="iPad compare-touch --retaps run directory")
    parser.add_argument("--output", required=True, type=Path, help="output directory for index.json and PNG atlases")
    parser.add_argument("--measurements", type=Path, default=DEFAULT, help="recorded retap JSON directory")
    parser.add_argument("--all", action="store_true", help="include singles and doubles alongside triples")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output) as directory:
        stage = Path(directory)
        sequences = []
        for family, run in (("phone", args.phone), ("tablet", args.tablet)):
            for appearance in ("light", "dark"):
                sequences.extend(extract(run/appearance, family, args.measurements, stage,
                                         (1, 2, 3) if args.all else (3,)))
        result = dict(sequences=sequences, notes="Native H.264 movie crops at original resolution. "
                      "First presentation of each marker. atMs is measured relative to first down, "
                      "ptsMs is movie presentation time. The preceding resting frame is separate. No interpolation.")
        index = stage/"index.json"
        index.write_text(json.dumps(result, indent=2)+"\n")
        for item in sequences:
            (stage/item["atlas"]).replace(args.output/item["atlas"])
        index.replace(args.output/index.name)
