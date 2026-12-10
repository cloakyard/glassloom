"""Replay a held toolbar press using real X11 or Wayland pointer events."""
import io
import json
import subprocess
import time
from pathlib import Path

import numpy as np
from PIL import Image
from pointer_fixture import fixture_pointer, snapshot


def record(backend, scale, geometry, rect, previous_rect, out, theme):
    target = geometry()
    x, y, width, height = rect
    cx, cy = round(x+width/2), round(y+height/2)
    left, top = cx-28, cy-24
    w, h = 56*scale, 48*scale
    crop = [left*scale, top*scale]
    if backend == "x11":
        command = ["import", "-window", target, "-crop", f"{w}x{h}+{crop[0]}+{crop[1]}",
                   "+repage", "-depth", "8", "ppm:-"]
    else:
        position = json.loads(target)
        command = ["grim", "-t", "ppm", "-g", f"{position['x']+left},{position['y']+top} 56x48", "-"]

    def origin():
        if backend == "wayland":
            return geometry()
        return subprocess.check_output(["xdotool", "getwindowgeometry", "--shell", target], text=True)

    original = origin()
    expected = (36, 36, 38) if theme == "dark" else (246, 246, 248)
    for _ in range(25):
        snapshot(backend, target, str(out/"initial.png"))
        with Image.open(out/"initial.png") as full:
            size = full.size
            if full.convert("RGB").getpixel((8*scale, 47*scale)) == expected:
                break
        time.sleep(.12)
    else:
        raise RuntimeError("Library did not paint the requested appearance")
    clock = lambda: time.monotonic_ns()/1_000_000
    recipe = Path(__file__).resolve().parents[2]/"reference/interaction/toolbar-motion.json"
    frames, times, commands = [], [], []
    with fixture_pointer(backend, scale, target) as pointer:
        held = False
        try:
            for step in json.loads(recipe.read_text()):
                if step["event"] in ("move", "drag"):
                    pointer("move", cx+step["x"], cy+step["y"], delay=0)
                else:
                    held = step["event"] == "down"
                    pointer("press" if held else "release", delay=0)
                start = clock()
                commands.append(dict(phase=step["phase"], ms=start))
                while clock()-start < step["hold"]:
                    begin = clock()
                    data = subprocess.check_output(command)
                    end = clock()
                    with Image.open(io.BytesIO(data)) as crop_image:
                        assert crop_image.size == (w, h), (backend, crop_image.size, w, h)
                        image = np.asarray(crop_image.convert("RGB"))
                        frames.append(image)
                    times.append((begin+end)/2)
                    time.sleep(.004)
                glyph = frames[-1][13*scale:35*scale, 18*scale:38*scale].mean(axis=2)
                yy, xx = np.where(glyph < 97 if theme == "light" else glyph > 161)
                assert len(xx) and np.ptp(xx)+1 <= 10*scale and np.ptp(yy)+1 <= 16*scale, (backend, step["phase"], "obscured chevron")
                assert origin() == original, (backend, "window moved")
        finally:
            if held:
                pointer("release")
    snapshot(backend, target, str(out/"returned.png"))
    np.savez_compressed(out/"frames.npz", rgb=frames)
    (out/"timeline.json").write_text(json.dumps(dict(backend=backend, appearance=theme,
        width=w, height=h, size=size, scale=scale, crop=crop, button_rect_pt=rect, previous_rect_pt=previous_rect,
        commands=commands, frames_ms=times), indent=2)+"\n")
    (out/"observations.json").write_text(json.dumps(dict(states=[dict(state="initial"), dict(state="returned")]))+"\n")

if __name__ == "__main__":
    import struct
    import sys
    # A single transparent ARGB pixel in Xcursor format. The isolated compositor
    # still delivers the complete pointer path, including while a button is down.
    theme = Path(sys.argv[1])
    cursors = theme/"GlassloomCapture/cursors"
    cursors.mkdir(parents=True, exist_ok=True)
    image_type = 0xfffd0002
    file_header = struct.pack("<4sIII", b"Xcur", 16, 0x10000, 1)
    toc = struct.pack("<III", image_type, 24, 28)
    image = struct.pack("<10I", 36, image_type, 24, 1, 1, 1, 0, 0, 0, 0)
    (cursors/"left_ptr").write_bytes(file_header+toc+image)
    for name in ("default", "arrow", "pointer", "hand1", "hand2", "text", "xterm"):
        (cursors/name).symlink_to("left_ptr")
    for name in ("default", "Adwaita"):
        (theme/name).symlink_to("GlassloomCapture")
