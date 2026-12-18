"""Recompose Orbit for the 18-second vertical cut with a narrower camera."""

import subprocess
import wave
from pathlib import Path

import numpy as np
from horizon import Stage
from PIL import Image, ImageDraw
from player import INK, TRACKS, WHITE, controls, ease, fmt, icon, lens, record, text, transport
from player import wave as waveform

WIDTH, HEIGHT = 720, 1280
EDIT = [(0, 8), (9, 4), (16, 2), (40, 4)]


def mobile(stage, t):
    intro = 1 - ease((t - 2.98) / 1.08)
    outro = ease((t - 14.55) / 0.92)
    cover = intro + outro
    x = 304
    shift = ease((t - 11.55) / 1.33)
    dark = shift > 0.5
    ink = WHITE if dark else INK
    y = 779 - 293 * cover
    d = 108 + 39 * cover
    gap = 10 + 55 * (1 - ease(t / 1.45))
    offset = round(411 * cover)
    strength = ease((t - 4.35) / 3.1) - ease((t - 11.97) / 2.34)
    pane = lens(x, 779 + round(cover * 625), 580, 490, 58, strength, dark=dark, brightness=-0.045 if dark else 0.14)
    im = stage.render(
        t, shift, [pane], focus=(0.54 + 0.054 * shift, 0.504), zoom=1.05, shade=cover
    )
    im = stage.render(
        t,
        shift,
        [
            transport(x, y, d, gap, strength, dark),
            lens(x, 937 + offset, 536, 85, 42, strength, dark=dark),
            lens(104, 99 - offset, 78, 78, 39, dark=dark),
            lens(504, 99 - offset, 78, 78, 39, dark=dark),
        ],
        source=im,
    )
    controls(im, x, y, d, gap, t, ink)
    if cover < 1:
        icon(im, 104, 99 - offset, "heart", 36, ink)
        icon(im, 504, 99 - offset, "queue", 37, ink)
        # Keep both labels readable without covering the sleeve or the controls.
        text(im, x, 83 - offset, "Clear   ·   Frosted", 28, "bold", ink, anchor="mm")
        knob = x - 97 + round(194 * strength)
        track_y = 117 - offset
        draw = ImageDraw.Draw(im)
        draw.rounded_rectangle((x - 97, track_y - 3, x + 97, track_y + 3), 3, "#aea6c0")
        draw.rounded_rectangle((x - 97, track_y - 3, knob + 3, track_y + 3), 3, ink)
        draw.ellipse((knob - 10, track_y - 10, knob + 10, track_y + 10), ink)
        i = int(shift > 0.5)
        name, artist, duration = TRACKS[i]
        slide = round(830 * (cover + 1 - 2 * abs(shift - 0.5)))
        record(im, i, 234 - slide, 353, 334, t, 0.38)
        text(im, x - slide, 583, name, 65, "bold", ink, anchor="mm")
        text(im, x - slide, 654, artist, 35, color=ink, anchor="mm")
        elapsed = 66 + t + 60 * ease((t - 8.36) / 2.67) if not i else max(0, t - 12)
        value = elapsed / duration
        waveform(im, x, 937 + offset, 342, 57, value, t, ink)
        text(im, 53, 937 + offset, fmt(elapsed), 26, color=ink)
        text(im, 556, 937 + offset, fmt(duration), 26, color=ink, anchor="rm")
        px = x + 342 * (value - 0.5)
        if 8 <= t < 12:
            w = 20 + 41 * (ease((t - 8) * 3) - ease((t - 11.25) * 2))
            im = stage.render(t, shift, [lens(px, 937, w, 104, w / 2, 0.01, 1.25, False)], source=im)
        else:
            ImageDraw.Draw(im).rounded_rectangle((px - 3, 902 + offset, px + 3, 972 + offset), 3, ink)
    if cover > 0:
        title = Image.new("RGBA", im.size)
        text(title, x, 138, "Glassloom", 93, "bold", anchor="mm")
        text(title, x, 215, "Liquid Glass for Rust", 41, anchor="mm")
        if outro:
            text(title, x, 878, "glassloom.cloakyard.com", 40, "bold", anchor="mm")
            text(title, x, 947, "macOS   Windows   Linux   Web", 31, anchor="mm")
        title.putalpha(title.getchannel("A").point(lambda a: a * ease(cover * 2.5 - 1.5)))
        im.alpha_composite(title)
    return im


def shots(fps):
    stage = Stage(width=608)
    for i in range(sum(length for _, length in EDIT) * fps):
        yield mobile(stage, i / fps).convert("RGB").resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)


def render(destination, score, fps):
    with wave.open(str(score)) as mix:
        rate = mix.getframerate()
        soundtrack = np.frombuffer(mix.readframes(mix.getnframes()), "<i2").reshape(-1, 2)
    cuts = []
    for start, length in EDIT:
        part = soundtrack[start * rate : (start + length) * rate].astype(float)
        ramp = np.linspace(0, 1, rate // 80)[:, None]
        part[: len(ramp)] *= ramp
        part[-len(ramp) :] *= ramp[::-1]
        cuts.append(part.astype("<i2"))
    audio = Path(score).with_name("short.wav")
    with wave.open(str(audio), "wb") as out:
        out.setparams((2, 2, rate, 0, "NONE", "not compressed"))
        out.writeframes(np.concatenate(cuts).tobytes())
    command = [
        "ffmpeg",
        "-v",
        "error",
        "-n",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{WIDTH}x{HEIGHT}",
        "-r",
        str(fps),
        "-i",
        "-",
        "-i",
        audio,
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "17",
        "-maxrate",
        "2940k",
        "-bufsize",
        "4750k",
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
        destination,
    ]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        for count, im in enumerate(shots(fps), 1):
            encoder.stdin.write(im.tobytes())
        encoder.stdin.close()
        if encoder.wait() or count != sum(length for _, length in EDIT) * fps:
            raise RuntimeError("Incomplete portrait film")
