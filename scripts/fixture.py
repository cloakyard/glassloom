"""Locate the specimen in a captured window independently of its titlebar layout."""
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def contrast(tone, ink):
    def luminance(gray):
        v = gray/255
        return v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4
    a, b = luminance(tone), luminance(ink)
    return (max(a, b)+.05)/(min(a, b)+.05)


def center_y(bare, glass):
    h, w = bare.shape[:2]
    scale = w / 700
    start = round(h - 260 * scale)
    stop = round(h - 168 * scale)
    strip = np.s_[start:stop, round(300 * scale):round(400 * scale), :3]
    changed = np.abs(glass[strip].astype(float) - bare[strip].astype(float)).max(axis=2) > 6
    rows = np.flatnonzero(changed.mean(axis=1) > .35)
    if len(rows) < 65 * scale:
        raise ValueError("could not locate the 76 pt glass specimen")
    return start + (int(rows[0]) + int(rows[-1]) + 1) / 2


def read_rgb(directory, name):
    with Image.open(directory / f"{name}.png") as image:
        return np.asarray(image.convert("RGB"), dtype=np.int16)


def capsule_geometry(bare, center, *, scale=None):
    """Point coordinates and signed distance for a centered 248 × 76 pt lens."""
    height, width = bare.shape[:2]
    if scale is None:
        scale = width / 700
    y, x = np.indices((height, width)) + .5
    dx, dy = (x - width / 2) / scale, (y - center) / scale
    distance = np.hypot(np.maximum(abs(dx) - 86, 0), dy) - 38
    return dx, dy, distance


def capsule_masks(bare, center, *, scale=None, shoulders=False):
    """Grade the 248 × 76 pt lens in a 700 pt window or a centered crop."""
    dx, dy, distance = capsule_geometry(bare, center, scale=scale)
    masks = {
        "interior": (distance < -2) & ((abs(dx) > 53) | (abs(dy) > 12)),
        "rim": (distance <= 0) & (distance >= -2),
    }
    if shoulders:
        # Half a radius either side of the straight-to-arc tangent.
        masks["shoulders"] = masks["rim"] & (abs(abs(dx) - 86) <= 19)
    return distance <= 0, masks


def check_regular_capsule(scores, *, steps, dark):
    """Independent 2× limits for active Regular glass at standard contrast."""
    # The shifted chart exposes the light crest even when the whole rim
    # barely changes. The previous crest scored at least 12.28 on that join.
    limits = (6, 8.5, 10.5) if dark else (6, 9.1, 12.2)
    if steps:
        limits = (5, 7.6, 9.9)
    for region, limit in zip(("interior", "rim", "shoulders"), limits, strict=True):
        assert scores[region] < limit, (dark, steps, region, scores, limit)


def check_contrast_capsule(scores, style, *, steps):
    """Independent 2× limits for active Increase Contrast glass against SwiftUI."""
    limits = {"clear": (1.5, 3.5, 5) if steps else (2.5, 4.5, 9),
              "regular": (4, 6, 8) if steps else (4, 7, 10)}
    for region, limit in zip(("interior", "rim", "shoulders"), limits[style], strict=True):
        assert scores[region] < limit, (style, steps, region, scores, limit)


def transect_offset(actual, reference, cy, scale, *, increased_contrast=False):
    """Median displacement of the orange stripe in points, on full windows or centered crops."""
    cx = actual.shape[1] / 2
    span = slice(round(cx - 124 * scale), round(cx + 124 * scale))
    gain = .41967 if increased_contrast else 1.

    def stripe(frame, row):
        r, g, b = frame[row, span, :3].astype(float).T
        hits = np.flatnonzero((r - g > 12 * gain) & (r - b > 32 * gain))
        if hits.size <= 4:
            raise ValueError(f"Missing chart transect at row {row}")
        return hits.mean()

    rows = [round(cy + side * (38 - inset) * scale) for inset in range(2, 13) for side in (-1, 1)]
    return float(np.median([abs(stripe(actual, row) - stripe(reference, row)) / scale for row in rows]))


STRENGTHS = range(0, 101, 5)
ATLAS_COLUMNS = 7


def strength_crop(width, cy):
    """The 400 × 221 pt showcase view centered on the native capsule."""
    scale = width / 700
    return tuple(round(v) for v in (
        width / 2 - 200 * scale, cy - 110.5 * scale,
        width / 2 + 200 * scale, cy + 110.5 * scale,
    ))


def tile_position(index, width, height):
    return (index % ATLAS_COLUMNS * width, index // ATLAS_COLUMNS * height)


def preset_sheet(columns, cy, destination):
    """Compare matched capsule crops. Each column supplies a label and three preset paths."""
    sheet = Image.new("RGB", (88 + 240 * len(columns), 318), "#fafbfc")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=15)
    for col, (title, paths) in enumerate(columns):
        draw.text((91 + 240*col, 8), title, fill="#202329", font=font)
        for row, (preset, path) in enumerate(zip(("Clear", "Regular", "Frosted"), paths, strict=True)):
            with Image.open(path) as img:
                # Native window coordinates in points, converted to capture pixels.
                scale = img.width / 700
                box = (round(220 * scale), round(cy - 46 * scale), round(480 * scale), round(cy + 46 * scale))
                crop = img.crop(box).convert("RGB")
                sheet.paste(crop.resize((232, 82), Image.Resampling.LANCZOS), (88 + 240*col, 34 + row*94))
                profile = img.info.get("icc_profile")
            if col == 0:
                draw.text((8, 65 + row*94), preset, fill="#202329", font=font)
    sheet.save(destination, icc_profile=profile)
