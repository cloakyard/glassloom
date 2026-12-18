#!/usr/bin/env python3
"""Cut the 0.2 film from Fieldwork and paired renderer captures."""

import argparse
from functools import lru_cache
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image, ImageCms, ImageDraw, ImageFont

from fixture import STRENGTHS, tile_position

ROOT = Path(__file__).resolve().parents[1]
FILM = ROOT / "artwork/film"
DEST = ROOT / "site/public/media"
PHOTOS = ROOT / "crates/glassloom/examples/fieldwork"
sys.path.insert(0, str(FILM))
from score import render as render_score

W, H = 1920, 1080
TIMELINE = json.loads((FILM / "chapters.json").read_text())
FPS, CHAPTERS = TIMELINE["fps"], TIMELINE["chapters"]
DURATION = TIMELINE["frames"] / FPS
DEMO_START = CHAPTERS[1]["start"] / FPS
# Decoder entry points immediately after the dissolves.
CHAPTER_FRAMES = [chapter["still"] for chapter in CHAPTERS[1:]]
REGULAR = ROOT / "evidence/interaction/scroll-glass/regular-rim"
PAPER, INK, WHITE, MUTED = "#f4f1e8", "#122c2c", "#fffaf0", "#bbd4cb"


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
    text(im, (90, 504), "0.2    /    PREVIEW", 33, WHITE, "mono")
    text(im, (79, 611), "Glassloom", 162, WHITE, "serif")
    text(im, (91, 847), "Liquid Glass for Rust", 51, WHITE)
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
        line = "Watch the floating toolbar."
    elif t < 6.3:
        line = "The surf moves under the controls."
    else:
        line = "The label stays sharp."
    text(im, (x, 980), line, 39, INK, "serif")
    text(im, (W - x, 987), "Fieldwork   /   macOS · Metal", 24, INK, "mono", "rt")
    if t < 0.36:
        return Image.blend(last, im, ease(t / 0.36))
    return im


@lru_cache(None)
def comparison(theme, material):
    if material == "Clear":
        base = ROOT / "evidence/macos/clear-rim"
        pair = [capture(base / theme / f"chart-{name}.png") for name in ("after", "swiftui")]
        result = json.loads((base / "results.json").read_text())[theme]
    else:
        # The four rows are before, reference, after, reference. Use the latter pair.
        chart = capture(REGULAR / "charts" / theme / "chart.png")
        assert chart.size == (544, 768)
        pair = [chart.crop((0, y, 544, y + 192)) for y in (384, 576)]
        result = json.loads((REGULAR / "results.json").read_text())["charts"][theme]
    assert all(p.size == (544, 192) for p in pair)
    return pair, result["chart"]


def capture(path):
    with Image.open(path) as image:
        rgb = image.convert("RGB")
        if profile := image.info.get("icc_profile"):
            return ImageCms.profileToProfile(rgb, ImageCms.getOpenProfile(BytesIO(profile)), ImageCms.createProfile("sRGB"))
        return rgb


def place_panel(im, xy, width, panel):
    x, y = xy
    im.paste(panel.resize((width, round(width * panel.height / panel.width)), Image.Resampling.LANCZOS), (x, y))


@lru_cache(None)
def matched(theme, material):
    light = theme == "light"
    bg, fg, secondary = (PAPER, INK, "#375f5e") if light else (INK, WHITE, MUTED)
    im = Image.new("RGB", (W, H), bg)
    pair, scores = comparison(theme, material)
    text(im, (106, 83), "macOS   /   2×   /   " + ("AQUA" if light else "DARK AQUA"), 29, secondary, "mono")
    text(im, (98, 166), material, 130, fg, "serif")
    text(im, (1814, 228), "Same backdrop. Same 248 × 76 pt capsule.", 40, fg, anchor="rt")
    for x, panel, title in zip((106, 998), pair, ("Glassloom  /  Metal", "SwiftUI  /  macOS")):
        text(im, (x, 405), title, 42, fg)
        place_panel(im, (x, 485), 816, panel)
    after = scores["after"]
    text(im, (106, 857), f'Interior error   {after["interior"]:.2f}', 43, fg)
    text(im, (998, 857), f'Rim before / after   {scores["before"]["rim"]:.2f} → {after["rim"]:.2f}', 40, fg)
    text(im, (106, 962), "Mean absolute RGB error on this chart, out of 255. Lower is closer to SwiftUI.", 34, secondary)
    return im


