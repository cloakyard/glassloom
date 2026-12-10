#!/usr/bin/env python3
"""Render paired quarter-speed Mac crops from 120 ms before to 540 ms after release."""
import argparse
import json
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1] / "evidence/interaction/library-toolbar-motion/mac"


def render(folder):
    recordings = []
    for name in ("swiftui", "gpui"):
        directory = folder / name
        meta = json.loads((directory / "timeline.json").read_text())
        release, = [cmd["ms"] for cmd in meta["commands"] if cmd["phase"] == "release"]
        with np.load(directory / "frames.npz", allow_pickle=False) as data:
            rgb = data["rgb"]
        recordings.append((np.asarray(meta["frames_ms"]) - release, rgb))

    fps = 60
    samples = []
    for offset in np.arange(-120., 540., 1000/(4*fps)):
        images = []
        for t, frames in recordings:
            index = np.searchsorted(t, offset, side="right") - 1
            assert 0 <= index < len(frames) and offset <= t[-1]
            images.append(frames[index])
        samples.append(np.concatenate(images, axis=1))
    h, w, _ = samples[0].shape
    # Enlarge each captured pixel equally. Encoding never feeds into the measurements.
    Image.fromarray(samples[0]).resize((2*w, 2*h), Image.Resampling.NEAREST).save(folder/"release-poster.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                    "-s", f"{w}x{h}", "-framerate", str(fps), "-i", "-", "-vf", "scale=iw*2:ih*2:flags=neighbor",
                    "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                    str(folder/"release.mp4")], input=np.asarray(samples).tobytes(), check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?", default=ROOT)
    directory = parser.parse_args().directory
    for theme in ("light", "dark"):
        render(directory / theme)
