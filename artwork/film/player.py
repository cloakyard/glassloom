"""Orbit. Scripted music player for the Glassloom launch film, drawn at 30 fps."""

import json
import os
from functools import lru_cache
from math import cos, pi, sin
from pathlib import Path

import numpy as np
from horizon import H, W, lens, transport
from PIL import Image, ImageDraw, ImageFilter, ImageFont

WHITE = "#ffffff"
INK = "#081f27"
PALE = "#e8e7fc"
TRACKS = (
    ("First Light", "June Vale", 228),
    ("Blue Hour", "June Vale", 206),
    ("Canopy", "The Quiet Sea", 243),
    ("Palisades", "Sola", 208),
    ("In Bloom", "June Vale", 192),
    ("Cascades", "The Quiet Sea", 220),
)


def ease(t):
    t = min(1, max(0, t))
    return t * t * (3 - 2 * t)


def fmt(seconds):
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


@lru_cache(None)
def font(size, face="sans"):
    if path := os.environ.get("GLASSLOOM_FILM_FONT"):
        inter = ImageFont.truetype(path, size)
        weight = {"sans": 470, "medium": 555, "bold": 650, "display": 690}[face]
        inter.set_variation_by_axes([min(32, max(14, size // 2)), weight])
        return inter
    name = "Sans-Bold" if face in ("bold", "display") else "Sans-Regular"
    try:
        return ImageFont.truetype(f"Liberation{name}.ttf", size)
    except OSError:
        return ImageFont.truetype("/System/Library/Fonts/HelveticaNeue.ttc", size, index=int(name == "Sans-Bold"))


def text(im, x, y, title, size, face="sans", color=WHITE, anchor="lm", shadow=True):
    d = ImageDraw.Draw(im)
    face = font(size, face)
    if shadow and color in (WHITE, PALE):
        # Keep the baseline clean against the sky instead of outlining each glyph.
        l, top, r, b = d.textbbox((round(x), round(y)), title, font=face, anchor=anchor)
        mask = Image.new("L", (r - l + 28, b - top + 28))
        ImageDraw.Draw(mask).text((round(x) - l + 14, round(y) - top + 14),
                                  title, font=face, fill=120, anchor=anchor)
        im.paste((4, 12, 30, 255), (l - 14, top - 12), mask.filter(ImageFilter.GaussianBlur(4)))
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
        wedge(14, 51, 31)
        bar([73, 15, 86, 85], 6)
        if name == "prev":
            icon = icon.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    elif name == "moon":
        d.ellipse(coords([7, 7, 94, 94]), fill)
        d.ellipse(coords([36, -10, 104, 65]), (0, 0, 0, 0))
    elif name == "sun":
        d.ellipse(coords([26, 26, 74, 74]), fill)
        for angle in range(8):
            a = angle * pi / 4
            d.line(coords([50 + r * f(a) for r in (33, 47) for f in (cos, sin)]), fill, max(1, round(6 * k)))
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
    with_shadow.paste((9, 3, 31, 86), (0, 0, *mask.size), mask.filter(ImageFilter.GaussianBlur(4)))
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
    path = "camp.png" if index < 2 else "woodland.png"
    with Image.open(Path(__file__).with_name(path)) as art:
        row, col = divmod(index if index < 2 else index - 2, 2)
        edge = art.width // 2
        cover = art.crop((col * edge, row * edge, (col + 1) * edge, (row + 1) * edge)).convert("RGBA")
    mask = Image.new("L", cover.size)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, cover.width - 1, cover.height - 1), round(cover.width * 0.043), 255
    )
    cover.putalpha(mask)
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


@lru_cache(8)
def pressed_record(side):
    return vinyl().resize((side, side), Image.Resampling.BILINEAR)


def record(im, index, cx, cy, side, t, extension):
    vx = cx + side * extension
    put(im, pressed_record(side), vx, cy)
    size = round(side * 0.33)
    disc = album(index, 240).rotate(-200 * t, Image.Resampling.BICUBIC).resize((size, size))
    mask = Image.new("L", disc.size)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), 255)
    disc.putalpha(mask)
    put(im, disc, vx, cy)
    ImageDraw.Draw(im).ellipse((vx - 6, cy - 6, vx + 6, cy + 6), fill="#130c1d")
    put(im, jacket_shadow(side), cx, cy + 12)
    put(im, album(index, side), cx, cy)


