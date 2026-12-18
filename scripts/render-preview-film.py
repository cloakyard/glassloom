#!/usr/bin/env python3
"""Render the 0.2 film from the Orbit animation and registered macOS captures."""

import argparse
import json
import subprocess
import sys
import tempfile
from functools import lru_cache
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageCms, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FILM = ROOT / "artwork/film"
DEST = ROOT / "site/public/media"

sys.path.insert(0, str(FILM))
from score import render as render_score

W, H = 1920, 1080
TIMELINE = json.loads((FILM / "chapters.json").read_text())
FPS, CHAPTERS = TIMELINE["fps"], TIMELINE["chapters"]
DURATION = TIMELINE["frames"] / FPS
# Seek directly to a readable frame inside each chapter.
CHAPTER_FRAMES = sorted({c[k] for c in CHAPTERS for k in ("start", "still")})
REGULAR = ROOT / "evidence/interaction/scroll-glass/regular-rim"
PAPER, INK, WHITE, MUTED = "#f4f1e8", "#122c2c", "#fffaf0", "#bbd4cb"


@lru_cache(None)
def font(size, face):
    paths = {
        "bold": ("/System/Library/Fonts/HelveticaNeue.ttc", 1, "DejaVuSans-Bold.ttf"),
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


NIGHT, LILAC = "#090922", "#c3c4ef"


def label(im, xy, title, size, color="white", bold=False, anchor="lt"):
    ImageDraw.Draw(im).text(xy, title, font=font(size, "bold" if bold else "sans"), fill=color, anchor=anchor)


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
            return ImageCms.profileToProfile(
                rgb, ImageCms.getOpenProfile(BytesIO(profile)), ImageCms.createProfile("sRGB")
            )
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
    text(im, (106, 857), f"Interior error   {after['interior']:.2f}", 43, fg)
    text(im, (998, 857), f"Rim before / after   {scores['before']['rim']:.2f} → {after['rim']:.2f}", 40, fg)
    text(
        im,
        (106, 962),
        "Mean absolute RGB error on this chart, out of 255. Lower is closer to SwiftUI.",
        34,
        secondary,
    )
    return im


def compare(t, material):
    pair, scores = comparison("light", material)
    im = Image.new("RGB", (W, H), NIGHT)
    label(im, (88, 76), material, 95, bold=True)
    label(im, (1832, 100), "macOS   /   2×", 45, LILAC, anchor="rt")
    # Both frames use the identical source rectangle and a hard wipe.
    x = round(544 * (0.17 + 0.66 * ease(t / 2.0)))
    if material == "Regular":
        x = 544 - x
    panel = pair[1].copy()
    panel.paste(pair[0].crop((0, 0, x, 192)))
    place_panel(im, (89, 230), 1742, panel)
    boundary = 89 + round(x * 1742 / 544)
    draw = ImageDraw.Draw(im)
    draw.line((boundary, 211, boundary, 864), fill="white", width=5)
    draw.ellipse((boundary - 11, 849, boundary + 11, 871), fill="white")
    label(im, (89, 911), "Glassloom", 53, bold=True)
    label(im, (1831, 911), "SwiftUI", 53, bold=True, anchor="rt")
    label(im, (960, 920), f"Interior error   {scores['after']['interior']:.2f} / 255", 44, LILAC, anchor="mt")
    return im


def frames(plates):
    if not plates:
        from horizon import Stage
        from player import frame

        stage = Stage()
    for i in range(TIMELINE["frames"]):
        time = i / FPS
        if 30 <= time < 34:
            yield compare(time % 2, "Clear" if time < 32 else "Regular")
        elif plates:
            with Image.open(plates / f"{i:04d}.jpg") as image:
                if image.size != (W, H):
                    raise ValueError(f"Wrong dimensions on frame {i}")
                yield image.convert("RGB")
        else:
            yield frame(stage, time).convert("RGB")


def end_frame(chapter):
    index = CHAPTERS.index(chapter) + 1
    return CHAPTERS[index]["start"] if index < len(CHAPTERS) else TIMELINE["frames"]


def export_movie(destination):
    """Mux the finished site film with optional English text and chapter markers."""
    meta = [";FFMETADATA1", "title=Glassloom 0.2 · Liquid Glass for Rust"]
    for chapter in CHAPTERS:
        meta.extend(
            [
                "[CHAPTER]",
                f"TIMEBASE=1/{FPS}",
                f"START={chapter['start']}",
                f"END={end_frame(chapter)}",
                f"title={chapter['title']}",
            ]
        )
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-n",
            "-i",
            DEST / "glassloom-0.2-preview.mp4",
            "-i",
            DEST / "glassloom-0.2.vtt",
            "-f",
            "ffmetadata",
            "-i",
            "pipe:0",
            "-map",
            "0:v",
            "-map",
            "0:a",
            "-map",
            "1:s",
            "-map_metadata",
            "2",
            "-map_chapters",
            "2",
            "-c",
            "copy",
            "-c:s",
            "mov_text",
            "-metadata:s:s:0",
            "language=eng",
            "-disposition:s:0",
            "0",
            "-movflags",
            "+faststart",
            destination,
        ],
        input="\n".join(meta) + "\n",
        text=True,
        check=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vertical", type=Path, metavar="NEW.mp4", help="render the 18-second mobile cut only")
    parser.add_argument(
        "--export",
        type=Path,
        metavar="NEW.mp4",
        help="add chapters and captions to the existing cut without re-encoding",
    )
    parser.add_argument("--plates", type=Path, help="read pre-rendered Orbit frames (0000.jpg, 0001.jpg, ...)")
    args = parser.parse_args()
    if args.plates and (args.export or args.vertical):
        parser.error("--plates is for the landscape encode only")
    if args.export and args.vertical:
        parser.error("Choose either --export or --vertical")
    if args.export:
        export_movie(args.export)
        return

    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        render_score(tmp / "score.wav", DURATION)
        if args.vertical:
            from portrait import render

            render(args.vertical, tmp / "score.wav", FPS)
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
            "17",
            # Leave room for audio under the 25 MiB static asset limit.
            "-maxrate",
            "3990k",
            "-bufsize",
            "6900k",
            "-threads",
            "4",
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
            for i, frame in enumerate(frames(args.plates)):
                if i == CHAPTERS[1]["still"]:
                    frame.save(tmp / "poster.webp", quality=94)
                encoder.stdin.write(frame.tobytes())
            assert i + 1 == DURATION * FPS
            encoder.stdin.close()
            if encoder.wait():
                raise RuntimeError("Film encoding failed")
        for theme in ("light", "dark"):
            matched(theme, "Regular").save(FILM / f"comparison-{theme}.webp", quality=96)
        (DEST / "glassloom-0.2-preview.mp4").write_bytes(output.read_bytes())
        (DEST / "glassloom-0.2-poster.webp").write_bytes((tmp / "poster.webp").read_bytes())


if __name__ == "__main__":
    main()
