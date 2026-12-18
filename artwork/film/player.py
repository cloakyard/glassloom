"""Orbit. Scripted music player for the Glassloom launch film, drawn at 30 fps."""

import json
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
    if shadow and color != INK:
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
    for i in range(115):
        x = cx + (i / 114 - 0.5) * width
        v = 0.1 + 0.86 * abs(sin(7 * i + 0.3) * cos(0.085 * i + 0.6)) ** 0.6
        v *= 0.91 + 0.09 * sin(i * 0.42 - t * 6.283)
        bar = h * v / 2
        a = width / 390
        d.rounded_rectangle((x - a, cy - bar, x + a, cy + bar), a, ink if i / 114 <= value else ("#a7bad2" if ink == WHITE else "#638284"))


def queue(stage, im, t, amount):
    # The upper sheet reads the already composited player, including its ink.
    x = 2320 - 895 * amount
    y = 584
    im = stage.render(t, 0, [lens(x, y, 734, 823, 67, 0.37, 2.25, True, brightness=-0.105)], source=im)
    text(im, x - 301, 245, "Up Next", 50, "bold")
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


def material_track(im, center, y, strength, ink):
    text(im, center - 202, y, "Clear", 31, "bold", ink, anchor="mm")
    text(im, center + 187, y, "Frosted", 31, "bold", ink, anchor="mm")
    left, right = center - 125, center + 92
    knob = round(left + (right - left) * strength)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((left, y - 4, right, y + 4), 4, "#a39bad")
    d.rounded_rectangle((left, y - 4, knob + 4, y + 4), 4, ink)
    d.ellipse((knob - 16, y - 16, knob + 16, y + 16), ink)


def header(im, t, strength, dark):
    ink = WHITE if dark else INK
    title = WHITE if t < 3.93 or t > 12.55 else INK
    text(im, 94, 109, "Glassloom", 50, "bold", title)
    material_track(im, 960, 110, strength, ink)
    icon(im, 1578, 110, "moon" if dark else "sun", 37, ink)
    text(im, 1620, 110, "Dark Mode" if dark else "Light Mode", 30, "bold", ink)


def player(stage, t):
    opened = ease((t - 12.7) / 1.05) - ease((t - 17.62) / 1.10)
    shift = ease((t - 17.1) / 1.34)
    index = int(shift > 0.5)
    title, artist, total = TRACKS[index]
    x = 1365 + round(1120 * opened)
    slide = round(1040 * (1 - 2 * abs(shift - 0.5)))
    strength = glass_strength(t)
    dark = bool(index)
    ink = WHITE if dark else INK
    # The player filters the landscape first. Its toolbar, waveform and
    # favourite button then read that pane with the same glass strength.
    pane = lens(x, 594, 974, 756, 88, strength, 2.6, dark, brightness=-0.125 if dark else 0.205)
    im = stage.render(t, shift, [pane], focus=(0.613, 0.50), zoom=1.12)
    gap = 9 + 33 * (1 - ease(t / 1.7))
    lenses = [
        lens(960, 110, 564, 84, 42, 0.55, dark=dark),
        lens(1688, 110, 293, 84, 42, 0.55, dark=dark),
        lens(x + 350, 400, 94, 94, 47, strength, dark=dark),
        lens(x, 609, 822, 116, 58, strength, dark=dark, brightness=-0.08 if dark else 0.14),
        transport(x, 837, 126, gap, strength, dark),
        lens(x - 350, 837, 94, 94, 47, strength, dark=dark),
        lens(x + 350, 837, 94, 94, 47, strength, dark=dark),
    ]
    im = stage.render(t, shift, lenses, source=im)
    header(im, t, strength, dark)
    if x - 487 < W:
        bars(im, x - 384, 323, t if t > 2 else 0, 30, color=ink)
        text(im, x - 346, 323, "NOW PLAYING" if t >= 2 else "PAUSED", 25, "bold", ink)
        text(im, x - 404, 413, title, 84, "bold", ink)
        text(im, x - 401, 495, artist, 42, color=ink)
        liked = 8 <= t < 17.45
        size = 43 + 12 * sin(pi * ease((t - 7.8) * 2))
        icon(im, x + 350, 400, "like" if liked else "heart", size, "#ff4665" if liked else ink)
        elapsed = 66 + max(0, t - 2) + 60 * ease((t - 9.42) / 2.48) if not index else max(0, t - 17.8)
        value = elapsed / total
        wave(im, x, 609, 736, 74, value, t, ink)
        text(im, x - 385, 714, fmt(elapsed), 30, color=ink)
        text(im, x + 385, 714, "−" + fmt(total - elapsed), 30, color=ink, anchor="rm")
        px = x + 736 * (value - 0.5)
        controls(im, x, 837, 126, gap, t, ink)
        icon(im, x - 350, 837, "mix", 40, ink)
        icon(im, x + 350, 837, "queue", 40, ink)
        # The thumb lifts out of the waveform only during the scrub.
        lift = ease((t - 9) * 3) - ease((t - 12.32) * 2)
        if lift:
            w = 9 + 58 * lift
            im = stage.render(t, shift, [lens(px, 609, w, 97 + 52 * lift, w / 2, 0.01, 1.9, False),
                                          lens(px, 719, 146, 65, 32, 0.54, 2, True, brightness=-0.25)], source=im)
            text(im, px, 719, fmt(elapsed), 33, "bold", anchor="mm")
        else:
            ImageDraw.Draw(im).rounded_rectangle((px - 4, 565, px + 4, 653), 4, ink)
    record(im, index, 381 - slide + 70 * opened, 581, 584, max(0, t - 2), 0.27 + 0.34 * opened)
    if opened > 0.001:
        im = queue(stage, im, t, opened)
    return im