@lru_cache(24)
def jacket_shadow(side):
    blur = round(side * 0.04)
    image = Image.new("RGBA", (side + 6 * blur,) * 2)
    ImageDraw.Draw(image).rounded_rectangle((3 * blur, 3 * blur, side + 3 * blur, side + 3 * blur),
                                            blur, (0, 7, 14, 105))
    return image.filter(ImageFilter.GaussianBlur(blur))


def controls(im, cx, cy, d, gap, t, ink=WHITE):
    tap = ease((t - 1.76) * 5) - ease((t - 2.0) * 4)
    for i, name in enumerate(("prev", "play" if t < 2 else "pause", "next")):
        size = d * (0.33 if i != 1 else 0.44 * (1 - 0.2 * tap))
        icon(im, cx + (i - 1) * (d + gap), cy, name, size, ink)


def wave(im, cx, cy, width, h, value, t, ink=WHITE):
    d = ImageDraw.Draw(im)
    count = 97 if width > 600 else 65
    for i in range(count):
        x = cx + (i / (count - 1) - 0.5) * width
        v = 0.1 + 0.86 * abs(sin(7 * i + 0.3) * cos(0.085 * i + 0.6)) ** 0.6
        v *= 0.91 + 0.09 * sin(i * 0.42 - t * 6.283)
        bar = h * v / 2
        a = width / count * 0.27
        muted = "#8395b0" if ink == WHITE else "#749293"
        d.rounded_rectangle((x - a, cy - bar, x + a, cy + bar), a, ink if i / (count - 1) <= value else muted)


def queue(stage, im, t, amount):
    x = 2320 - 894 * amount
    im = stage.render(t, 0, [lens(x, 568, 776, 832, 68, 0.39, 2.25, True, brightness=-0.18)], source=im)
    text(im, x - 316, 235, "Up Next", 51, "bold")
    icon(im, x + 307, 235, "close", 40)
    active = ease((t - 16.72) / 0.35)
    sy = 349 + active * 111
    im = stage.render(t, 0, [lens(x, sy, 698, 106, 31, 0.20, 1.5, True)], source=im)
    for i, (title, artist, length) in enumerate(TRACKS):
        cy = 349 + i * 111
        put(im, album(i, 80), x - 280, cy)
        text(im, x - 210, cy - 20, title, 34, "bold")
        text(im, x - 210, cy + 21, artist, 27, color=PALE)
        if i == round(active):
            bars(im, x + 278, cy, t, 42)
        else:
            text(im, x + 305, cy, fmt(length), 29, anchor="rm", color=PALE)
    return im


def glass_strength(t):
    # One comparison with the camera, light, artwork and track held constant.
    return ease((t - 19.72) / 3.16)


def material_track(im, y, strength):
    text(im, 778, y, "Clear", 31, "medium", anchor="mm")
    text(im, 1129, y, "Frosted", 31, "medium", anchor="mm")
    left, right = 864, 1021
    knob = round(left + (right - left) * strength)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((left, y - 3, right, y + 3), 3, "#818ba4")
    d.rounded_rectangle((left, y - 3, knob + 3, y + 3), 3, WHITE)
    d.ellipse((knob - 13, y - 13, knob + 13, y + 13), WHITE)


def header(im):
    text(im, 100, 102, "Glassloom", 48, "bold")


