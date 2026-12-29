"""Align forward and reverse toolbar scrolling by visible backdrop position."""
import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from toolbar_metrics import recorded_frames

COMMANDS = np.r_[1:65, 63:-1:-1]


class Recording:
    def __init__(self, directory, theme, register=None):
        info = json.loads((directory/"timeline.json").read_text())
        assert info["key"] and info["scale"] == 2 and info["dark"] == (theme == "dark")
        assert not any(info[k] for k in ("increaseContrast", "reduceTransparency", "reduceMotion", "appReducedMotion"))
        self.os = info["os"]
        self.times = np.array(info["frames_ms"])
        self.events = np.array([e["ms"] for e in info["events"]])
        assert np.array_equal([e["offset"] for e in info["events"]], COMMANDS)
        assert np.all(np.diff(self.times) > 0) and np.all(np.diff(self.events) > 0)
        self.images = recorded_frames(directory, len(self.times), compact=register is not None)
        travel = register(self.images) if register else stripe_positions(self.images)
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


def registration(scene, theme):
    name = "coffee" if scene == "photo" else "page-"+theme
    source = np.asarray(Image.open((Path(__file__).resolve().parents[1]/"reference/groups")/(name+".png")).convert("RGB"))

    return register_pixels(source)


def register_pixels(source):
    """Align 2× toolbar crops against an unscaled 600 × 400 backdrop."""
    assert source.shape == (400, 600, 3)

    def signatures(images):
        # Sample uncovered columns on both sides. Normalize for display profile differences.
        pixels = images[:, :, np.r_[4:40:2, 280:316:2]].mean(axis=-1).reshape(len(images), -1)
        pixels -= pixels.mean(axis=1, keepdims=True)
        return pixels / np.linalg.norm(pixels, axis=1, keepdims=True)

    expected = signatures(np.stack([source[72+2*i:200+2*i, 140:460] for i in range(65)]))

    def positions(images):
        matches = signatures(images) @ expected.T
        best = np.sort(matches, axis=1)[:, -2:]
        assert best[:, 1].min() > .99 and np.diff(best).min() > .01, "Ambiguous scroll position"
        assert np.array_equal(images[0], images[-1]), "The original content did not return"
        return matches.argmax(axis=1)
    return positions


def stripe_positions(images):
    # The crop begins 80 pt into the window. The uncovered scanline starts on blue.
    bare = images[:, 4, :, 0] > 150
    expected = (np.arange(320)[None, :]+32-2*np.arange(32)[:, None]) % 64 < 32
    differences = (bare[:, None] != expected[None]).sum(axis=2)
    assert not differences.min(axis=1).any(), "Backdrop between registered positions"
    phase = differences.argmin(axis=1)
    travel = np.rint(np.unwrap(phase*np.pi/16)*16/np.pi).astype(int)
    return travel


def movie(path, native, gpui, *, stacked=False):
    # Retain the actual presentation timing of each app relative to its first command.
    font = ImageFont.load_default(size=20)
    width, height = (336, 360) if stacked else (664, 184)
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{width}x{height}", "-r", "30", "-i", "-", "-c:v", "libx264", "-crf", "14",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path.with_suffix(".mp4"))]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as writer:
        for t in np.arange(-100, max(native.events[-1], gpui.events[-1])+220, 1000/60):
            sheet = Image.new("RGB", (width, height), "#faf9f6")
            pen = ImageDraw.Draw(sheet)
            for i, (name, rec) in enumerate((("SwiftUI", native), ("GPUI", gpui))):
                x, y = (0, 176*i) if stacked else (328*i, 0)
                pen.text((168+x, 24+y), name, font=font, anchor="mm", fill="#202321")
                sheet.paste(Image.fromarray(rec.at(t)), (8+x, 48+y))
            if 190 <= t < 206:
                sheet.save(path.with_suffix(".png"))
            writer.stdin.write(sheet.tobytes())
        writer.stdin.close()
        if writer.wait():
            raise RuntimeError("ffmpeg could not encode the scrolling comparison")
