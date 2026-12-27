#!/usr/bin/env python3
"""Extract and remeasure the native-resolution SwiftUI label samples."""
import argparse
import csv
import io
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/interaction/luminance/apple"
FIELDS = runpy.run_path(str(Path(__file__).with_name("check-apple-luminance.py")))["FIELDS"]
COLUMNS = [(theme, material) for theme in ("light", "dark") for material in ("clear", "regular")]
# (model, OS, scale). Earlier iOS is a separate compatibility observation.
DEVICES = {"phone": ("iPhone-17", "27.3", 3), "pad": ("iPad-A16", "27.3", 2),
           "compatibility": ("iPhone-17", "26.2", 3)}
W, H = 60, 24
BAND = 1 + 5 * H


def atlas(device, folder):
    model, version, scale = DEVICES[device]
    strips = []
    for field in FIELDS:
        samples = []
        for theme in ("light", "dark"):
            stem = folder / f"{theme}-{field}"
            state = json.loads(stem.with_suffix(".json").read_text())
            if (state["model"], state["theme"], state["backdrop"]) != (model, theme, field) or \
                    not state["os"].startswith(f"Version {version} (") or \
                    any(state[k] for k in ("reduceMotion", "reduceTransparency", "contrast")):
                raise ValueError(state)
            with Image.open(stem.with_suffix(".png")) as image:
                if "srgb" not in image.info or image.width != scale * state["width"]:
                    raise ValueError(f"Unexpected color space or scale in {stem}")
                for offset in (-96, 96):
                    x, y = state["x"] + offset - W // 2, state["y"]
                    # Original backdrop, then empty glass and four foregrounds.
                    lines = [(y - 250, 1)] + [(y + i * 96 - H // 2, H) for i in range(-2, 3)]
                    parts = [image.crop((x * scale, top * scale, (x + W) * scale,
                                         (top + height) * scale)).convert("RGB") for top, height in lines]
                    samples.append(np.vstack(parts))
        strips.append(np.hstack(samples))
    return Image.fromarray(np.vstack(strips))


def contrast(a, b):
    def luminance(color):
        v = color / 255.
        rgb = np.where(v <= .04045, v / 12.92, ((v + .055) / 1.055) ** 2.4)
        return rgb @ [.2126, .7152, .0722]
    low, high = sorted((luminance(a), luminance(b)))
    return f"{(high + .05) / (low + .05):.3f}"


def measure(device, image):
    scale = DEVICES[device][2]
    w, h = W * scale, BAND * scale
    if image.size != (len(COLUMNS) * w, len(FIELDS) * h) or image.mode != "RGB":
        raise ValueError("Unexpected sample grid")
    grid = np.asarray(image)
    result = io.StringIO()
    writer = csv.writer(result, lineterminator="\n")
    writer.writerow(["field", "theme", "glass", "side", "pixels", "plate", "automatic", "primary",
                     "white", "black", "automaticContrast", "primaryContrast", "whiteContrast", "blackContrast"])
    for row, field in enumerate(FIELDS):
        halves = field.split("-")
        for col, (theme, material) in enumerate(COLUMNS):
            cell = grid[row*h:(row+1)*h, col*w:(col+1)*w]
            rows = cell[scale:].reshape(5, H * scale, w, 3)
            # Compare the blank control with the same x-coordinates outside
            # the label. A changed material or displaced row invalidates it.
            edge = np.abs(np.arange(w) + .5 - w / 2) >= 25 * scale
            shoulders = rows[:, :, edge].astype(int)
            if np.max(np.abs(shoulders[1:] - shoulders[0])) > 2:
                raise ValueError(f"Background mismatch at {field} {theme} {material}")
            # Require both renderings to have nearly opaque glyph interiors.
            # This excludes edge antialiasing, shadows and the surrounding plate.
            ink = (rows[3].min(axis=2) >= 248) & (rows[4].max(axis=2) <= 7)
            sides = ("left", "right") if len(halves) == 2 else ("full",)
            for i, side in enumerate(sides):
                region = slice(i*w//len(sides), (i+1)*w//len(sides))
                bg = np.frombuffer(bytes.fromhex(halves[i]), dtype=np.uint8)
                if np.max(np.abs(cell[:scale, region].astype(int) - bg)) > 1:
                    raise ValueError(f"Backdrop mismatch at {field} {theme} {material} {side}")
                pixels = rows[:, :, region][:, ink[:, region]]
                if pixels.shape[1] < 25 * scale**2:
                    raise ValueError(f"No aligned glyphs at {field} {theme} {material} {side}")
                colors = np.rint(np.median(pixels, axis=1)).astype(np.uint8)
                writer.writerow([field, theme, material, side, pixels.shape[1],
                                 *(c.tobytes().hex().upper() for c in colors),
                                 *(contrast(colors[0], ink_color) for ink_color in colors[1:])])
    return result.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", choices=DEVICES)
    parser.add_argument("--source", type=Path)
    args = parser.parse_args()
    if bool(args.record) != bool(args.source):
        parser.error("Use --record and --source together")
    for name in [args.record] if args.record else DEVICES:
        samples, csv_file = ARCHIVE / (name + ".webp"), ARCHIVE / (name + ".csv")
        if args.record:
            image = atlas(name, args.source)
            report = measure(name, image)
            image.save(samples, lossless=True, quality=100, method=5)
            with Image.open(samples) as encoded:
                if image.tobytes() != encoded.tobytes():
                    raise ValueError("Sample pixels changed on export")
            csv_file.write_text(report)
        with Image.open(samples) as image:
            report = measure(name, image)
        if csv_file.read_text() != report:
            raise ValueError(f"Stale measurements in {csv_file}")
        print(name, len(report.splitlines()) - 1, "foreground and plate samples matched")


if __name__ == "__main__":
    main()