def player(stage, t):
    opened = ease((t - 12.7) / 1.05) - ease((t - 17.62) / 1.10)
    shift = ease((t - 17.1) / 1.34)
    index = int(shift > 0.5)
    title, artist, total = TRACKS[index]
    x = 1350 + round(1120 * opened)
    slide = round(1040 * (1 - 2 * abs(shift - 0.5)))
    dark = bool(index)
    strength = glass_strength(t) if dark else 0.13
    ink = WHITE if dark else INK
    # The transport, heart and waveform sample the panel, not a second
    # copy of the lake. The effect track exists only during the comparison.
    pane = lens(x, 566, 948, 746, 78, strength, 2.6, dark, brightness=-0.15 if dark else 0.215)
    shade = 0.72 * (ease((t - 2.6) / 2.2) - ease((t - 10.4) / 4.5))
    im = stage.render(t, shift, [pane], focus=(0.613, 0.50), zoom=1.12, shade=shade)
    gap = 10 + 30 * (1 - ease(t / 1.7))
    lenses = [
        lens(x + 346, 415, 94, 94, 47, strength, dark=dark),
        lens(x, 576, 796, 108, 54, strength, dark=dark, brightness=-0.08 if dark else 0.14),
        transport(x, 795, 130, gap, strength, dark),
        lens(x - 346, 795, 94, 94, 47, strength, dark=dark),
        lens(x + 346, 795, 94, 94, 47, strength, dark=dark),
    ]
    compare = ease((t - 18.27) / 0.55) - ease((t - 23.46) / 0.54)
    cy = round(102 - 160 * (1 - compare))
    if compare:
        lenses.append(lens(960, cy, 536, 84, 42, 0.49, dark=True, brightness=-0.10))
    im = stage.render(t, shift, lenses, source=im)
    header(im)
    if compare:
        material_track(im, cy, strength)
    if x - 474 < W:
        bars(im, x - 378, 285, t if t > 2 else 0, 33, color=ink)
        text(im, x - 339, 285, "Now Playing" if t >= 2 else "Paused", 30, "medium", ink)
        text(im, x + 389, 285, f"{index + 1} of {len(TRACKS)}", 28, "medium", ink, anchor="rm")
        text(im, x - 401, 384, title, 84, "display", ink)
        text(im, x - 397, 464, artist + "  ·  Field Notes", 39, "sans", ink)
        liked = 8 <= t < 17.45
        size = 43 + 12 * sin(pi * ease((t - 7.8) * 2))
        icon(im, x + 346, 415, "like" if liked else "heart", size, "#ed295a" if liked else ink)
        elapsed = 66 + max(0, t - 2) + 60 * ease((t - 9.42) / 2.48) if not index else max(0, t - 17.8)
        value = elapsed / total
        wave(im, x, 576, 718, 71, value, t, ink)
        text(im, x - 364, 676, fmt(elapsed), 29, "medium", ink)
        text(im, x + 364, 676, "−" + fmt(total - int(elapsed)), 29, "medium", ink, anchor="rm")
        px = x + 718 * (value - 0.5)
        controls(im, x, 795, 130, gap, t, ink)
        icon(im, x - 346, 795, "mix", 41, ink)
        icon(im, x + 346, 795, "queue", 42, ink)
        lift = ease((t - 9) * 3) - ease((t - 12.32) * 2)
        if lift:
            w = 9 + 58 * lift
            im = stage.render(t, shift, [lens(px, 576, w, 92 + 50 * lift, w / 2, 0.01, 1.9, False),
                                          lens(px, 679, 139, 59, 29, 0.54, 2, True, brightness=-0.25)], source=im)
            skipped = elapsed - (66 + t - 2)
            text(im, px, 679, "+" + fmt(round(skipped)), 29, "bold", anchor="mm")
        else:
            ImageDraw.Draw(im).rounded_rectangle((px - 4, 535, px + 4, 617), 4, ink)
    record(im, index, 398 - slide + 56 * opened, 566, 598, max(0, t - 2), 0.23 + 0.38 * opened)
    if opened > 0.001:
        im = queue(stage, im, t, opened)
    return im


def equalizer(stage, t):
    u = t - 24
    im = stage.render(t, 1, [lens(1350, 566, 948, 746, 78, 1, 2.6, True, brightness=-0.15)],
                      focus=(0.613, 0.50), zoom=1.12)
    header(im)
    record(im, 1, 398, 566, 598, t - 2, 0.23)
    text(im, 953, 282, "Equalizer", 54, "bold")
    text(im, 956, 348, "Blue Hour  ·  June Vale", 30, color=PALE)
    icon(im, 1727, 284, "close", 43)
    thumbs = []
    d = ImageDraw.Draw(im)
    for i, (name, gain) in enumerate(
        zip(("60 Hz", "250 Hz", "1 kHz", "4 kHz", "12 kHz"), (-0.73, -0.32, 0.24, -0.14, -0.54))
    ):
        x = 1000 + 175 * i
        y = 605 + gain * 172 * ease((u - 0.31 * i) / 0.9)
        if i == 2:
            y -= 203 * ease((u - 2.17) / 0.88) - 56 * ease((u - 3.12) / 0.55)
        text(im, x, 854, name, 30, "medium", anchor="mm")
        for j in range(9):
            length = 36 if j == 4 else 16
            d.line((x - length, 421 + 46 * j, x + length, 421 + 46 * j), fill="#b5b3dc", width=2)
        d.rounded_rectangle((x - 8, 411, x + 8, 799), 9, "#433969")
        d.rounded_rectangle((x - 8, y, x + 8, 799), 9, WHITE)
        size = 93 + (24 * sin(pi * ease((u - 2.05) / 1.6)) if i == 2 else 0)
        thumbs.append(lens(x, y, size, size, size / 2, 0.0, 2.4, False, brightness=0.12))
    return stage.render(t, 1, thumbs, source=im)


