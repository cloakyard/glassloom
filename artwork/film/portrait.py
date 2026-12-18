"""18-second mobile cut. Recompose each shot at 9:16 using the original captures."""

from functools import lru_cache
from pathlib import Path
import subprocess
import wave

import numpy as np
from PIL import Image, ImageDraw

from transport import face

WIDTH, HEIGHT = 720, 1280
NIGHT, AQUA, LILAC = "#090922", "#70f4ee", "#c3c4ef"
# Start times in the full arrangement and clip lengths in seconds.
EDIT = [(0, 4), (7, 3), (12, 3), (26, 4), (40, 4)]


def center(im, y, title, size, bold=False, color="white"):
    draw = ImageDraw.Draw(im)
    font = face(size, bold)
    if font.getlength(title) > WIDTH - 42:
        raise ValueError(f"Portrait title overflows: {title}")
    draw.text((WIDTH // 2, y), title, anchor="mm", font=font, fill=color)


def title(plates, index, *, last=False):
    im = Image.new("RGB", (WIDTH, HEIGHT), NIGHT)
    with Image.open(plates / f"{index}.jpg") as src:
        band = src.resize((850, 478), Image.Resampling.BILINEAR)
    im.paste(band, (-65, 388))
    center(im, 168, "Glassloom", 99, True)
    center(im, 274, "Liquid Glass for Rust", 47)
    if last:
        center(im, 966, "glassloom.cloakyard.com", 44, True)
        center(im, 1044, "crates.io/crates/glassloom", 38, color=LILAC)
    else:
        center(im, 965, "Three buttons.", 58, True)
        center(im, 1048, "One surface.", 58, True, AQUA)
    return im


@lru_cache(None)
def timings(gpu, first, second, latency1, latency2):
    im = Image.new("RGB", (WIDTH, HEIGHT), NIGHT)
    draw = ImageDraw.Draw(im)
    center(im, 204, f"{round(100*(1-second/first))}% less", 115, True, AQUA)
    center(im, 324, "GPU time at p95", 65, True)
    center(im, 422, f"{gpu}   /   Metal", 36, color=LILAC)
    for y, name, value, fill in ((550, "24 buttons", first, "#a7a5ff"), (715, "3 shared rows", second, AQUA)):
        draw.text((59, y), name, anchor="lt", font=face(40), fill="white")
        draw.text((661, y), f"{value:.2f} ms", anchor="rt", font=face(40, True), fill="white")
        draw.rounded_rectangle((59, y+66, 661, y+97), 15, fill="#282547")
        draw.rounded_rectangle((59, y+66, 59+round(602*value/first), y+97), 15, fill=fill)
    center(im, 924, "4K drawable · 120 Hz requested", 36)
    center(im, 995, "Update to screen at p95", 34, color=LILAC)
    center(im, 1054, f"{latency1:.2f} ms  →  {latency2:.2f} ms", 39, True)
    return im


def shots(plates, fps, decode, switch, measurements):
    for i in range(4 * fps):
        yield title(plates, i)
    for plate in decode(3, 3 * fps):
        # The whole native zoom control fits here, including both end stops.
        im = Image.new("RGB", (WIDTH, HEIGHT), NIGHT)
        im.paste(plate.crop((780, 525, 1304, 1049)).resize((720, 720)), (0, 244))
        center(im, 164, "GlassSlider", 79, True)
        center(im, 1044, "Fieldwork   /   macOS Metal", 39, color=LILAC)
        yield im
    for i in range(3 * fps):
        im = Image.new("RGB", (WIDTH, HEIGHT), NIGHT)
        center(im, 121, "GlassSwitch", 76, True)
        for y, app, name in ((262, "gpui", "Glassloom"), (748, "swiftui", "SwiftUI")):
            center(im, y-56, name, 37, color=LILAC)
            sample = Image.fromarray(switch(app).at("press-again", i * 500 / fps - 190))
            im.paste(sample.resize((560, 364), Image.Resampling.LANCZOS), (80, y))
        center(im, 1162, "macOS   /   ½ speed", 31, color=LILAC)
        yield im
    gpu, a, b = measurements()
    chart = timings(gpu, a["gpu_p95_ms"], b["gpu_p95_ms"], a["latency_p95_ms"], b["latency_p95_ms"])
    for i in range(4 * fps):
        yield chart
    for i in range(4 * fps):
        yield title(plates, 120 - round(i / 2), last=True)


def render(destination, plates, score, fps, decode, switch, measurements):
    with wave.open(str(score)) as mix:
        rate = mix.getframerate()
        soundtrack = np.frombuffer(mix.readframes(mix.getnframes()), "<i2").reshape(-1, 2)
    cuts = []
    for start, length in EDIT:
        part = soundtrack[start*rate:(start+length)*rate].astype(float)
        ramp = np.linspace(0, 1, rate // 80)[:, None]
        part[:len(ramp)] *= ramp
        part[-len(ramp):] *= ramp[::-1]
        cuts.append(part.astype("<i2"))
    audio = Path(score).with_name("short.wav")
    with wave.open(str(audio), "wb") as out:
        out.setparams((2, 2, rate, 0, "NONE", "not compressed"))
        out.writeframes(np.concatenate(cuts).tobytes())
    command = [
        "ffmpeg", "-v", "error", "-n", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{WIDTH}x{HEIGHT}",
        "-r", str(fps), "-i", "-", "-i", audio, "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
        "-pix_fmt", "yuv420p", "-vf", "scale=out_color_matrix=bt709", "-colorspace", "bt709",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart", destination,
    ]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        for count, im in enumerate(shots(plates, fps, decode, switch, measurements), 1):
            encoder.stdin.write(im.tobytes())
        encoder.stdin.close()
        if encoder.wait() or count != sum(length for _, length in EDIT) * fps:
            raise RuntimeError("Incomplete portrait film")
