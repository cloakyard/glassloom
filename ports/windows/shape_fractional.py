"""Observe quarter-point motion of three default lenses on the composited desktop."""
import argparse
import ctypes
from ctypes import wintypes
import hashlib
import json
from pathlib import Path
import platform
from time import perf_counter_ns, sleep

from appearance import app_appearance
from desktop import desktop
from window_pixels import client_image


def capture_series(binary, output, theme, *, ungated):
    flush = ctypes.OleDLL("dwmapi").DwmFlush
    flush.argtypes = []
    dpi = ctypes.windll.user32.GetDpiForWindow
    dpi.argtypes = [wintypes.HWND]
    frames, steps = [], []
    with desktop(binary, output, arguments=["--fractional"]) as (capture, key, _, pointer, _):
        hwnd = capture("initial", "Glass shapes", 1, witness_pixels=[((12, 244), (64, 16, 192))])
        if dpi(hwnd) != 96:
            raise RuntimeError("Expected 96 DPI")
        pointer(hwnd, 10, 10, 0)
        start = perf_counter_ns()

        def ms():
            return round((perf_counter_ns() - start) / 1e6, 4)

        for step in range(33):
            sent = ms()
            if step:
                key(hwnd, ord("C"), settle=0)
            reads = []
            # Do not request a repaint. Save the first observed frame with
            # the new tag, even if its lens pixels have not yet caught up.
            while True:
                before = ms()
                if not ungated:
                    flush()
                flushed = ms()
                image = client_image(hwnd, 520, 352, visible=True)
                end = ms()
                tag = image.getpixel((12, 244))
                reads.append([before, flushed, end, list(tag)])
                if tag == (64, 16 + step * 6, 192):
                    break
                if end - sent > 1500:
                    raise RuntimeError(f"No display update for step {step}: {reads[-3:]}")
            frames.append(image)
            sleep(.080)
            flush()
            settled = client_image(hwnd, 520, 352, visible=True)
            if settled.tobytes() != image.tobytes():
                raise RuntimeError(f"First and settled frame disagree at {step}")
            steps.append(dict(sent=sent, reads=reads, settled=ms(),
                              digest=hashlib.sha256(settled.tobytes()).hexdigest()))
        for index, image in enumerate(frames):
            image.save(output / f"step-{index}.png")
    meta = dict(arch=platform.machine(), windows=platform.version(), theme=theme, dpi=96,
                binary=hashlib.sha256(binary.read_bytes()).hexdigest(), steps=steps)
    if ungated:
        meta["ungated"] = True
    (output / "trace.json").write_text(json.dumps(meta, indent=1) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("root", type=Path)
    parser.add_argument("--ungated", action="store_true",
                        help="Observe without DwmFlush before each first read and reverse theme order")
    args = parser.parse_args()
    for theme in (("dark", "light") if args.ungated else ("light", "dark")):
        with app_appearance(dark=theme == "dark"):
            capture_series(args.executable.resolve(), args.root / theme, theme, ungated=args.ungated)
        print(theme, "33 tagged steps matched independent settled reads", flush=True)
