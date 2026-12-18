"""Orbit. Scripted music player for the Glassloom launch film, drawn at 30 fps."""

from functools import lru_cache
from math import cos, pi, sin
from pathlib import Path

import numpy as np
from horizon import H, W, lens, transport
from PIL import Image, ImageDraw, ImageFilter, ImageFont

WHITE = "#ffffff"
PALE = "#e8e7fc"
TRACKS = (
    ("Afterglow", "June Vale", 228),
    ("Blue Hour", "June Vale", 206),
    ("Murmuration", "The Quiet Sea", 243),
    ("Palisades", "Sola", 208),
    ("In Bloom", "June Vale", 192),
    ("Luna", "The Quiet Sea", 220),
)


def ease(t):
    t = min(1, max(0, t))
    return t * t * (3 - 2 * t)


def fmt(seconds):
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


@lru_cache(None)
def font(size, face="sans"):
    name = {"sans": "Sans-Regular", "bold": "Sans-Bold", "italic": "Serif-Italic"}[face]
    try:
        return ImageFont.truetype(f"Liberation{name}.ttf", size)
    except OSError:
        if face == "italic":
            return ImageFont.truetype("/System/Library/Fonts/Supplemental/Georgia Italic.ttf", size)
        return ImageFont.truetype("/System/Library/Fonts/HelveticaNeue.ttc", size, index=int(face == "bold"))


def text(im, x, y, title, size, face="sans", color=WHITE, anchor="lm", shadow=True):
    d = ImageDraw.Draw(im)
    face = font(size, face)
    if shadow:
        d.text((round(x), round(y + 2)), title, font=face, fill="#17132c", anchor=anchor)
    d.text((round(x), round(y)), title, font=face, fill=color, anchor=anchor)


def put(im, pic, x, y):
    im.alpha_composite(pic, (round(x - pic.width / 2), round(y - pic.height / 2)))


@lru_cache(96)
def glyph(name, size, fill):
    u = 4
    side = size * u
    icon = Image.new("RGBA", (side, side))
    d = ImageDraw.Draw(icon)
    k = side / 100

    def coords(points):
        return [round(v * k) for v in points]

    def bar(points, r=4):
        d.rounded_rectangle(coords(points), round(r * k), fill)

    def wedge(x, w, h):
        pts = coords([x, 50 - h, x + w, 50, x, 50 + h, x, 50 - h])
        d.polygon(pts, fill)
        d.line(pts, fill, round(k * 8), joint="curve")
        for i, j in zip(pts[::2], pts[1::2]):
            d.ellipse((i - 4 * k, j - 4 * k, i + 4 * k, j + 4 * k), fill)

    if name == "pause":
        for i in (20, 59):
            bar([i, 10, i + 21, 90], 5)
    elif name == "play":
        wedge(26, 60, 37)
    elif name in ("next", "prev"):
        wedge(10, 37, 29)
        wedge(50, 37, 29)
        if name == "prev":
            icon = icon.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    elif name == "speaker":
        d.polygon(coords([5, 38, 20, 38, 43, 17, 43, 83, 20, 62, 5, 62]), fill)
        for r in (24, 41):
            d.arc(coords([48 - r, 50 - r, 48 + r, 50 + r]), -48, 48, fill, round(6 * k))
    elif name == "queue":
        for y in (21, 50, 79):
            bar([31, y - 4, 95, y + 4])
            d.ellipse(coords([6, y - 6, 18, y + 6]), fill)
    elif name == "mix":
        for x, y in ((19, 34), (50, 66), (81, 47)):
            bar([x - 3, 8, x + 3, 92], 3)
            d.ellipse(coords([x - 10, y - 10, x + 10, y + 10]), fill)
    elif name == "close":
        for i in (0, 1):
            d.line(coords([20, 20 + 60 * i, 80, 80 - 60 * i]), fill, round(k * 8))
    elif name in ("heart", "like"):
        a = np.linspace(0, 2 * pi, 120)
        x = 50 + 2.7 * 16 * np.sin(a) ** 3
        y = 45 - 2.7 * (13 * np.cos(a) - 5 * np.cos(2 * a) - 2 * np.cos(3 * a) - np.cos(4 * a))
        pts = coords([v for p in zip(x, y) for v in p])
        if name == "like":
            d.polygon(pts, fill)
        d.line(pts, fill, round(k * 6), joint="curve")
    else:
        raise ValueError(name)
    small = icon.resize((size, size), Image.Resampling.LANCZOS)
    with_shadow = Image.new("RGBA", (size + 24, size + 24))
    mask = Image.new("L", with_shadow.size)
    mask.paste(small.getchannel("A"), (12, 15))
    with_shadow.paste((9, 3, 31, 180), (0, 0, *mask.size), mask.filter(ImageFilter.GaussianBlur(4)))
    with_shadow.alpha_composite(small, (12, 12))
    return with_shadow


