#!/usr/bin/env python3
"""Render the 0.2 film from live shader output, desktop captures and Metal traces."""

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
from switch_recording import Recording

ROOT = Path(__file__).resolve().parents[1]
FILM = ROOT / "artwork/film"
DEST = ROOT / "site/public/media"

sys.path.insert(0, str(FILM))
from score import render as render_score
from transport import face, transport

W, H = 1920, 1080
TIMELINE = json.loads((FILM / "chapters.json").read_text())
FPS, CHAPTERS = TIMELINE["fps"], TIMELINE["chapters"]
DURATION = TIMELINE["frames"] / FPS
DEMO_START = CHAPTERS[1]["start"] / FPS
# Seek directly to a readable frame inside each chapter.
CHAPTER_FRAMES = sorted({c[k] for c in CHAPTERS for k in ("start", "still")})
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


NIGHT, LILAC, AQUA = "#090922", "#c3c4ef", "#70f4ee"


def label(im, xy, title, size, color="white", bold=False, anchor="lt"):
    ImageDraw.Draw(im).text(xy, title, font=face(size, bold), fill=color, anchor=anchor)


@lru_cache(None)
def top_shade():
    a = np.maximum(0, 1 - np.arange(H) / 420)
    return Image.fromarray((192 * a).astype("uint8")[:, None]).resize((W, H))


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


def demo(plate, t):
    # Anchor the frame at the bottom right throughout the zoom so the buttons
    # never leave the image. The motion and the control pixels come from Metal.
    push = ease((t - 1.72) / 1.03) * (1 - ease((t - 5.48) / 1.04))
    width = 1792 - 696 * push
    im = crop(plate, (1796 - width / 2, 1076 - width * 9 / 32), width, (W, H))
    im.paste(NIGHT, (0, 0, W, H), top_shade())
    label(im, (80, 68), "Fieldwork", 77, bold=True)
    label(im, (82, 173), "GlassSlider  +  GlassButton", 44)
    label(im, (1840, 83), "macOS   /   Metal", 42, anchor="rt")
    return im


@lru_cache(None)
def switch(app):
    folder = ROOT / "evidence/interaction/switch/light" / app
    events = json.loads((folder / "timeline.json").read_text())["events"]
    return Recording(folder, "light", [e["name"] for e in events])


def lift(t):
    im = Image.new("RGB", (W, H), NIGHT)
    label(im, (94, 85), "GlassSwitch", 91, bold=True)
    label(im, (1826, 110), "macOS   /   ½ speed", 44, LILAC, anchor="rt")
    for x, app, title in ((94, "gpui", "Glassloom"), (992, "swiftui", "SwiftUI")):
        label(im, (x, 266), title, 49)
        frame = switch(app).at("press-again", t * 500 - 190)
        place_panel(im, (x, 353), 834, Image.fromarray(frame))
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


def compare(t, material):
    pair, scores = comparison("light", material)
    im = Image.new("RGB", (W, H), NIGHT)
    label(im, (88, 76), material, 95, bold=True)
    label(im, (1832, 100), "macOS   /   2×", 45, LILAC, anchor="rt")
    # Both frames use the identical source rectangle and a hard wipe.
    x = round(544 * (.17 + .66 * ease(t / 2.5)))
    if material == "Regular":
        x = 544 - x
    panel = pair[1].copy()
    panel.paste(pair[0].crop((0, 0, x, 192)))
    place_panel(im, (89, 230), 1742, panel)
    boundary = 89 + round(x * 1742 / 544)
    draw = ImageDraw.Draw(im)
    draw.line((boundary, 211, boundary, 864), fill="white", width=5)
    draw.ellipse((boundary-11, 849, boundary+11, 871), fill="white")
    label(im, (89, 911), "Glassloom", 53, bold=True)
    label(im, (1831, 911), "SwiftUI", 53, bold=True, anchor="rt")
    label(im, (960, 920), f'Interior error   {scores["after"]["interior"]:.2f} / 255', 44, LILAC, anchor="mt")
    return im


@lru_cache(None)
def atlas():
    return capture(REGULAR / "charts/dark/gpui-strength.webp")


@lru_cache(None)
def strength(index):
    x, y = tile_position(index, 800, 442)
    panel = atlas().crop((x, y, x + 800, y + 442))
    im = crop(panel, (400, 221), 784, (W, H))
    im.paste(NIGHT, (0, 0, W, H), top_shade())
    label(im, (80, 80), "Glass strength", 74, bold=True)
    label(im, (1840, 70), f"{STRENGTHS[index]}%", 95, bold=True, anchor="rt")
    # An editorial scale outside the measured capsule.
    draw = ImageDraw.Draw(im)
    draw.rounded_rectangle((88, 844, 1832, 1007), 56, fill=NIGHT)
    for j in range(len(STRENGTHS)):
        x = 244 + j * 71.6
        draw.rounded_rectangle((x - 5, 881, x + 5, 915), 5, fill=AQUA if j <= index else "#534f80")
    for j, name in enumerate(("Clear", "Regular", "Frosted")):
        label(im, (244 + j * 716, 943), name, 39, anchor="mt")
    return im


def sweep(t):
    u = ease((t - .2) / 1.45) + ease((t - 2.1) / 1.45)
    return strength(round(10 * u))


@lru_cache(None)
def measurements():
    report = json.loads((ROOT / "evidence/performance/metal/results.json").read_text())
    runs = {r["mode"]: r for r in report["runs"] if r["width"] == 3840 and r["height"] == 2160
            and r["target_hz"] == 120 and r["controls"] == 24}
    return report["conditions"]["gpu"], runs["independent"], runs["shared"]


