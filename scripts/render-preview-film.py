#!/usr/bin/env python3
"""Cut the Fieldwork product introduction from the recorded Glassloom window."""

from functools import lru_cache
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FILM = ROOT / "artwork/film"
DEST = ROOT / "site/public/media"
PHOTOS = ROOT / "crates/glassloom/examples/fieldwork"
sys.path.insert(0, str(FILM))
from score import render as render_score

W, H, FPS = 1920, 1080, 30
DURATION, DEMO_START, CODE_START, END_START = 24, 3.75, 12.7, 18.4
PAPER, INK, WHITE, MUTED = "#f4f1e8", "#122c2c", "#fffaf0", "#bbd4cb"
RESAMPLE = Image.Resampling.LANCZOS


@lru_cache(None)
def font(size, face):
    paths = {
        "sans": ("/System/Library/Fonts/HelveticaNeue.ttc", 10, "DejaVuSans.ttf"),
        "serif": (
            "/System/Library/Fonts/Supplemental/Georgia Italic.ttf",
            0,
            "DejaVuSerif-Italic.ttf",
        ),
        "mono": ("/System/Library/Fonts/Menlo.ttc", 0, "DejaVuSansMono.ttf"),
    }
    name, index, substitute = paths[face]
    try:
        return ImageFont.truetype(name, size, index=index)
    except OSError:
        return ImageFont.truetype(substitute, size)


def text(im, xy, value, size, color, face="sans", anchor="lt"):
    ImageDraw.Draw(im).text(xy, value, font=font(size, face), fill=color, anchor=anchor)


def ease(x):
    x = min(1, max(0, x))
    return x * x * (3 - 2 * x)


def crop(im, center, width, size):
    height = width * size[1] / size[0]
    x, y = center
    return im.transform(
        size,
        Image.Transform.EXTENT,
        (x - width / 2, y - height / 2, x + width / 2, y + height / 2),
        Image.Resampling.BICUBIC,
    )


@lru_cache(None)
def photo(name):
    with Image.open(PHOTOS / name) as src:
        return src.convert("RGB")


@lru_cache(None)
def opening_shade():
    y, x = np.ogrid[0:H, 0:W]
    alpha = 190 * np.clip((y / H - 0.30) / 0.7, 0, 1) ** 0.85 + 28 * (1 - x / W)
    return Image.fromarray(alpha.astype("uint8"))


def opening(t):
    src = photo("river.jpg")
    u = ease(t / DEMO_START)
    im = crop(
        src,
        (src.width * (0.49 + 0.01 * u), src.height * 0.53),
        src.width * (0.89 + 0.04 * u),
        (W, H),
    )
    im.paste((11, 28, 32), (0, 0, W, H), opening_shade())
    text(im, (83, 615), "The cover shot.", 165, WHITE, "serif")
    text(im, (91, 847), "A Rust photo viewer built with Glassloom.", 51, WHITE)
    return im


def decode(start, frames):
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-ss",
        str(start),
        "-i",
        str(FILM / "fieldwork.mp4"),
        "-vf",
        f"fps={FPS},crop=1800:1080:0:66",
        "-frames:v",
        str(frames),
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-",
    ]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as process:
        for _ in range(frames):
            data = process.stdout.read(1800 * 1080 * 3)
            if len(data) != 1800 * 1080 * 3:
                raise RuntimeError("Fieldwork recording ended before the edit point")
            yield Image.frombytes("RGB", (1800, 1080), data)
        if process.wait():
            raise RuntimeError("Fieldwork decode failed")


