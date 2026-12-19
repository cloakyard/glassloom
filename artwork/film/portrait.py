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
    shift = ease((t - 11.55) / 1.33)
    dark = shift > 0.5
    ink = WHITE if dark else INK
    x = 304
    offset = round(35 * intro - 116 * outro)
    y = 771 + offset
    gap = 9 + 23 * (1 - ease(t / 1.55))
    strength = ease((t - 6.03) / 2.80)
    compare = ease((t - 5.1) / 0.53) - ease((t - 9.42) / 0.53)
    pane = lens(x, y, 566, 488, 58, strength, dark=dark, brightness=-0.115 if dark else 0.22)
    im = stage.render(t, shift, [pane], focus=(0.54 + 0.054 * shift, 0.504), zoom=1.05, shade=intro + outro)
    heading = round(90 - 150 * (1 - compare))
    im = stage.render(
        t, shift,
        [
            transport(x, y + 143, 99, gap, strength, dark),
            lens(x, y - 10, 504, 78, 39, strength, dark=dark, brightness=-0.08 if dark else 0.12),
            lens(500, y - 137, 72, 72, 36, strength, dark=dark),
            *([lens(x, heading, 448, 73, 36, 0.55, dark=dark)] if compare else []),
        ],
        source=im,
    )
    controls(im, x, y + 143, 99, gap, t, ink)
    icon(im, 500, y - 137, "heart" if t < 7.8 or dark else "like", 36,
         ink if t < 7.8 or dark else "#ff4665")
    icon(im, 86, y + 143, "mix", 36, ink)
    icon(im, 522, y + 143, "queue", 36, ink)
    text(im, 155, heading, "Clear", 26, "bold", ink, anchor="mm")
    text(im, 428, heading, "Frosted", 26, "bold", ink, anchor="mm")
    knob = 226 + round(117 * strength)
    draw = ImageDraw.Draw(im)
    draw.rounded_rectangle((226, heading - 3, 343, heading + 3), 3, "#aea6c0")
    draw.rounded_rectangle((226, heading - 3, knob + 3, heading + 3), 3, ink)
    draw.ellipse((knob - 11, heading - 11, knob + 11, heading + 11), ink)
    i = int(dark)
    name, artist, duration = TRACKS[i]
    slide = round(830 * (1 - 2 * abs(shift - 0.5)))
    record(im, i, 234 - slide, 328 + offset, 342, max(0, t - 2), 0.39)
    text(im, 62 - slide, y - 164, name, 55, "display", ink)
    text(im, 65 - slide, y - 106, artist + "  ·  Field Notes", 29, color=ink)
    elapsed = 66 + max(0, t - 2) + 60 * ease((t - 8.36) / 2.67) if not i else max(0, t - 12)
    value = elapsed / duration
    waveform(im, x, y - 10, 445, 50, value, t, ink)
    text(im, 66, y + 58, fmt(elapsed), 23, color=ink)
    text(im, 542, y + 58, "−" + fmt(duration - int(elapsed)), 23, color=ink, anchor="rm")
    px = x + 445 * (value - 0.5)
    if 8 <= t < 12:
        w = 12 + 41 * (ease((t - 8) * 3) - ease((t - 11.25) * 2))
        im = stage.render(t, shift, [lens(px, y - 10, w, 103, w / 2, 0.01, 1.25, False)], source=im)
    else:
        draw.rounded_rectangle((px - 3, y - 39, px + 3, y + 19), 3, ink)
    if intro:
        text(im, x, 84 - 240 * (1 - intro), "Glassloom", 61, "bold", anchor="mm")
        text(im, x, 146 - 240 * (1 - intro), "Liquid Glass for Rust", 33, anchor="mm")
    if outro:
        text(im, x, 949 + 320 * (1 - outro), "glassloom.cloakyard.com", 39, "bold", anchor="mm")
        text(im, x, 1008 + 320 * (1 - outro), "macOS   Windows   Linux   Web", 29, anchor="mm")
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
        # Keep BT.709 in the H.264 stream as well as the MP4 container.
        "-bsf:v",
        "h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1",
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
