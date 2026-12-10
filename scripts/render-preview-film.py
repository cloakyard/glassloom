#!/usr/bin/env python3
"""Edit the Glassloom 0.1 film from recorded renderer pixels and score it at 120 bpm."""
from functools import lru_cache
from io import BytesIO
from pathlib import Path
import subprocess
import tempfile
import wave

import numpy as np
from PIL import Image, ImageCms, ImageDraw, ImageFont

from scroll_metrics import Recording, registration

ROOT = Path(__file__).resolve().parents[1]
CAPTURES = ROOT / "evidence/interaction"
DEST = ROOT / "site/public/media"
W, H, FPS = 1280, 720, 30
PAPER, INK, WHITE, MINT = "#f7f6ef", "#132d30", "#fcfaf2", "#c9efe2"
LANCZOS = Image.Resampling.LANCZOS
SRGB = ImageCms.createProfile("sRGB")


@lru_cache(None)
def font(size, face):
    options = {
        "sans": ("/System/Library/Fonts/HelveticaNeue.ttc", 10, "DejaVuSans.ttf"),
        "italic": ("/System/Library/Fonts/Supplemental/Georgia Italic.ttf", 0, "DejaVuSerif-Italic.ttf"),
        "mono": ("/System/Library/Fonts/Menlo.ttc", 0, "DejaVuSansMono.ttf"),
    }
    path, index, fallback = options[face]
    try:
        return ImageFont.truetype(path, size, index=index)
    except OSError:
        return ImageFont.truetype(fallback, size)


def text(im, xy, words, size, color=INK, face="sans", anchor="lt"):
    ImageDraw.Draw(im).text(xy, words, font=font(size, face), fill=color, anchor=anchor)


@lru_cache(None)
def asset(path):
    with Image.open(ROOT / path) as src:
        rgba = src.convert("RGBA")
        if profile := src.info.get("icc_profile"):
            rgb = ImageCms.profileToProfile(src.convert("RGB"), BytesIO(profile), SRGB)
            rgba = rgb.convert("RGBA")
            rgba.putalpha(src.convert("RGBA").getchannel("A"))
        return rgba


def ease(t):
    t = min(1, max(0, t))
    return t*t*(3-2*t)


def camera(art, center, width, size=(W, H)):
    """Frame a source-pixel region without stretching it."""
    height = width * size[1] / size[0]
    x, y = center
    box = (x-width/2, y-height/2, x+width/2, y+height/2)
    return art.transform(size, Image.Transform.EXTENT, box, Image.Resampling.BICUBIC)


@lru_cache(None)
def lower_scrim():
    alpha = np.clip((np.linspace(0, 1, H) - .47) / .51, 0, 1) ** 1.35
    return Image.fromarray(np.repeat((210*alpha)[:, None], W, axis=1).astype("uint8"))