@lru_cache(None)
def detail(material):
    # Magnify the same crossing in each image, with a travelling boundary between them.
    pair, _ = comparison("light", material)
    return [panel.crop((104, 1, 440, 190)).resize((W, H), Image.Resampling.LANCZOS) for panel in pair]


def compare(t, material):
    sheet = matched("light", material)
    if t < 3.55:
        return sheet
    left, right = detail(material)
    x = round(W * (0.14 + 0.72 * ease((t - 3.55) / 2.35)))
    im = right.copy()
    im.paste(left.crop((0, 0, x, H)))
    draw = ImageDraw.Draw(im)
    draw.line((x, 0, x, H), fill=WHITE, width=4)
    for x0, label in ((0, "Glassloom"), (W - 266, "SwiftUI")):
        draw.rectangle((x0, 936, x0 + 266, 1024), fill=INK)
        text(im, (x0 + 133, 980), label, 36, WHITE, anchor="mm")
    if t < 3.84:
        return Image.blend(sheet, im, ease((t - 3.55) / 0.29))
    return im


@lru_cache(None)
def atlas():
    return capture(REGULAR / "charts/dark/gpui-strength.webp")


@lru_cache(None)
def strength(index):
    x, y = tile_position(index, 800, 442)
    panel = atlas().crop((x, y, x + 800, y + 442))
    im = Image.new("RGB", (W, H), INK)
    text(im, (100, 114), "GLASS STRENGTH    /    METAL", 30, MUTED, "mono")
    text(im, (90, 224), "One surface.", 96, WHITE, "serif")
    text(im, (100, 410), f"{STRENGTHS[index]}%", 144, WHITE)
    for j in range(len(STRENGTHS)):
        top = 659 if j % 10 == 0 else 682
        ImageDraw.Draw(im).rectangle((103 + j * 31, top, 108 + j * 31, 713), fill=WHITE if j <= index else "#53726d")
    for j, (name, anchor) in enumerate((("Clear", "lt"), ("Regular", "mt"), ("Frosted", "rt"))):
        text(im, (103 + j * 310, 760), name, 33, WHITE, anchor=anchor)
    text(im, (100, 936), "21 captured settings  /  Dark Aqua", 32, MUTED)
    # The image is always a captured stop, including at the two endpoints.
    im.paste(crop(panel, (400, 221), 388, (1012, H)), (908, 0))
    return im


def sweep(t):
    u = ease((t - 0.55) / 1.76) + ease((t - 2.95) / 1.76)
    return strength(round(10 * u))


@lru_cache(None)
def platforms(desktop):
    im = Image.new("RGB", (W, H), PAPER if desktop else INK)
    fg, sub = (INK, "#375f5e") if desktop else (WHITE, MUTED)
    if desktop:
        a = comparison("light", "Regular")[0][0]
        b = capture(ROOT / "evidence/windows/warp/light/regular-hlsl.png")
        rows = [("macOS", "Metal", "SwiftUI reference on the same Mac", a),
                ("Windows", "D3D11  /  WARP capture", "Opt in to glass. Opaque by default.", b)]
    else:
        a = capture(ROOT / "evidence/linux/windows/wayland-chart.png").crop((214, 102, 486, 198))
        b = capture(ROOT / "evidence/web/glass/light-standard-backdrop-regular.png")
        rows = [("Linux", "wgpu  /  X11 + Wayland", "Wayland capture on software Vulkan", a),
                ("Web", "WebGPU  /  SwiftShader capture", "WebGL 2 and opaque fallbacks", b)]
    text(im, (106, 99), "DESKTOP   /   RUST + GPUI" if desktop else "EXPERIMENTAL   /   LINUX + WEB", 32, sub, "mono")
    for x, (name, backend, note, panel) in zip((106, 998), rows):
        text(im, (x - 6, 239), name, 110, fg, "serif")
        place_panel(im, (x, 435), 816, panel)
        text(im, (x, 810), backend, 43, fg)
        text(im, (x, 900), note, 36, sub)
    return im


