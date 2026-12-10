#!/usr/bin/env python3
"""Cut the Fieldwork product introduction from the recorded Glassloom window."""

from functools import lru_cache
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont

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


def cursor(plate, t, events):
    # The capture hides the OS cursor. Show the positions posted to the
    # window, easing between clicks and following the original drag samples.
    times = [e["t"] for e in events]
    i = int(np.searchsorted(times, t))
    a, b = events[max(0, i - 1)], events[min(i, len(events) - 1)]
    if i == 0:
        a = dict(t=0.0, x=525.0, y=333.0)
    span = b["t"] - a["t"]
    f = ease((t - a["t"]) / span) if span else 0
    x = (a["x"] + (b["x"] - a["x"]) * f) * 2
    y = (a["y"] + (b["y"] - a["y"]) * f) * 2 - 66
    draw = ImageDraw.Draw(plate)
    shape = [(0, 0), (4, 34), (12, 25), (22, 39), (28, 35), (18, 21), (32, 20)]
    points = [(round(x + dx), round(y + dy)) for dx, dy in shape]
    draw.polygon(points, fill="#fcfaf3")
    draw.line(points + [points[0]], fill="#183034", width=3, joint="curve")


def demo(plate, t, events, last):
    cursor(plate, t, events)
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
                frame = demo(plate, i / FPS, events, last)
                encoder.stdin.write(frame.tobytes())
            last = frame
            for i, plate in enumerate(decode(2.8, code_end - demo_end)):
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
