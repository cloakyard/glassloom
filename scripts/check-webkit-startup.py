#!/usr/bin/env python3
"""Check iPhone WKWebView launch states and count unstyled frames in both full movies."""
import argparse
import csv
import json
from pathlib import Path
import re
import subprocess

import numpy as np
from PIL import Image


def get_frames(movie):
    filters = "crop=1206:240:0:2346,scale=402:80:flags=area,format=gray,showinfo"
    decoded = subprocess.run(["ffmpeg", "-hide_banner", "-fflags", "+igndts", "-i", movie,
                              "-vf", filters, "-fps_mode", "passthrough", "-f", "rawvideo", "-"],
                             capture_output=True, check=True)
    pts = np.array([int(t) for t in re.findall(rb"\bn:\s*\d+\s+pts:\s*(\d+)", decoded.stderr)])
    packets = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                        "packet=pts", "-of", "csv=p=0", movie], text=True)
    if b"time_base: 1/600," not in decoded.stderr or not np.array_equal(pts, sorted(map(int, packets.splitlines()))):
        raise ValueError("Presentation timestamps disagree with the recorded frames")
    return pts, np.frombuffer(decoded.stdout, np.uint8).reshape(len(pts), 80, 402)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sheet", type=Path, help="folder with startup.png, startup.csv and package digests")
    parser.add_argument("before", type=Path, help="original check-webkit-search --record-video output")
    parser.add_argument("after", type=Path, help="updated check-webkit-search --record-video output")
    args = parser.parse_args()
    sheet = np.array(Image.open(args.sheet / "startup.png"))
    with (args.sheet / "startup.csv").open() as data:
        records = list(csv.DictReader(data))
    # The dark left edge, unstyled buttons and Find places text form
    # the template. Test the entire recording including the second launch.
    template = sheet[:75, :155].astype(np.int16)
    for column, (label, run) in enumerate((("before", args.before), ("after", args.after))):
        meta = json.loads((args.sheet / (label+".json")).read_text())
        source = json.loads((run / "frames.json").read_text())
        if not all(source[k] == value for k, value in meta.items()):
            raise ValueError("Unrecognized run "+label)
        pts, frames = get_frames(run / "movie.mov")
        error = np.abs(frames[:, :75, :155]-template).mean(axis=(1, 2))
        matches = np.flatnonzero(error < 10)
        print(label, f"{len(matches)} of {len(pts)} frames match the unstyled controls", matches.tolist())
        rows = [row for row in records if row["take"] == label]
        if len(rows) != 6:
            raise ValueError("Expected six startup frames")
        zero = int(rows[0]["pts600"])
        for i, row in enumerate(rows):
            n, t = int(row["frame"]), int(row["pts600"])
            crop = sheet[i*84:i*84+80, column*410:column*410+402]
            if pts[n] != t or round((t-zero)/.6, 1) != float(row["msFromFirstVisible"]):
                raise ValueError("Changed startup timing at frame "+str(n))
            if not np.array_equal(frames[n], crop):
                raise ValueError("Changed startup crop at frame "+str(n))
        if (label == "before") != bool(len(matches)):
            raise ValueError("Unexpected unstyled control state")


if __name__ == "__main__":
    main()