def crop_frames(source, dimensions, count, start=0):
    cmd = ["ffmpeg", "-v", "error", "-ss", str(start), "-i", str(CAPTURES/source),
           "-an", "-frames:v", str(count), "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as decoder:
        length = dimensions[0]*dimensions[1]*3
        for i in range(count):
            raw = decoder.stdout.read(length)
            if len(raw) != length:
                raise ValueError(f"{source} ended at frame {i} of {count}")
            yield Image.frombytes("RGB", dimensions, raw)
        if decoder.wait():
            raise RuntimeError(f"Could not decode {source}")


def coffee(count):
    # Put the recorded GPUI crop back into its source photograph at the measured
    # scroll offset. Convert the display readback to the photograph's sRGB space.
    register = registration("photo", "light")
    rec = Recording(CAPTURES/"content/photo/light/gpui", "light", register)
    offsets = register(rec.images)
    photo = asset("reference/groups/coffee.png").convert("RGB")
    with Image.open(ROOT/"evidence/macos/swiftui-clear.png") as native:
        transform = ImageCms.buildTransform(BytesIO(native.info["icc_profile"]), SRGB, "RGB", "RGB")
    for i in range(count):
        t = i / FPS
        idx = max(0, np.searchsorted(rec.times, 500*t, side="right")-1)
        y = int(72+2*offsets[idx])
        plate = photo.copy()
        control = ImageCms.applyTransform(Image.fromarray(rec.images[idx]), transform)
        plate.paste(control, (140, y))
        width = 308 + 130*ease(t/3.3)
        # Follow the lens until the bottom of the source photo enters the shot.
        im = camera(plate, (290, min(y+64+.105*width, photo.height-width*H/W/2)), width)
        im.paste((11, 31, 32), (0, 0, W, H), lower_scrim())
        text(im, (55, 515), "Glassloom", 94, WHITE)
        text(im, (58, 624), "Liquid Glass for native Rust apps", 36, WHITE)
        text(im, (1221, 650), "GPUI   /   ½ speed", 22, WHITE, "mono", "rt")
        yield im


def materials(count):
    atlas = asset("evidence/interaction/scroll-glass/regular-rim/charts/light/gpui-strength.webp")
    w, h = atlas.width//7, atlas.height//3
    tiles = [atlas.crop((i%7*w, i//7*h, (i%7+1)*w, (i//7+1)*h)).convert("RGB") for i in range(21)]
    for i in range(count):
        t = i/FPS
        index = round(10*ease((t-.65)/1.45) + 10*ease((t-2.95)/1.45))
        im = Image.new("RGB", (W, H), INK)
        # The split leaves almost all of the lens visible at small screen sizes.
        panel = camera(tiles[index], (w*.5,h*.5), 490+26*ease(t/5), (850,720))
        im.paste(panel, (430, 0))
        text(im, (54, 133), "Glass strength", 36, MINT)
        preset = "Clear" if index < 5 else "Regular" if index < 15 else "Frosted"
        text(im, (50, 209), preset, 94, WHITE, "italic")
        text(im, (56, 362), f"{index*5}%", 64, WHITE)
        draw = ImageDraw.Draw(im)
        for tick in range(21):
            x = 58+17*tick
            tick_height = 37 if tick % 5 == 0 else 20
            draw.rectangle((x, 497-tick_height, x+3, 497), fill=MINT if tick <= index else "#52736d")
        text(im, (55, 584), "GlassSurface::at_strength", 25, MINT, "mono")
        text(im, (55, 625), f"({index/20:.2f}, px(22.))", 26, WHITE, "mono")
        yield im


def switches(count):
    start = .6
    frames = crop_frames("switch/light.mp4", (664,312), count, start)
    for i, src in enumerate(frames):
        t = i/FPS + start
        phase = "Press." if t < 44/FPS else "Drag." if t < 88/FPS else "Reverse." if t < 132/FPS else "Release."
        im = Image.new("RGB", (W,H), src.getpixel((11,75)))
        text(im, (W//2, 73), phase, 101, WHITE, "italic", "mt")
        for x, left, name in [(320,8,"SwiftUI"), (960,336,"Glassloom")]:
            panel = src.crop((left,72,left+320,280)).resize((550,358), LANCZOS)
            im.paste(panel, (x-275, 189))
            text(im, (x, 553), name, 37, WHITE, anchor="mt")
        ImageDraw.Draw(im).line((640, 239, 640, 496), fill="#9bc4c8", width=1)
        text(im, (640,646), "Paired macOS captures   /   ½ speed", 22, WHITE, "mono", "mt")
        yield im


def toolbar(count, stripes=False):
    if stripes:
        frames = crop_frames("refraction/scroll/light.mp4", (664,184), count, .3)
        box = (336,48,656,176)
    else:
        frames = crop_frames("group-motion/retarget/dark.mp4", (640,244), count)
        box = (320,42,640,170)
    for src in frames:
        im = Image.new("RGB", (W,H), PAPER)
        panel = src.crop(box)
        # Both recordings use a 320 by 128 crop and centered toolbar.
        # A hard cut keeps the symbols in register as the backdrop changes.
        im.paste(panel.resize((W,512), LANCZOS), (0,0))
        text(im, (55,560), "Bend the stripes." if stripes else "A bridge of glass.", 70, INK, "italic")
        text(im, (1225,658), "GPUI   /   ½ speed" if stripes else "GPUI   /   ¼ speed", 21, INK, "mono", "rt")
        yield im


def desktops(count):
    scenes = [("macOS","light/gpui"), ("Linux","linux/light/wayland-2"), ("Windows","windows/light")]
    for i in range(count):
        pos, local = divmod(i, 2*FPS)
        name, folder = scenes[pos]
        im = Image.new("RGB", (W,H), PAPER)
        text(im, (55,120), "One Rust", 91)
        text(im, (53,229), "window.", 96, INK, "italic")
        text(im, (59,408), "Library Settings", 35)
        text(im, (61,467), "Toggle · Picker · Slider", 27)
        # Cut on the same profile edit in each OS. These are real window stills.
        step = "opened" if local < 24 else "edited"
        screen = asset(f"evidence/interaction/library-settings/{folder}/{step}.png")
        width = 691
        window = screen.resize((width, round(width*screen.height/screen.width)), LANCZOS)
        x, y = 550, 329-window.height//2
        draw = ImageDraw.Draw(im)
        draw.rounded_rectangle((x-9,y-9,x+width+9,y+window.height+9),radius=14,fill="#dbe5df")
        im.paste(window, (x,y), window)
        draw.line((57,573,1222,573), fill="#bacac4", width=2)
        for j, (system, _) in enumerate(scenes):
            x = 60+390*j
            if system == name:
                draw.line((x,573,x+192,573), fill="#187368", width=6)
            text(im, (x,605), system, 33, INK if j == pos else "#62726d")
        yield im


def closing(count):
    art = asset("site/src/assets/glass-study.webp")
    for i in range(count):
        im = Image.new("RGB", (W,H), INK)
        u = ease(i/(count-1))
        width = round(762-67*u)
        slab = art.resize((width,round(width*art.height/art.width)), LANCZOS)
        im.paste(slab,(round(581+42*u),round(74+14*u)),slab)
        text(im, (54,117), "Glassloom", 109, WHITE)
        text(im, (59,270), "Liquid Glass for Rust.", 49, MINT, "italic")
        text(im, (60,381), "GPUI  /  MIT  /  0.1 preview", 25, WHITE, "mono")
        ImageDraw.Draw(im).line((60,543,1220,543), fill="#557672", width=2)
        text(im, (59,586), "glassloom.cloakyard.com", 51, WHITE)
        yield im


def soundtrack(path, duration):
    """Original stereo score. Tune a short struck-glass motif over a quiet pulse."""
    rate = 48000
    mix = np.zeros((round(duration*rate), 2))
    rng = np.random.default_rng(41)

    def add(start, wave, pan=0.0):
        pos = round(start*rate)
        length = min(len(wave), len(mix)-pos)
        if length > 0:
            gains = np.sqrt([(1-pan)/2,(1+pan)/2])
            mix[pos:pos+length] += wave[:length,None]*gains

    def chime(start, midi, volume, pan):
        t = np.arange(2*rate)/rate
        omega = 2*np.pi * 440 * 2**((midi-69)/12) * t
        struck = np.sin(omega)*np.exp(-3.4*t) + .35*np.sin(2.71*omega)*np.exp(-8*t)
        note = volume * struck * (1-np.exp(-160*t)) * np.minimum(1,(2-t)*12)
        add(start, note, pan)
        add(start+.1875, note*.16, -pan)

    roots = (50, 50, 53, 55, 50, 57, 55, 50, 53, 55, 57, 55, 50, 50)
    for bar, root in enumerate(roots):
        start = bar*2
        t = np.arange(2*rate)/rate
        f = 440*2**((root-69)/12)
        pad = .085*(np.sin(2*np.pi*f*t)+.38*np.sin(2*np.pi*1.5*f*t))
        add(start,pad * np.minimum(1,t/.09) * np.minimum(1,(2-t)/.28))
        if 1 <= bar < 12:
            for beat in (0,1):
                t = np.arange(round(.27*rate))/rate
                kick = np.sin(2*np.pi*(49*t+1.8*(1-np.exp(-21*t))))
                add(start+beat,.19*kick*np.exp(-16*t)*np.minimum(1,t/.006))
            for tick in (.25,.75,1.25,1.75):
                t = np.arange(round(.07*rate))/rate
                noise = rng.uniform(-1,1,len(t))
                add(start+tick, .043*np.diff(noise,prepend=0)*np.exp(-80*t)*np.minimum(1,t/.004),.32)
        if bar < 12:
            for delay, interval, pan in ((0,12,-.28),(.75,19,.25),(1.5,16,-.1)):
                chime(start+delay,root+interval,.20,pan)
    for time, pitch in ((9.65,82),(10.37,86),(11.83,82),(13.30,79),(16.5,83),(24,74),(24.5,81),(25,86)):
        chime(time,pitch,.24,.18)
    mix *= .76 / np.max(abs(mix))
    with wave.open(str(path),"wb") as out:
        out.setparams((2,2,rate,0,"NONE","not compressed"))
        out.writeframes(np.rint(mix*32767).astype("<i2").tobytes())


def main():
    DEST.mkdir(exist_ok=True)
    scenes = [(120, coffee, ()), (165, materials, ()), (135, switches, ()), (75, toolbar, ()),
              (45, toolbar, (True,)), (180, desktops, ()), (120, closing, ())]
    with tempfile.TemporaryDirectory() as tmp:
        audio = Path(tmp)/"score.wav"
        soundtrack(audio, sum(n for n,_,_ in scenes)/FPS)
        output = Path(tmp)/"preview.mp4"
        cmd = ["ffmpeg","-v","error","-y","-f","rawvideo","-pixel_format","rgb24","-video_size",f"{W}x{H}",
               "-framerate",str(FPS),"-i","pipe:0","-i",str(audio),"-c:v","libx264","-crf","18",
               "-pix_fmt","yuv420p","-vf","scale=out_color_matrix=bt709","-colorspace","bt709","-color_primaries","bt709",
               "-color_trc","iec61966-2-1","-c:a","aac","-b:a","144k","-movflags","+faststart",str(output)]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
            for count, scene, args in scenes:
                for i, frame in enumerate(scene(count,*args)):
                    if scene is coffee and i == 40:
                        frame.save(Path(tmp)/"poster.webp",quality=89)
                    encoder.stdin.write(frame.tobytes())
            encoder.stdin.close()
            if encoder.wait():
                raise RuntimeError("Video encoding failed")
        (DEST/"glassloom-0.1-preview.mp4").write_bytes(output.read_bytes())
        (DEST/"glassloom-0.1-poster.webp").write_bytes((Path(tmp)/"poster.webp").read_bytes())


if __name__ == "__main__":
    main()
