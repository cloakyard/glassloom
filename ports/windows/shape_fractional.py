"""Observe quarter-point motion of three default lenses on the composited desktop."""
import argparse
from concurrent.futures import ThreadPoolExecutor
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


class Timing(ctypes.Structure):
    """Packed DWM_TIMING_INFO (dwmapi.h). Window-specific queries are unsupported."""
    _layout_ = "ms"
    _pack_ = 1
    _fields_ = [
        ("size", ctypes.c_uint32),
        ("refresh_rate", ctypes.c_uint32 * 2), ("period", ctypes.c_uint64),
        ("compose_rate", ctypes.c_uint32 * 2), ("vblank", ctypes.c_uint64),
        ("refresh", ctypes.c_uint64), ("dx_refresh", ctypes.c_uint32),
        ("compose", ctypes.c_uint64), ("frame", ctypes.c_uint64),
        ("dx_present", ctypes.c_uint32), ("refresh_frame", ctypes.c_uint64),
        ("submitted", ctypes.c_uint64), ("dx_submitted", ctypes.c_uint32),
        ("confirmed", ctypes.c_uint64), ("dx_confirmed", ctypes.c_uint32),
        ("refresh_confirmed", ctypes.c_uint64), ("dx_refresh_confirmed", ctypes.c_uint32),
        ("late", ctypes.c_uint64), ("outstanding", ctypes.c_uint32),
        ("displayed", ctypes.c_uint64), ("display_time", ctypes.c_uint64),
        ("unused", ctypes.c_uint64 * 19),
    ]


def compositor():
    """Bracket each BitBlt with global compositor counters on the command clock."""
    timing = Timing(ctypes.sizeof(Timing))
    query = ctypes.OleDLL("dwmapi").DwmGetCompositionTimingInfo
    query.argtypes = [wintypes.HWND, ctypes.POINTER(Timing)]
    frequency, origin = ctypes.c_int64(), ctypes.c_int64()
    if not ctypes.windll.kernel32.QueryPerformanceFrequency(ctypes.byref(frequency)):
        raise ctypes.WinError()
    if not ctypes.windll.kernel32.QueryPerformanceCounter(ctypes.byref(origin)):
        raise ctypes.WinError()
    start = perf_counter_ns()

    def stamp(tick):
        return round((tick - origin.value) * 1000 / frequency.value, 4) if tick else None

    def sample():
        query(None, ctypes.byref(timing))
        return [timing.frame, stamp(timing.compose), timing.confirmed,
                timing.displayed, stamp(timing.display_time), timing.refresh, stamp(timing.vblank)]

    return start, sample


def sweep(hwnd, key, flush, frames, hz):
    """Send keys independently of the compositor. Never block the sender on a read."""
    key(hwnd, ord("C"))  # wrap from 32 to the start
    flush()
    if client_image(hwnd, 520, 352, visible=True).tobytes() != frames[0].tobytes():
        raise RuntimeError("Sweep did not reset to the initial pose")
    start, sample = compositor()

    def ms():
        return round((perf_counter_ns() - start) / 1e6, 4)

    def send():
        commands = []
        for step in range(1, len(frames)):
            sleep(max(0, (step * 1000 / hz - ms()) / 1000))
            before = ms()
            key(hwnd, ord("C"), settle=0)
            commands.append([before, ms()])
        return commands

    reads, clocks = [], []
    with ThreadPoolExecutor(max_workers=1) as pool:
        worker = pool.submit(send)
        while True:
            initial = sample()
            before = ms()
            image = client_image(hwnd, 520, 352, visible=True)
            end = ms()
            clocks.append([initial, sample()])
            tag = image.getpixel((12, 244))
            reads.append([before, end, list(tag), hashlib.sha256(image.tobytes()).hexdigest()])
            if worker.done() and tag == (64, 208, 192):
                break
            if end > 3000:
                worker.result()
                raise RuntimeError(f"Sweep failed to finish at {hz} Hz")
        commands = worker.result()
    sleep(.080)
    flush()
    last = client_image(hwnd, 520, 352, visible=True)
    return dict(hz=hz, commands=commands, reads=reads, clocks=clocks, settled=ms(),
                digest=hashlib.sha256(last.tobytes()).hexdigest())


def capture_series(binary, output, theme, *, ungated, first="x", continuous=False, horizontal=False):
    flush = ctypes.OleDLL("dwmapi").DwmFlush
    flush.argtypes = []
    dpi = ctypes.windll.user32.GetDpiForWindow
    dpi.argtypes = [wintypes.HWND]
    frames, steps = [], []
    arguments = ["--fractional"]
    if horizontal:
        arguments.append("--horizontal-split")
    if first != "x":
        arguments.append(f"--first-{first}")
    with desktop(binary, output, arguments=arguments) as (capture, key, _, pointer, _):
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
        if continuous:
            sweeps = [sweep(hwnd, key, flush, frames, hz) for hz in (30, 60, 60, 30)]
        for index, image in enumerate(frames):
            image.save(output / f"step-{index}.png")
    meta = dict(arch=platform.machine(), windows=platform.version(), theme=theme, dpi=96,
                binary=hashlib.sha256(binary.read_bytes()).hexdigest(), steps=steps)
    if ungated:
        meta["ungated"] = True
    if continuous:
        meta.update(first=first, sweeps=sweeps, horizontalSplit=horizontal)
    (output / "trace.json").write_text(json.dumps(meta, indent=1) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("root", type=Path)
    parser.add_argument("--ungated", action="store_true",
                        help="Observe without DwmFlush before each first read and reverse theme order")
    parser.add_argument("--matrix", action="store_true",
                        help="Rotate paths across all three backdrops and follow with timed sweeps")
    parser.add_argument("--horizontal-split", action="store_true",
                        help="Rotate the color boundary through each lens center")
    args = parser.parse_args()
    if args.horizontal_split and not args.matrix:
        parser.error("--horizontal-split requires --matrix")
    for theme in (("dark", "light") if args.ungated else ("light", "dark")):
        with app_appearance(dark=theme == "dark"):
            for first in (("x", "y", "xy") if args.matrix else ("x",)):
                root = args.root / first if args.matrix else args.root
                capture_series(args.executable.resolve(), root / theme, theme, ungated=args.ungated,
                               first=first, continuous=args.matrix, horizontal=args.horizontal_split)
                print(theme, first, "33 tagged steps matched independent settled reads", flush=True)
