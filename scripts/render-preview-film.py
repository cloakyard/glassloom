#!/usr/bin/env python3
"""Render the 0.1 developer preview from the tracked captures with Pillow, NumPy and FFmpeg."""
from functools import lru_cache
from pathlib import Path
import subprocess
import tempfile
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[1]
CAPTURES = ROOT / "evidence/interaction"
DEST = ROOT / "site/public/media"
W, H, FPS = 1280, 720, 30
PAPER, INK, MUTED = "#f8f8f5", "#182325", "#4d605f"
NIGHT, WHITE = "#11292b", "#f0f6ee"
LANCZOS = Image.Resampling.LANCZOS


@lru_cache(None)
def font(size):
    for name in ("/System/Library/Fonts/HelveticaNeue.ttc", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    raise RuntimeError("Install Helvetica Neue or DejaVu Sans")


def label(im, xy, text, size, color=INK, anchor="la"):
    draw = ImageDraw.Draw(im)
    draw.text(xy, text, fill=color, font=font(size), anchor=anchor)


@lru_cache(None)
def asset(path):
    with Image.open(ROOT / path) as im:
        return im.convert("RGBA")


def place(im, art, x, y, width):
    new = art.resize((width, round(width * art.height / art.width)), LANCZOS)
    im.paste(new, (x, y), new if new.mode == "RGBA" else None)


def base(dark=False):
    im = Image.new("RGB", (W, H), NIGHT if dark else PAPER)
    fg = WHITE if dark else INK
    name = "dark" if dark else "light"
    place(im, asset(f"site/public/brand/glassloom-{name}.webp"), 57, 40, 44)
    label(im, (113, 43), "Glassloom", 28, fg)
    label(im, (W-60, 48), "0.1 developer preview", 22, fg, "ra")
    return im


def title(im, lines, x, y, size=68, color=INK):
    for i, line in enumerate(lines):
        label(im, (x, y + i * (size + 4)), line, size, color)


def ease(t):
    t = min(1, max(0, t))
    return t*t*(3-2*t)


def opening(n):
    frame = base()
    title(frame, ["Liquid Glass", "for Rust apps."], 58, 220, 82)
    label(frame, (62, 435), "Native controls built with GPUI.", 32, MUTED)
    art = asset("site/src/assets/glass-study.webp")
    for i in range(n):
        progress = ease(i / (n - 1))
        im = frame.copy()
        place(im, art, 570-int(9*progress), 139-int(5*progress), 670+int(20*progress))
        yield im


def strength(n):
    frame = base()
    title(frame, ["Set the glass", "strength."], 58, 200, 67)
    label(frame, (62, 401), "One surface, from clear", 31, MUTED)
    label(frame, (62, 442), "through regular to frosted.", 31, MUTED)
    atlas = asset("evidence/interaction/scroll-glass/regular-rim/charts/light/gpui-strength.webp")
    tw, th = atlas.width // 7, atlas.height // 3
    tiles = [atlas.crop((j%7*tw, j//7*th, (j%7+1)*tw, (j//7+1)*th)).resize((650,359), LANCZOS) for j in range(21)]
    for i in range(n):
        t = i / FPS
        index = round(10*ease((t-.65)/1.75) + 10*ease((t-3.1)/1.75))
        im = frame.copy()
        im.paste(tiles[index], (568,145))
        draw = ImageDraw.Draw(im)
        draw.line((590,558,1194,558), fill="#a9b8b2", width=3)
        x = 590 + round(604 * index / 20)
        draw.line((590,558,x,558), fill="#246b67", width=4)
        draw.ellipse((x-8,550,x+8,566), fill="#14645f")
        for j, name in enumerate(["Clear","Regular","Frosted"]):
            label(im, (590+302*j,583), name, 24, INK, ["la","ma","ra"][j])
        yield im


def comparison(n, source, size, crops, title_text, subtitle, speed, dark=False):
    frame = base(dark)
    fg = WHITE if dark else INK
    label(frame, (60,130), title_text, 66, fg)
    label(frame, (62,224), subtitle, 30, "#b9cfca" if dark else MUTED)
    x0, y0, x1, y1 = crops[0]
    width = 542
    height = round(width * (y1-y0) / (x1-x0))
    top = max(292, 296 + (271-height)//2)
    for x, caption in [(62,"SwiftUI"),(676,"Glassloom · GPUI")]:
        label(frame, (x, top+height+13), caption, 25, fg)
    label(frame, (1218,665), speed, 20, "#b9cfca" if dark else MUTED, "ra")
    cmd = ["ffmpeg","-v","error","-i",str(CAPTURES/source),"-an","-vf",f"fps={FPS}",
           "-frames:v",str(n),"-f","rawvideo","-pix_fmt","rgb24","pipe:1"]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as decoder:
        for _ in range(n):
            data = decoder.stdout.read(size[0]*size[1]*3)
            src = Image.frombytes("RGB",size,data)
            im = frame.copy()
            for x, box in zip((62,676),crops):
                im.paste(src.crop(box).resize((width,height), LANCZOS), (x,top))
            yield im
        if decoder.wait():
            raise RuntimeError(f"Could not decode {source}")


def desktops(n):
    frame = base()
    label(frame, (60,131), "One settings window, three desktops.", 61)
    label(frame, (62,219), "Profile, toggle, picker and slider from the same Rust example.", 30, MUTED)
    captures = [("macOS", "light/gpui"), ("Linux · Wayland", "linux/light/wayland-2"), ("Windows", "windows/light")]
    for i in range(n):
        im = frame.copy()
        for j, (name, folder) in enumerate(captures):
            x = 60 + 397*j
            blend = ease((i/FPS-1.1-.24*j)/.42)
            prefix = f"evidence/interaction/library-settings/{folder}/"
            before, after = asset(prefix+"opened.png"), asset(prefix+"edited.png")
            window = Image.blend(before, after, blend)
            fitted = ImageOps.contain(window,(365,222),LANCZOS)
            im.paste(fitted,(x+(365-fitted.width)//2,399-fitted.height//2),fitted)
            label(im, (x+182,550), name, 27, INK, "ma")
        yield im


def closing(n):
    frame = base(True)
    title(frame, ["Build with", "Glassloom."], 60, 189, 80, WHITE)
    label(frame, (64,414), "Explore the Rust guide and the native comparisons.", 29, "#c3d6d0")
    label(frame, (63,561), "glassloom.cloakyard.com", 40, WHITE)
    art = asset("site/src/assets/glass-study.webp")
    for i in range(n):
        im = frame.copy()
        place(im, art, 773, 206-int(8*ease(i/(n-1))), 465)
        yield im


def soundtrack(path, lengths):
    # An original, restrained glass chime marks each edit. No sampled audio.
    rate = 48000
    samples = np.zeros(round(sum(lengths)/FPS*rate))
    start = 0
    for length, pitches in zip(lengths, ((50,57,64),(54,61,69),(57,64,71),(52,59,66),(55,62,69),(50,57,66),(50,57,62))):
        for delay, pitch in zip((.12,.35,.65),pitches):
            t = np.arange(round(2.4*rate))/rate
            freq = 440 * 2**((pitch-69)/12)
            tone = np.sin(2*np.pi*freq*t) + .18*np.sin(2*np.pi*freq*2.01*t)
            envelope = (1-np.exp(-t/.024))*np.exp(-t/.59)*np.minimum(1,(2.4-t)/.08)
            offset = round((start/FPS+delay)*rate)
            samples[offset:offset+len(t)] += .10*tone*envelope
        start += length
    with wave.open(str(path),"wb") as out:
        out.setparams((1,2,rate,0,"NONE","not compressed"))
        out.writeframes(np.rint(samples*32767).astype("<i2").tobytes())


def main():
    DEST.mkdir(exist_ok=True)
    scenes = [
        (114,opening,()), (180,strength,()),
        (213,comparison,("switch/light.mp4",(664,312),((8,72,328,280),(336,72,656,280)),
                         "A switch that stretches.", "Press, drag across the track, then release.", "macOS capture  /  half speed")),
        (167,comparison,("group-motion/retarget/dark.mp4",(640,244),((0,42,320,170),(320,42,640,170)),
                         "Two buttons share a surface.", "The bridge widens as the buttons approach.", "macOS capture  /  quarter speed",True)),
        (146,comparison,("refraction/scroll/light.mp4",(664,184),((8,48,328,176),(336,48,656,176)),
                         "Light bends at the rim.", "Follow the stripes behind the stationary controls.", "macOS capture  /  half speed")),
        (147,desktops,()), (123,closing,()),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        audio = Path(tmp)/"score.wav"
        soundtrack(audio, [n for n,_,_ in scenes])
        output = Path(tmp)/"preview.mp4"
        cmd = ["ffmpeg","-v","error","-y","-f","rawvideo","-pixel_format","rgb24","-video_size",f"{W}x{H}",
               "-framerate",str(FPS),"-i","pipe:0","-i",str(audio),"-c:v","libx264","-crf","17",
               "-pix_fmt","yuv420p","-vf","scale=out_color_matrix=bt709","-colorspace","bt709","-color_primaries","bt709",
               "-color_trc","iec61966-2-1","-c:a","aac","-b:a","112k","-movflags","+faststart",str(output)]
        last = None
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
            for length, generate, args in scenes:
                previous = last
                for i, frame in enumerate(generate(length,*args)):
                    if generate is opening and i == 45:
                        frame.save(DEST/"glassloom-0.1-poster.webp", quality=88)
                    last = frame
                    if previous is not None and i < 8:
                        frame = Image.blend(previous, frame, ease((i+1)/8))
                    encoder.stdin.write(frame.tobytes())
            encoder.stdin.close()
            if encoder.wait():
                raise RuntimeError("Video encoding failed")
        (DEST/"glassloom-0.1-preview.mp4").write_bytes(output.read_bytes())


if __name__ == "__main__":
    main()
