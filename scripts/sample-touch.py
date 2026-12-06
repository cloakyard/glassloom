#!/usr/bin/env python3
"""Sample the iPhone 17 Pro fixture by delivered touch phase and movie timestamps."""
import argparse
import json
import subprocess
import tempfile
from itertools import groupby
from pathlib import Path

import numpy as np
from PIL import Image


def sample(movie, output):
    def probe(*args):
        return json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
                                                   *args, "-of", "json", movie]))

    width = probe("-show_entries", "stream=width")["streams"][0]["width"]
    scale = width / 402  # iPhone 17 Pro portrait logical width
    pts = np.array([float(f["best_effort_timestamp_time"]) for f in
                    probe("-show_entries", "frame=best_effort_timestamp_time")["frames"]])
    ffmpeg = ["ffmpeg", "-loglevel", "fatal", "-i", movie]
    marker = f"crop=4:4:{int(20*scale)}:{int(694*scale)},scale=1:1"
    samples = np.frombuffer(subprocess.check_output([*ffmpeg, "-vf", marker, "-fps_mode", "passthrough",
                            "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]), dtype=np.uint8).reshape(-1, 3)
    assert len(samples) == len(pts)
    colors = np.where(np.ptp(samples, axis=1) > 150, np.argmax(samples, axis=1), -1)
    runs = [(color, next(indices)[0]) for color, indices in groupby(enumerate(colors), key=lambda v: v[1])]
    gestures = [(pts[d], pts[m], pts[u]) for (a, d), (b, m), (c, u) in zip(runs, runs[1:], runs[2:])
                if (a, b, c) == (0, 1, 2)]
    if len(gestures) not in (4, 6):
        raise ValueError(f"Expected four or six delivered down/move/up sequences, observed {len(gestures)}")
    output.mkdir(parents=True, exist_ok=True)
    timeline = {}
    selected = {}
    for (name, offset), (down, move, up) in zip(
            [("button", -80), ("excursion", -80), ("selection", 0), ("slider", 80),
             ("switch-on", 195), ("switch-off", 195)], gestures):
        timeline[name] = {"down": down, "movementBegan": move, "up": up, "frames": {}}
        # XCTest holds the final position for 500 ms before lifting.
        for phase, moment in [("rest", down-0.12), ("held", move-0.1), ("mid", (move+up-0.5)/2),
                              ("dragged", up-0.12), ("releasing", up+0.06), ("released", up+0.5)]:
            index = int(np.argmin(abs(pts-moment)))
            timeline[name]["frames"][phase] = float(pts[index])
            selected[index] = (name, phase, offset)
    with tempfile.TemporaryDirectory() as tmp:
        expression = "+".join(f"eq(n\\,{i})" for i in sorted(selected))
        subprocess.run([*ffmpeg, "-vf", "select="+expression, "-fps_mode", "passthrough",
                        f"{tmp}/%03d.png"], check=True)
        files = sorted(Path(tmp).glob("*.png"))
        if len(files) != len(selected):
            raise ValueError("Movie samples are incomplete")
        for index, file in zip(sorted(selected), files):
            name, phase, offset = selected[index]
            with Image.open(file) as frame:
                x, y = frame.width/2, frame.height/2 + offset*scale
                box = tuple(round(v) for v in (x-160*scale, y-39*scale, x+160*scale, y+39*scale))
                frame.crop(box).save(output / f"{name}-{phase}.png")
    if len(gestures) == 6:
        start = gestures[4][0] - 0.25
        duration = gestures[5][2] + 0.55 - start
        # Preserve the native 3× pixels, with enough room for a drag past either end.
        crop = f"crop={round(120*scale)}:{round(64*scale)}:(iw-ow)/2:(ih-oh)/2+{round(195*scale)}"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(start), "-i", movie,
                        "-t", str(duration), "-vf", crop, "-an", "-c:v", "libx264", "-crf", "14",
                        "-pix_fmt", "yuv420p", "-movflags", "+faststart", output/"switch.mp4"], check=True)
    start = gestures[0][0] - 0.25
    duration = gestures[3][2] + 0.55 - start
    width, height = round(308*scale), round(232*scale)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(start), "-i", movie, "-t", str(duration),
                    "-vf", f"crop={width}:{height},scale=616:464,setsar=1,fps=60", "-an", "-c:v", "libx264",
                    "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", output / "gestures.mp4"], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(timeline["selection"]["frames"]["mid"]-start),
                    "-i", output / "gestures.mp4", "-frames:v", "1", output / "poster.png"], check=True)
    (output / "timeline.json").write_text(json.dumps({"scale": scale, "movieSeconds": timeline}, indent=2)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("movie", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    sample(args.movie, args.output)