def icon(im, x, y, name, size, color=WHITE):
    put(im, glyph(name, round(size), color), x, y)


def bars(im, x, y, t, height=38, count=5, color=WHITE):
    d = ImageDraw.Draw(im)
    for i in range(count):
        h = height * (0.2 + 0.8 * abs(sin(t * 6.283 + i * 0.72) * cos(2 * t + i * 0.31)) ** 0.7)
        cx = x + (i - (count - 1) / 2) * height * 0.217
        d.rounded_rectangle(
            (cx - height * 0.068, y - h * 0.5, cx + height * 0.068, y + h * 0.5), height * 0.067, color
        )


# Use the same art on the jacket, spinning label and queue thumbnail.
@lru_cache(None)
def sleeve(index):
    if index < 2:
        path = Path(__file__).with_name(("afterglow.png", "blue-hour.png")[index])
        with Image.open(path) as art:
            cover = art.convert("RGBA")
    else:
        cover = foil(index)
    mask = Image.new("L", cover.size)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, cover.width - 1, cover.height - 1), round(cover.width * 0.043), 255
    )
    cover.putalpha(mask)
    return cover


def foil(index):
    palettes = (
        ("0c2041", "036b75", "32ad8a", "97ebcb", "edffda"),
        ("24052a", "9226a6", "ed4b89", "ff898b", "ffeba3"),
        ("133329", "59923d", "e0ad55", "ffe9af", "ffffff"),
        ("160452", "44269b", "ae62dd", "d9a5ee", "fffafa"),
    )
    colors = np.array([list(bytes.fromhex(c)) for c in palettes[index - 2]])
    y, x = np.mgrid[-1:1:800j, -1:1:800j].astype("f")
    x, y = x - 0.08, y - 0.04
    a = np.arctan2(y, x)
    r = np.hypot(x, y)
    phase = a * (3 + index % 3) + r * 7 + index * 0.68
    fold = np.sin(phase + 0.8 * np.sin(2 * a - r * 3)) * r * 0.16 + r
    v = np.clip(0.15 + fold * 0.51 + 0.3 * np.cos(8 * fold - 1) + 0.16 * np.sin(phase) + 0.08 * np.sin(a), 0, 1)
    v = v * np.clip((1.37 - r) / 0.5, 0.14, 1.0) * np.clip((r - 0.10) * 3, 0, 1.0)
    rings = np.sin(244 * fold + 2 * np.cos(a * 8))
    v += 0.105 * np.maximum(rings, 0) ** 3 * np.clip(0.9 - r * 0.55, 0, 1)
    v += np.random.default_rng(index).normal(0, 0.014, r.shape)
    cover = Image.fromarray(
        np.stack([np.interp(v, np.arange(5) / 4, c) for c in colors.T], 2).astype("uint8")
    ).convert("RGBA")
    d = ImageDraw.Draw(cover)
    d.ellipse((345, 335, 518, 508), outline="#fff1ce", width=2)
    d.ellipse((385, 375, 478, 468), fill="#fff3d5")
    d.ellipse((274, 264, 589, 579), outline="#ffebd1", width=1)
    title, artist, _ = TRACKS[index]
    text(cover, 43, 95, title, 117 if len(title) < 10 else 99, "italic", shadow=False)
    text(cover, 49, 734, artist.upper(), 34, "bold", shadow=False)
    text(cover, 752, 734, f"V   /   0{index + 1}", 28, anchor="rm", shadow=False)
    return cover


@lru_cache(24)
def album(index, side):
    return sleeve(index).resize((side, side), Image.Resampling.LANCZOS)


@lru_cache(None)
def vinyl():
    y, x = np.mgrid[-1:1:768j, -1:1:768j]
    r = np.hypot(x, y)
    a = np.arctan2(y, x)
    glint = np.maximum(0, np.cos(2 * a - 1.5)) ** 6 + 0.6 * np.maximum(0, np.cos(2 * a + 1.7)) ** 8
    light = 0.07 + glint * (0.16 + 0.23 * np.sin(577 * r) ** 4) + 0.04 * np.sin(r * 811)
    light += 0.34 * np.exp(-(((r - 0.99) * 190) ** 2))
    mat = (light[:, :, None] * [207, 206, 227] + [0, 0, 12]).clip(0, 255).astype("uint8")
    record = Image.fromarray(mat).convert("RGBA")
    record.putalpha(Image.fromarray((np.clip((1 - r) * 360, 0, 1) * 255).astype("uint8")))
    return record