def equalizer(stage, t):
    u = t - 22
    im = stage.render(t, 1, [lens(1365, 594, 974, 756, 88, 0.24, 2.6, True, brightness=-0.1)],
                      focus=(0.613, 0.50), zoom=1.12)
    im = stage.render(t, 1, [lens(960, 110, 564, 84, 42, 0.55),
                            lens(1688, 110, 293, 84, 42, 0.55)], source=im)
    header(im, t, 0.24, True)
    record(im, 1, 381, 581, 584, t - 2, 0.27)
    text(im, 963, 330, "Equalizer", 54, "bold")
    icon(im, 1731, 328, "close", 42)
    thumbs = []
    d = ImageDraw.Draw(im)
    for i, (name, gain) in enumerate(
        zip(("60 Hz", "250 Hz", "1 kHz", "4 kHz", "12 kHz"), (-0.73, -0.32, 0.24, -0.14, -0.54))
    ):
        x = 1037 + 164 * i
        y = 628 + gain * 172 * ease((u - 0.31 * i) / 0.9)
        if i == 2:
            y -= 203 * ease((u - 2.17) / 0.88) - 56 * ease((u - 3.12) / 0.55)
        text(im, x, 878, name, 32, "bold", anchor="mm")
        for j in range(9):
            length = 36 if j == 4 else 16
            d.line((x - length, 444 + 46 * j, x + length, 444 + 46 * j), fill="#b5b3dc", width=2)
        d.rounded_rectangle((x - 9, 434, x + 9, 822), 9, "#433969")
        d.rounded_rectangle((x - 9, y, x + 9, 822), 9, WHITE)
        size = 93 + (24 * sin(pi * ease((u - 2.05) / 1.6)) if i == 2 else 0)
        thumbs.append(lens(x, y, size, size, size / 2, 0.0, 2.4, False, brightness=0.12))
    return stage.render(t, 1, thumbs, source=im)


@lru_cache(None)
def toolbar_savings():
    path = Path(__file__).resolve().parents[2] / "evidence/performance/metal/results.json"
    report = json.loads(path.read_text())
    timings = {r["mode"]: r["gpu_p95_ms"] for r in report["runs"]
               if (r["controls"], r["width"], r["target_hz"]) == (24, 3840, 120)}
    return round(100 * (1 - timings["shared"] / timings["independent"])), report["conditions"]["gpu"]


def mini(stage, t):
    # Keep the same mini player present as it settles into the end card.
    u = min(1, (t - 26) / 4)
    settle = ease((t - 28.2) / 1.8)
    x = 960 - 214 * cos(u * pi) * (1 - settle)
    y = 536 - 126 * sin(u * 2 * pi) - 52 * settle
    finish = ease((t - 39.46) / 0.8)
    names = [("macOS", "Metal"), ("Windows", "D3D11 opt-in"), ("Linux", "Mesa"), ("Web", "WebGPU prototype")]
    tiles = [(354 + i * 404, 846 + 434 * (1 - ease((t - 33.8 - i * 0.15) / 0.68) + finish))
             for i in range(4)]
    im = stage.render(
        t, 1, [lens(x, y, 1264, 324, 86, 0.17 + 0.25 * settle, 2.7),
               *(lens(tx, ty, 372, 165, 58, 0.32, 2.25, brightness=-0.16) for tx, ty in tiles)],
        focus=(0.57 - 0.25 * settle, 0.49), zoom=1.5, shade=settle
    )
    put(im, album(1, 232), x - 467, y)
    text(im, x - 294, y - 79, TRACKS[1][0], 62, "bold")
    text(im, x - 293, y - 9, TRACKS[1][1], 37, color=PALE)
    wave(im, x - 98, y + 80, 380, 60, (t - 17.8) / TRACKS[1][2], t)
    gap = 11 + 32 * (0.5 + 0.5 * cos(pi * u * 2)) * (1 - settle)
    im = stage.render(t, 1, [transport(x + 350, y, 136, gap, 0.05, True)], source=im)
    controls(im, x + 350, y, 136, gap, t)
    if settle:
        text(im, 960, 141 - 372 * (1 - settle), "Glassloom", 112, "bold", anchor="mm")
        text(im, 960, 237 - 372 * (1 - settle), "Liquid Glass for Rust", 47, anchor="mm")
    if 29.55 < t < 34:
        rise = ease((t - 29.55) / 0.55) - ease((t - 33.4) / 0.6)
        sy = 805 + 426 * (1 - rise)
        saved, gpu = toolbar_savings()
        text(im, 960, sy, f"{saved}% less GPU time at p95", 71, "bold", anchor="mm")
        text(im, 960, sy + 85, "Shared vs. separate toolbar surfaces  ·  24 buttons  ·  4K  ·  120 Hz requested",
             35, anchor="mm")
        text(im, 960, sy + 139, f"Metal toolbar benchmark on {gpu}", 33, color=PALE, anchor="mm")
    for (tx, ty), (name, backend) in zip(tiles, names):
        text(im, tx, ty - 26, name, 49, "bold", anchor="mm")
        text(im, tx, ty + 35, backend, 32, color=PALE, anchor="mm")
    if finish:
        text(im, 960, 845 + 400 * (1 - finish), "glassloom.cloakyard.com", 66, "bold", anchor="mm")
    return im


def frame(stage, t):
    if t < 22:
        return player(stage, t)
    if t < 26:
        return equalizer(stage, t)
    return mini(stage, t)
