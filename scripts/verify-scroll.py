#!/usr/bin/env python3
"""Read the moving backdrop itself to compare the same position in each toolbar."""
import argparse
import json
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from toolbar_metrics import recorded_frames

COMMANDS = np.r_[1:65, 63:-1:-1]


class Recording:
    def __init__(self, directory, theme):
        info = json.loads((directory/"timeline.json").read_text())
        assert info["key"] and info["scale"] == 2 and info["dark"] == (theme == "dark")
        assert not any(info[k] for k in ("increaseContrast", "reduceTransparency", "reduceMotion", "appReducedMotion"))
        self.os = info["os"]
        self.times = np.array(info["frames_ms"])
        self.events = np.array([e["ms"] for e in info["events"]])
        assert np.array_equal([e["offset"] for e in info["events"]], COMMANDS)
        assert np.all(np.diff(self.times) > 0) and np.all(np.diff(self.events) > 0)
        self.images = recorded_frames(directory, len(self.times))
        # The crop begins 80 pt into the window. The uncovered scanline starts on blue.
        bare = self.images[:, 4, :, 0] > 150
        expected = (np.arange(320)[None, :]+32-2*np.arange(32)[:, None]) % 64 < 32
        differences = (bare[:, None] != expected[None]).sum(axis=2)
        assert not differences.min(axis=1).any(), "Backdrop between registered positions"
        phase = differences.argmin(axis=1)
        travel = np.rint(np.unwrap(phase*np.pi/16)*16/np.pi).astype(int)
        assert travel[0] == travel[-1] == 0 and travel.max() == 64
        assert self.images[:, 62:66, [108, 212]].min() >= 245, "Foreground symbols changed"
        self.presented = np.flatnonzero(np.diff(travel)) + 1
        # Use monotonically increasing command numbers to distinguish the return trip.
        x = travel[self.presented]
        self.steps = np.where(self.presented <= travel.argmax(), x, 128-x)
        assert np.all(np.diff(self.steps) > 0)
        self.delays = self.times[self.presented] - self.events[self.steps-1]
        assert np.all((self.delays >= 0) & (self.delays < 140)), self.delays

    def summary(self):
        missing = np.setdiff1d(np.arange(1, 129), self.steps).tolist()
        return dict(frames=len(self.images), presented_steps=len(self.steps), missing_commands=missing,
                    median_delay_ms=round(float(np.median(self.delays)), 1),
                    p95_delay_ms=round(float(np.percentile(self.delays, 95)), 1))

    def at(self, t):
        return self.images[max(0, np.searchsorted(self.times, t, side="right")-1)]


def compare(native, gpui):
    assert native.os == gpui.os
    steps, i, j = np.intersect1d(native.steps, gpui.steps, return_indices=True)
    assert len(steps) >= 115, "Too few matched presentations"
    a, b = [r.images[r.presented[idx]].astype(float) for r, idx in ((native, i), (gpui, j))]
    y, x = np.ogrid[:128, :320]
    radius = np.hypot(abs(x+.5-160)-52, y+.5-64)
    mask = (radius < 40) & (radius > 12)
    error = float(abs(a[:, mask]-b[:, mask]).mean())
    # A one-step-old frame should be a worse match than the registered presentation.
    consecutive = np.diff(steps) == 1
    stale = float(abs(a[1:][consecutive][:, mask]-b[:-1][consecutive][:, mask]).mean())
    assert error < stale and error < 10, (error, stale)
    return dict(swiftui=native.summary(), gpui=gpui.summary(), matched_steps=len(steps),
                face_rgb_mae=round(error, 3), previous_step_rgb_mae=round(stale, 3))


def movie(path, native, gpui):
    # Retain the actual presentation timing of each app relative to its first command.
    font = ImageFont.load_default(size=20)
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", "664x184", "-r", "30", "-i", "-", "-c:v", "libx264", "-crf", "14",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path.with_suffix(".mp4"))]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as writer:
        for t in np.arange(-100, max(native.events[-1], gpui.events[-1])+220, 1000/60):
            sheet = Image.new("RGB", (664, 184), "#faf9f6")
            pen = ImageDraw.Draw(sheet)
            for i, (name, rec) in enumerate((("SwiftUI", native), ("GPUI", gpui))):
                pen.text((168+i*328, 24), name, font=font, anchor="mm", fill="#202321")
                sheet.paste(Image.fromarray(rec.at(t)), (8+i*328, 48))
            if 190 <= t < 206:
                sheet.save(path.with_suffix(".png"))
            writer.stdin.write(sheet.tobytes())
        writer.stdin.close()
        if writer.wait():
            raise RuntimeError("ffmpeg could not encode the scrolling comparison")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--video", action="store_true")
    args = parser.parse_args()
    report = {}
    for theme in ("light", "dark"):
        native, gpui = [Recording(args.root/theme/app, theme) for app in ("swiftui", "gpui")]
        report[theme] = compare(native, gpui)
        print(theme, report[theme])
        if args.video:
            movie(args.root/theme, native, gpui)
    (args.root/"results.json").write_text(json.dumps(report, indent=2)+"\n")


if __name__ == "__main__":
    main()