def record(im, index, cx, cy, side, t, extension):
    vx = cx + side * extension
    put(im, vinyl().resize((side, side), Image.Resampling.BILINEAR), vx, cy)
    size = round(side * 0.33)
    disc = album(index, 240).rotate(-200 * t, Image.Resampling.BICUBIC).resize((size, size))
    mask = Image.new("L", disc.size)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), 255)
    disc.putalpha(mask)
    put(im, disc, vx, cy)
    ImageDraw.Draw(im).ellipse((vx - 6, cy - 6, vx + 6, cy + 6), fill="#130c1d")
    put(im, album(index, side), cx, cy)


def controls(im, cx, cy, d, gap, t):
    tap = ease((t - 1.76) * 5) - ease((t - 2.0) * 4)
    for i, name in enumerate(("prev", "play" if t < 2 else "pause", "next")):
        size = d * (0.34 if i else 0.43 * (1 - 0.2 * tap))
        icon(im, cx + (i - 1) * (d + gap), cy, name, size)


def wave(im, cx, cy, width, h, value, t):
    d = ImageDraw.Draw(im)
    for i in range(115):
        x = cx + (i / 114 - 0.5) * width
        v = 0.1 + 0.86 * abs(sin(7 * i + 0.3) * cos(0.085 * i + 0.6)) ** 0.6
        v *= 0.91 + 0.09 * sin(i * 0.42 - t * 6.283)
        bar = h * v / 2
        a = width / 390
        d.rounded_rectangle((x - a, cy - bar, x + a, cy + bar), a, WHITE if i / 114 <= value else "#a396bd")


def queue(stage, im, t, amount):
    # The upper sheet reads the already composited player, including its ink.
    x = 2320 - 846 * amount
    y = 582
    im = stage.render(t, 0, [lens(x, y, 734, 823, 67, 0.37, 2.25, True, brightness=-0.105)], source=im)
    text(im, x - 301, 245, "Up Next", 62, "bold")
    icon(im, x + 291, 244, "close", 43)
    active = ease((t - 16.72) / 0.35)
    sy = 352 + active * 115
    im = stage.render(t, 0, [lens(x, sy, 662, 110, 32, 0.20, 1.5, True)], source=im)
    for i, (title, artist, length) in enumerate(TRACKS):
        cy = 353 + i * 115
        put(im, album(i, 83), x - 255, cy)
        text(im, x - 184, cy - 19, title, 35, "bold")
        text(im, x - 184, cy + 22, artist, 27, color=PALE)
        if i == round(active):
            bars(im, x + 254, cy, t, 44)
        else:
            text(im, x + 290, cy, fmt(length), 31, anchor="rm")
    return im


def glass_strength(t):
    # Hold the end stops for a beat on either side of each move.
    return ease((t - 5.05) / 3.15) - ease((t - 18.68) / 2.89)


def material_track(im, center, y, strength):
    text(im, center - 202, y, "Clear", 31, "bold", anchor="mm")
    text(im, center + 187, y, "Frosted", 31, "bold", anchor="mm")
    left, right = center - 125, center + 92
    knob = round(left + (right - left) * strength)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((left, y - 4, right, y + 4), 4, "#a39bad")
    d.rounded_rectangle((left, y - 4, knob + 4, y + 4), 4, WHITE)
    d.ellipse((knob - 16, y - 16, knob + 16, y + 16), WHITE)


