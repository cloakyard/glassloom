"""Replay the same press, reversal, re-entry and release as the native Mac toolbar."""
import argparse
from contextlib import nullcontext
import ctypes
import json
from pathlib import Path
import time

import numpy as np
from appearance import animation_session, dark_apps
from desktop import desktop
from window_pixels import client_image, missing_client_band

STEPS = Path(__file__).resolve().parents[2] / "reference/interaction/toolbar-motion.json"


def record(executable, output, theme, animations_enabled):
    with desktop(executable, output, inspect_button="Next,Previous") as (capture, _, _, pointer, _):
        hwnd = capture("initial", "Place Library", 1)
        first = json.loads((output / "observations.json").read_text())["states"][0]
        assert first["dpi"] == 96
        next_button, = [n for n in first["automation"]["controls"] if n["name"] == "Next" and n["role"] == "Button"]
        assert next_button["enabled"]
        x, y, w, h = next_button["rect"]
        cx, cy = round(x+w/2), round(y+h/2)
        width, height = 56, 48
        left, top = cx-width//2, cy-height//2
        times, frames, commands = [], [], []
        now = lambda: time.perf_counter() * 1000
        held = False
        try:
            for step in json.loads(STEPS.read_text()):
                if not animations_enabled():
                    raise RuntimeError("Windows disabled client animations during the toolbar replay")
                event = step["event"]
                pointer(hwnd, cx + step["x"], cy + step["y"], {"down": 2, "up": 4}.get(event, 0), settle=False)
                if event in ("down", "up"):
                    held = event == "down"
                at = now()
                commands.append(dict(phase=step["phase"], ms=at))
                # DWM may return incomplete client bands under load. Keep this pose
                # until it has a complete late sample, and record any extra dwell.
                deadline = at + step["hold"]
                first_frame = len(times)
                while now() < deadline or len(times) == first_frame or times[-1] < deadline - 65:
                    if now() > deadline + 2000:
                        raise RuntimeError("No settled Windows readback for " + step["phase"])
                    if ctypes.windll.user32.GetForegroundWindow() != hwnd:
                        raise RuntimeError("Toolbar window lost foreground")
                    start = now()
                    im = client_image(hwnd, *first["size"])
                    end = now()
                    if not missing_client_band(im):
                        frames.append(np.asarray(im.crop((left, top, left+width, top+height))))
                        times.append((start+end)/2)
                    time.sleep(.004)
        finally:
            if held:
                pointer(hwnd, cx, cy+60, 4)
        finished = now()
        assert capture("returned", "Place Library", 1) == hwnd
        np.savez_compressed(output / "frames.npz", rgb=frames)
        (output / "timeline.json").write_text(json.dumps(dict(commands=commands, end_ms=finished, frames_ms=times, scale=1,
            appearance=theme, clientAreaAnimation=animations_enabled(), width=width, height=height,
            crop=[left, top], size=first["size"]), indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    for theme in ("light", "dark"):
        with dark_apps() if theme == "dark" else nullcontext():
            # Glassloom respects the live client animation preference. A
            # reduced-motion toolbar intentionally keeps its rim stationary.
            with animation_session() as enabled:
                record(args.executable, args.output / theme, theme, enabled)