def closing(t):
    im = Image.new("RGB", (W, H), PAPER)
    im.paste(crop(photo("coast.jpg"), (812 + 35 * ease(t / 4), 470), 720, (762, 912)), (1090, 83))
    text(im, (76, 222), "Glassloom", 151, INK)
    text(im, (81, 455), "Try the materials.", 70, INK, "serif")
    text(im, (81, 550), "Compare the glass.", 70, INK, "serif")
    text(im, (85, 865), "glassloom.cloakyard.com", 52, INK)
    return im


def frames():
    for i in range(CHAPTERS[1]["start"]):
        frame = opening(i / FPS)
        yield frame
    last = frame
    for i, plate in enumerate(decode(0, CHAPTERS[2]["start"] - CHAPTERS[1]["start"])):
        frame = demo(plate, i / FPS, last)
        yield frame
    shots = (
        lambda t: compare(t, "Clear"),
        lambda t: compare(t, "Regular"),
        sweep,
        lambda t: platforms(True),
        lambda t: platforms(False),
        closing,
    )
    for chapter, render in zip(CHAPTERS[2:], shots, strict=True):
        length = end_frame(chapter) - chapter["start"]
        last = frame
        for i in range(length):
            frame = render(i / FPS)
            yield Image.blend(last, frame, ease((i + 1) / 9)) if i < 9 else frame


def end_frame(chapter):
    index = CHAPTERS.index(chapter) + 1
    return CHAPTERS[index]["start"] if index < len(CHAPTERS) else TIMELINE["frames"]


def export_movie(destination):
    """Mux the finished site film with optional English text and chapter markers."""
    meta = [";FFMETADATA1", "title=Glassloom 0.2 · Liquid Glass for Rust"]
    for chapter in CHAPTERS:
        meta.extend([
            "[CHAPTER]", f"TIMEBASE=1/{FPS}", f'START={chapter["start"]}',
            f"END={end_frame(chapter)}", f'title={chapter["title"]}',
        ])
    subprocess.run([
        "ffmpeg", "-v", "error", "-n", "-i", DEST / "glassloom-0.2-preview.mp4",
        "-i", DEST / "glassloom-0.2.vtt", "-f", "ffmetadata", "-i", "pipe:0",
        "-map", "0:v", "-map", "0:a", "-map", "1:s", "-map_metadata", "2",
        "-map_chapters", "2", "-c", "copy", "-c:s", "mov_text",
        "-metadata:s:s:0", "language=eng", "-disposition:s:0", "0",
        "-movflags", "+faststart", destination,
    ], input="\n".join(meta) + "\n", text=True, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=Path, metavar="NEW.mp4",
                        help="add chapters and captions to the existing cut without re-encoding")
    args = parser.parse_args()
    if args.export:
        export_movie(args.export)
        return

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
            "-preset",
            "fast",
            "-g",
            str(FPS * 2),
            "-force_key_frames",
            ",".join(f"{frame / FPS:.6f}" for frame in CHAPTER_FRAMES),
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
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
            for i, frame in enumerate(frames()):
                if i == 36:
                    frame.save(tmp / "poster.webp", quality=90)
                encoder.stdin.write(frame.tobytes())
            assert i + 1 == DURATION * FPS
            encoder.stdin.close()
            if encoder.wait():
                raise RuntimeError("Film encoding failed")
        for theme in ("light", "dark"):
            matched(theme, "Regular").save(FILM / f"comparison-{theme}.webp", quality=96)
        (DEST / "glassloom-0.2-preview.mp4").write_bytes(output.read_bytes())
        (DEST / "glassloom-0.2-poster.webp").write_bytes(
            (tmp / "poster.webp").read_bytes()
        )


if __name__ == "__main__":
    main()