def player(stage, t):
    reveal = ease((t - 3.15) / 1.8)
    opened = ease((t - 12.7) / 1.05) - ease((t - 17.62) / 1.10)
    shift = ease((t - 17.1) / 1.34)
    title, artist, total = TRACKS[int(shift > 0.5)]
    entry = 1 - reveal
    dismiss = round(1120 * ease(opened))
    cx = 960 + reveal * 405 + dismiss
    cy = 539 + reveal * 94
    dia = 128 + entry * 180 + 50 * (1 - ease(t / 1.42))
    gap = (
        9 + entry * (240 * (1 - ease(t / 1.6)) + 5) + 16 * ease((t - 2.45) / 0.5) * (1 - ease((t - 3.0) / 0.5))
    )
    x = 1365 + round(1600 * entry + dismiss)
    dx = round(520 * entry)
    slide = round(1040 * (1 - 2 * abs(shift - 0.5)))
    strength = glass_strength(t)
    lenses = [transport(cx, cy, dia, gap, strength, True)]
    if reveal > 0.33:
        lenses.extend(
            [
                lens(247, 110 - dx, 310, 84, 42, strength),
                lens(960, 110 - dx - dismiss, 564, 84, 42, 0.55),
                lens(1590, 110 - dx, 88, 88, 44),
                lens(1703, 110 - dx, 88, 88, 44),
                lens(1816, 110 - dx, 88, 88, 44),
                lens(x, 819, 879, 120, 60, strength),
                lens(x, 944, 390, 65, 33, strength, 1.5),
            ]
        )
    # The player and its controls are two real glass passes. Sample the
    # filtered pane under the buttons throughout the continuous strength sweep.
    pane = lens(x, 619, 974, 816, 94, strength, 2.6) if x - 487 < W else None
    im = stage.render(
        t, shift, [pane] if pane else lenses, focus=(0.613 - entry * 0.117, 0.5 - entry * 0.1),
        zoom=1.12 + entry * 0.56, shade=entry
    )
    if pane:
        im = stage.render(t, shift, lenses, source=im)
    controls(im, cx, cy, dia, gap, t)
    if entry > 0.62:
        plate = Image.new("RGBA", (W, H))
        text(plate, 960, 158 + entry * 21, "Glassloom", 163, "bold", anchor="mm")
        text(plate, 960, 937, "Liquid Glass for Rust", 69, anchor="mm")
        plate.putalpha(plate.getchannel("A").point(lambda a: a * ease(entry * 2.7 - 1.7)))
        im.alpha_composite(plate)
    if reveal > 0.33:
        material_track(im, 960, 110 - dx - dismiss, strength)
        bars(im, 156, 110 - dx, t)
        text(im, 201, 110 - dx, "Now Playing", 30, "bold")
        liked = 8 <= t < 17.45
        size = 41 + 14 * sin(pi * ease((t - 7.8) * 2))
        icon(im, 1590, 110 - dx, "like" if liked else "heart", size, "#ff557b" if liked else WHITE)
        icon(im, 1703, 110 - dx, "mix", 40)
        icon(im, 1816, 110 - dx, "queue", 40)
        elapsed = 66 + t if t < 10 else 126 + t if shift <= 0.5 else t - 17
        text(im, x, 398, title, 112, "bold", anchor="mm")
        text(im, x, 505, artist, 51, anchor="mm")
        wave(im, x, 819, 550, 77, elapsed / total, t)
        text(im, x - 393, 819, fmt(elapsed), 32)
        text(im, x + 393, 819, "−" + fmt(total - elapsed), 32, anchor="rm")
        px = x - 270 + 540 * elapsed / total
        ImageDraw.Draw(im).rounded_rectangle((px - 4, 775, px + 4, 863), 4, WHITE)
        icon(im, x - 148, 944, "speaker", 34)
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((x - 100, 940, x + 137, 948), 4, "#817993")
        d.rounded_rectangle((x - 100, 940, x + 61, 948), 4, WHITE)
        d.ellipse((x + 45, 928, x + 77, 960), WHITE)
        side = round(588 - 100 * opened + 7 * sin(t * 0.57))
        record(
            im,
            int(shift > 0.5),
            381 - round(1110 * entry + slide) - 32 * opened,
            557,
            side,
            t,
            0.26 + 0.34 * opened + 0.027 * sin(t * 1.36),
        )
    if opened > 0.001:
        im = queue(stage, im, t, opened)
    return im


def seek(stage, t):
    elapsed = 66 + t + 60 * ease((t - 9.42) / 2.48)
    value = elapsed / TRACKS[0][2]
    x = 960 + 1350 * (value - 0.5)
    lift = ease((t - 9) * 3) - ease((t - 12.4) * 2)
    im = stage.render(t, 0, [lens(960, 585, 1580, 262, 131, 0.17, 3)], focus=(0.52, 0.47), zoom=1.55, shade=1)
    wave(im, 960, 585, 1350, 171, value, t)
    w = 86 + 42 * lift
    im = stage.render(
        t,
        0,
        [
            lens(x, 585, w, 216 + 96 * lift, w / 2, 0.015, 3, False),
            lens(x, 345, 221, 105, 52, 0.35, 2.5, brightness=-0.21),
        ],
        source=im,
    )
    text(im, x, 345, fmt(elapsed), 56, "bold", anchor="mm")
    text(im, 960, 130, "Afterglow", 90, "bold", anchor="mm")
    text(im, 960, 900, "June Vale", 51, anchor="mm")
    return im