@lru_cache(None)
def toolbar_savings():
    path = Path(__file__).resolve().parents[2] / "evidence/performance/metal/results.json"
    report = json.loads(path.read_text())
    timings = {r["mode"]: r["gpu_p95_ms"] for r in report["runs"]
               if (r["controls"], r["width"], r["target_hz"]) == (24, 3840, 120)}
    single, shared = timings["independent"], timings["shared"]
    return round(100 * (1 - shared / single)), single, shared, report["conditions"]["gpu"]


def mini(stage, t):
    # Keep the same mini player present as it settles into the end card.
    u = min(1, (t - 28) / 3)
    settle = ease((t - 29.5) / 1.5)
    x = 960 - 214 * cos(u * pi) * (1 - settle)
    y = 536 - 126 * sin(u * 2 * pi) - 52 * settle
    finish = ease((t - 39.46) / 0.8)
    names = [("macOS", "Metal"), ("Windows", "D3D11 opt-in"), ("Linux", "wgpu · Vulkan"), ("Web", "WebGPU · WebGL 2")]
    tiles = [(354 + i * 404, 832 + 434 * (1 - ease((t - 34.81 - i * 0.12) / 0.68) + finish))
             for i in range(4)]
    im = stage.render(
        t, 1, [lens(x, y, 1264, 324, 86, 0.17 + 0.25 * settle, 2.7, brightness=-0.09),
               *(lens(tx, ty, 380, 174, 50, 0.32, 2.25, brightness=-0.16) for tx, ty in tiles)],
        focus=(0.57 - 0.25 * settle, 0.49), zoom=1.5, shade=settle
    )
    put(im, album(1, 232), x - 467, y)
    text(im, x - 296, y - 81, TRACKS[1][0], 62, "bold")
    text(im, x - 293, y - 7, TRACKS[1][1], 37, color=PALE)
    wave(im, x - 98, y + 80, 380, 60, (t - 17.8) / TRACKS[1][2], t)
    gap = 11 + 32 * (0.5 + 0.5 * cos(pi * u * 2)) * (1 - settle)
    im = stage.render(t, 1, [transport(x + 350, y, 136, gap, 0.05, True)], source=im)
    controls(im, x + 350, y, 136, gap, t)
    if settle:
        text(im, 960, 141 - 372 * (1 - settle), "Glassloom", 112, "bold", anchor="mm")
        text(im, 960, 237 - 372 * (1 - settle), "Liquid Glass for Rust", 47, anchor="mm")
    if 30.53 < t < 35:
        rise = ease((t - 30.53) / 0.55) - ease((t - 34.42) / 0.58)
        sy = 776 + 412 * (1 - rise)
        saved, single, shared, gpu = toolbar_savings()
        text(im, 960, sy, f"{saved}% less GPU time", 79, "display", anchor="mm")
        text(im, 960, sy + 90, f"Shared toolbar glass  ·  {single:.2f} ms to {shared:.2f} ms at p95",
             43, "medium", anchor="mm")
        text(im, 960, sy + 156, f"{gpu}  ·  Metal  ·  24 buttons  ·  4K  ·  120 Hz requested",
             31, color=PALE, anchor="mm")
    for (tx, ty), (name, backend) in zip(tiles, names):
        text(im, tx, ty - 26, name, 49, "bold", anchor="mm")
        text(im, tx, ty + 35, backend, 30, color=PALE, anchor="mm")
    if finish:
        text(im, 960, 845 + 400 * (1 - finish), "glassloom.cloakyard.com", 66, "bold", anchor="mm")
    return im


def frame(stage, t):
    if t < 24:
        return player(stage, t)
    if t < 28:
        return equalizer(stage, t)
    return mini(stage, t)