def performance(t):
    gpu, separate, shared = measurements()
    a, b = separate["gpu_p95_ms"], shared["gpu_p95_ms"]
    im = Image.new("RGB", (W, H), NIGHT)
    draw = ImageDraw.Draw(im)
    label(im, (94, 80), "24 buttons", 99, bold=True)
    label(im, (1826, 113), f"{gpu}   /   Metal", 46, LILAC, anchor="rt")
    # Layout diagram, not a recording of the benchmark. Connect the members
    # of each toolbar, without changing the positions of the 24 touch targets.
    u = ease((t - 1.35) / 1.18)
    for j in range(3):
        y = 368 + 159 * j
        for k in range(8):
            x = 147 + 104 * k
            if k < 7 and u:
                draw.rectangle((x, y-round(31*u), x+104, y+round(31*u)), fill="#6359f8")
            draw.ellipse((x-45, y-45, x+45, y+45), fill="#6359f8")
            draw.ellipse((x-10, y-10, x+10, y+10), fill="white")
    label(im, (1011, 326), "Individual surfaces", 45)
    label(im, (1826, 326), f"{a:.2f} ms", 48, bold=True, anchor="rt")
    label(im, (1011, 520), "Three shared rows", 45)
    label(im, (1826, 520), f"{b:.2f} ms", 48, AQUA, True, "rt")
    for top, ratio, color in ((408, 1, "#a7a5ff"), (602, b / a, AQUA)):
        draw.rounded_rectangle((1011, top, 1826, top+34), 17, fill="#262447")
        width = round(815 * ratio * ease((t - (.2 if ratio == 1 else 1.9)) / .76))
        if width:
            draw.rounded_rectangle((1011, top, 1011+width, top+34), 17, fill=color)
    reduction = round(100 * (1 - b / a))
    headline = "GPU time at p95" if t < 2.6 else f"{reduction}% less GPU time at p95"
    label(im, (94, 817), headline, 76, AQUA, bold=True)
    qualifier = "4K drawable   /   120 Hz requested   /   One run per layout"
    if t >= 4.8:
        qualifier = (f'Update to screen at p95     {separate["latency_p95_ms"]:.2f} ms'
                     f'   →   {shared["latency_p95_ms"]:.2f} ms')
    label(im, (98, 944), qualifier, 42, LILAC)
    return im


@lru_cache(None)
def lightbox(platform, state):
    im = capture(ROOT / "evidence/interaction/lightbox" / platform / f"{state}.png")
    if platform == "mac":
        im = im.crop((0, 32, 680, 488))
    return im.resize((804, 539), Image.Resampling.LANCZOS)


def platforms(plates, desktop, t):
    im = Image.new("RGB", (W, H), NIGHT)
    # Cut between the actual capture panel, sketch and imported photo.
    state = "panel" if t < 1 else "sketch" if t < 2 else "photo"
    if desktop:
        rows = [("macOS", "Metal", "Lightbox   /   Reduced transparency", lightbox("mac", state)),
                ("Windows", "D3D11 opt-in", "Lightbox   /   Opaque by default", lightbox("windows", state))]
    else:
        with Image.open(plates / f"{round(t * FPS)}.jpg") as src:
            media = src.resize((804, 452), Image.Resampling.LANCZOS)
        rows = [("Linux", "wgpu   /   X11 + Wayland", "Lightbox   /   Software Vulkan", lightbox("linux/wayland/2", state)),
                ("Web", "WebGPU   /   SwiftShader", "WebGL 2 and opaque fallbacks", media)]
    label(im, (96, 72), "RUST   /   GPUI" if desktop else "EXPERIMENTAL   /   DESKTOP + BROWSER", 36, AQUA, True)
    for x, (name, backend, note, panel) in zip((96, 1020), rows):
        label(im, (x-6, 150), name, 93, bold=True)
        im.paste(panel, (x, 282 + (539 - panel.height) // 2))
        label(im, (x, 870), backend, 49)
        label(im, (x, 950), note, 38, LILAC)
    return im


def frames(plates):
    # Match cuts on the beat. The opening and final shots both use the
    # Web renderer. Native controls are captured independently on macOS.
    shots = (
        lambda t: transport(plates, round(t * FPS)),
        None,
        lift,
        lambda t: compare(t, "Clear"),
        lambda t: compare(t, "Regular"),
        sweep,
        performance,
        lambda t: platforms(plates, True, t),
        lambda t: platforms(plates, False, t),
        lambda t: transport(plates, 120 - round(t * FPS / 2), end=True),
    )
    for chapter, render in zip(CHAPTERS, shots, strict=True):
        length = end_frame(chapter) - chapter["start"]
        if render is None:
            for i, plate in enumerate(decode(0, length)):
                yield demo(plate, i / FPS)
        else:
            for i in range(length):
                yield render(i / FPS)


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
    parser.add_argument("--vertical", type=Path, metavar="NEW.mp4", help="render the 18-second mobile cut only")
    parser.add_argument("--export", type=Path, metavar="NEW.mp4",
                        help="add chapters and captions to the existing cut without re-encoding")
    parser.add_argument("--plates", type=Path, help="use a previously rendered WebGPU sequence")
    args = parser.parse_args()
    if args.export and args.vertical:
        parser.error("Choose either --export or --vertical")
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
        plates = args.plates or tmp / "transport"
        if not args.plates:
            subprocess.run(["node", ROOT / "site/scripts/render-glass-plates.mjs", plates], check=True)
        render_score(tmp / "score.wav", DURATION, actions)
        if args.vertical:
            from portrait import render
            render(args.vertical, plates, tmp / "score.wav", FPS, decode, switch, measurements)
            return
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
            for i, frame in enumerate(frames(plates)):
                if i == CHAPTERS[0]["still"]:
                    frame.save(tmp / "poster.webp", quality=94)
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