def equalizer(stage, t):
    u = t - 22
    im = stage.render(
        t,
        1,
        [lens(960, 540, 1360, 798, 116, 0.22, 3, brightness=-0.08)],
        focus=(0.60 + 0.08 * sin(u), 0.5),
        zoom=1.31,
    )
    text(im, 420, 269, "Equalizer", 82, "bold")
    bars(im, 1458, 272, t, 82)
    thumbs = []
    d = ImageDraw.Draw(im)
    for i, (name, gain) in enumerate(
        zip(("60 Hz", "250 Hz", "1 kHz", "4 kHz", "12 kHz"), (-0.73, -0.32, 0.24, -0.14, -0.54))
    ):
        x = 471 + 245 * i
        y = 560 + gain * 191 * ease((u - 0.31 * i) / 0.9)
        if i == 2:
            y -= 222 * ease((u - 2.17) / 0.88) - 56 * ease((u - 3.12) / 0.55)
        text(im, x, 836, name, 39, "bold", anchor="mm")
        for j in range(9):
            length = 36 if j == 4 else 16
            d.line((x - length, 376 + 46 * j, x + length, 376 + 46 * j), fill="#b5b3dc", width=2)
        d.rounded_rectangle((x - 9, 366, x + 9, 754), 9, "#433969")
        d.rounded_rectangle((x - 9, y, x + 9, 754), 9, WHITE)
        size = 112 + (30 * sin(pi * ease((u - 2.05) / 1.6)) if i == 2 else 0)
        thumbs.append(lens(x, y, size, size, size / 2, 0.0, 2.4, False, brightness=0.12))
    return stage.render(t, 1, thumbs, source=im)


def mini(stage, t):
    # A small player floats over the water. The controls sample the mini player
    # itself, so the two layers move across the moon and its reflection together.
    u = (t - 26) / 4
    x = 960 - 214 * cos(u * pi)
    y = 543 - 135 * sin(u * 2 * pi)
    im = stage.render(t, 1, [lens(x, y, 1264, 324, 95, 0.17, 2.7)], focus=(0.57, 0.49), zoom=1.5)
    put(im, album(1, 232), x - 467, y)
    text(im, x - 294, y - 84, "Blue Hour", 73, "bold")
    text(im, x - 293, y - 5, "June Vale", 42, color=PALE)
    wave(im, x - 98, y + 86, 380, 61, (t - 17) / 206, t)
    d = 142
    gap = 11 + 32 * (0.5 + 0.5 * cos(pi * u * 2))
    im = stage.render(t, 1, [transport(x + 350, y, d, gap, 0.05, True)], source=im)
    controls(im, x + 350, y, d, gap, t)
    return im


def finale(stage, t):
    u = t - 34
    shift = ease((u - 1.55) / 2.95)
    finish = ease((t - 39.27) / 1.09)
    dia = 228 + 48 * finish
    gap = 15 + 118 * (1 - ease(u / 1.20))
    names = [("macOS", "Metal"), ("Windows", "D3D11 opt-in"), ("Linux", "Mesa"), ("Web", "WebGPU prototype")]
    tiles = [(354 + i * 404, 855 + 490 * (1 - ease((u - i * 0.21) / 0.75) + finish)) for i in range(4)]
    im = stage.render(
        t,
        1 - shift,
        [
            transport(960, 498, dia, gap, 0.1, True),
            *(lens(x, y, 372, 165, 65, 0.32, 2.25, brightness=-0.16) for x, y in tiles),
        ],
        focus=(0.52 + 0.06 * shift, 0.453),
        zoom=1.37 + 0.15 * finish,
        shade=1,
    )
    controls(im, 960, 498, dia, gap, t)
    text(im, 960, 161, "Glassloom", 144, "bold", anchor="mm")
    for (x, y), (name, backend) in zip(tiles, names):
        text(im, x, y - 26, name, 54, "bold", anchor="mm")
        text(im, x, y + 35, backend, 32, color=PALE, anchor="mm")
    if finish > 0:
        y = round(839 + 490 * (1 - finish))
        text(im, 960, y, "glassloom.cloakyard.com", 74, "bold", anchor="mm")
        text(im, 960, y + 92, "crates.io/crates/glassloom", 45, color=PALE, anchor="mm")
    return im


def frame(stage, t):
    if 9 <= t < 13:
        return seek(stage, t)
    if t < 22:
        return player(stage, t)
    if t < 26:
        return equalizer(stage, t)
    if t < 30:
        return mini(stage, t)
    if t >= 34:
        return finale(stage, t)
    raise ValueError("Insert the original macOS comparison at this time")