@lru_cache(None)
def cursor_sprite(scrubbing, squeeze):
    # An original presentation pointer with a light keyline and soft shadow
    # stays legible over both white surf and black sand. The hotspot is (44,44).
    supersample = 4
    size = 112
    layer = Image.new("RGBA", (size * supersample,) * 2)
    shape = (
        [
            (-27, 0),
            (-15, -11),
            (-15, -4),
            (15, -4),
            (15, -11),
            (27, 0),
            (15, 11),
            (15, 4),
            (-15, 4),
            (-15, 11),
        ]
        if scrubbing
        else [(0, 0), (3, 40), (13, 30), (21, 48), (29, 44), (20, 27), (37, 26)]
    )
    scale = 1 - squeeze / 100
    path = [
        (round((44 + x * scale) * supersample), round((44 + y * scale) * supersample))
        for x, y in shape
    ]
    draw = ImageDraw.Draw(layer)
    draw.polygon(path, fill="#202526")
    draw.line(path + [path[0]], fill="#fffefb", width=3 * supersample, joint="curve")
    shadow = Image.new("RGBA", layer.size)
    shadow.putalpha(
        layer.getchannel("A")
        .filter(ImageFilter.GaussianBlur(2.5 * supersample))
        .point(lambda a: a // 2)
    )
    shadow.alpha_composite(layer, dest=(0, 0), source=(0, 0))
    return shadow.resize((size, size), RESAMPLE)


class RecordedPointer:
    def __init__(self, events):
        self.events = events
        self.times = [event["t"] for event in events]
        self.presses = []
        for event in events:
            if event["event"] in ("next", "zoom", "keep"):
                self.presses.append((event, None))
            elif event["event"] == "release":
                start, _ = self.presses[-1]
                self.presses[-1] = (start, event["t"])
        self.zoom, self.zoom_up = next(
            pair for pair in self.presses if pair[0]["event"] == "zoom"
        )

    def paint(self, plate, t):
        i = int(np.searchsorted(self.times, t, side="right"))
        a = self.events[max(0, i - 1)]
        b = self.events[min(i, len(self.events) - 1)]
        span = b["t"] - a["t"]
        u = max(0, min(1, (t - a["t"]) / span)) if span else 0
        x = (a["x"] + (b["x"] - a["x"]) * u) * 2
        y = (a["y"] + (b["y"] - a["y"]) * u) * 2 - 66
        # The window uses a horizontal resize cursor over the percentage
        # and holds that shape until mouse-up, even outside the readout.
        on_readout = (
            t < self.zoom["t"]
            and abs(x / 2 - self.zoom["x"]) <= 23
            and abs((y + 66) / 2 - self.zoom["y"]) <= 10
        )
        scrubbing = on_readout or self.zoom["t"] <= t < self.zoom_up
        pressure = max(
            ease((t - down["t"]) / 0.10) * (1 - ease((t - up) / 0.14))
            for down, up in self.presses
        )
        sprite = cursor_sprite(scrubbing, round(8 * pressure))
        plate.paste(sprite, (round(x) - 44, round(y) - 44), sprite)


def demo(plate, t, last):
    # The editorial close-up follows the slider during the drag, then widens
    # to put the selected frame and the pick count back in view together.
    push = ease((t - 2.0) / 1.12) * (1 - ease((t - 6.2) / 1.35))
    width = 1800 - 575 * push
    panel = crop(plate, (900 + 275 * push, 540 + 165 * push), width, (1480, 888))
    im = Image.new("RGB", (W, H), PAPER)
    x, y = (W - panel.width) // 2, 48
    im.paste(panel, (x, y))
    if t < 2.25:
        line = "Choose a photograph."
    elif t < 6.3:
        line = "Bring the surf closer."
    else:
        line = "Keep the cover."
    text(im, (x, 980), line, 39, INK, "serif")
    text(im, (W - x, 987), "Fieldwork  /  macOS · GPUI", 24, INK, "mono", "rt")
    if t < 0.36:
        return Image.blend(last, im, ease(t / 0.36))
    return im


def code(plate):
    im = Image.new("RGB", (W, H), INK)
    # Take the actual floating slider and the foam around it out of the
    # recording. Keep both edges of the lens in view during this second look.
    panel = crop(plate, (1042, 678), 672, (918, H))
    im.paste(panel, (1002, 0))
    text(im, (80, 125), "Inside the toolbar", 50, MUTED)
    text(im, (72, 223), "A surface for", 95, WHITE, "serif")
    text(im, (72, 341), "your controls.", 95, WHITE, "serif")
    for i, (line, color) in enumerate(
        [
            ("GlassSurface::new(", WHITE),
            ("    GlassMaterial::Regular,", MUTED),
            ("    px(24.),", MUTED),
            (")", WHITE),
        ]
    ):
        text(im, (82, 564 + 57 * i), line, 39, color, "mono")
    text(im, (83, 935), "Rust  /  Fieldwork", 25, MUTED, "mono")
    return im


def closing(t):
    im = Image.new("RGB", (W, H), PAPER)
    # The selected plate becomes the cover of the contact sheet.
    im.paste(
        crop(photo("coast.jpg"), (812 + 35 * ease(t / 4), 470), 720, (762, 912)),
        (1090, 83),
    )
    text(im, (76, 222), "Glassloom", 151, INK)
    text(im, (81, 457), "Liquid Glass for", 70, INK, "serif")
    text(im, (81, 546), "native Rust apps.", 70, INK, "serif")
    text(im, (84, 758), "macOS  ·  Windows  ·  Linux", 33, INK)
    text(im, (85, 882), "glassloom.cloakyard.com/docs", 40, INK)
    return im


def main():
    events = json.loads((FILM / "fieldwork.json").read_text())["events"]
    pointer = RecordedPointer(events)
    actions = {
        e["event"]: DEMO_START + e["t"]
        for e in events
        if e["event"] in ("next", "zoom", "keep")
    }
    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        render_score(tmp / "score.wav", DURATION, actions)
        output = tmp / "intro.mp4"
        cmd = [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{W}x{H}",
            "-r",
            str(FPS),
            "-i",
            "-",
            "-i",
            str(tmp / "score.wav"),
            "-c:v",
            "libx264",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-vf",
            "scale=out_color_matrix=bt709",
            "-colorspace",
            "bt709",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            str(output),
        ]
        intro_end, demo_end, code_end = [
            round(x * FPS) for x in (DEMO_START, CODE_START, END_START)
        ]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
            for i in range(intro_end):
                frame = opening(i / FPS)
                if i == 36:
                    frame.save(tmp / "poster.webp", quality=88)
                encoder.stdin.write(frame.tobytes())
            last = frame
            for i, plate in enumerate(decode(0, demo_end - intro_end)):
                pointer.paint(plate, i / FPS)
                frame = demo(plate, i / FPS, last)
                encoder.stdin.write(frame.tobytes())
            last = frame
            replay_start = pointer.zoom["t"] - 0.50
            for i, plate in enumerate(decode(replay_start, code_end - demo_end)):
                pointer.paint(plate, replay_start + i / FPS)
                frame = code(plate)
                if i < 7:
                    frame = Image.blend(last, frame, ease((i + 1) / 7))
                encoder.stdin.write(frame.tobytes())
            last = frame
            for i in range(DURATION * FPS - code_end):
                frame = closing(i / FPS)
                if i < 9:
                    frame = Image.blend(last, frame, ease((i + 1) / 9))
                encoder.stdin.write(frame.tobytes())
            encoder.stdin.close()
            if encoder.wait():
                raise RuntimeError("Film encoding failed")
        (DEST / "glassloom-0.1-preview.mp4").write_bytes(output.read_bytes())
        (DEST / "glassloom-0.1-poster.webp").write_bytes(
            (tmp / "poster.webp").read_bytes()
        )


if __name__ == "__main__":
    main()
