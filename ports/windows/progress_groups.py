"""Capture the public progress and toolbar examples using real Windows input and UI Automation."""
import argparse
from contextlib import contextmanager, nullcontext
import ctypes
import os
from pathlib import Path
import sys
import time

import numpy as np
from desktop import desktop
from window_pixels import client_image, missing_client_band

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from indicator_motion import sampling_issue

TEAL = (56, 143, 163)


@contextmanager
def animation_session():
    # Match pair_motion::reduced_motion. Some hosted images start with
    # client animations disabled. A stationary capture cannot grade a cycle.
    spi = ctypes.WinDLL("user32", use_last_error=True).SystemParametersInfoW
    spi.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
    spi.restype = ctypes.c_int

    def enabled():
        value = ctypes.c_int()
        if not spi(0x1042, 0, ctypes.byref(value), 0):  # SPI_GETCLIENTAREAANIMATION
            raise ctypes.WinError(ctypes.get_last_error())
        return bool(value.value)

    def set_enabled(wanted):
        # SPI_SETCLIENTAREAANIMATION takes the BOOL by value. No profile
        # write or settings broadcast. Always read back the effective flag.
        if not spi(0x1043, 0, int(wanted), 0):
            raise ctypes.WinError(ctypes.get_last_error())
        if enabled() != wanted:
            raise RuntimeError(f"Windows did not apply client animations={wanted}")

    original = enabled()
    print(f"Initial Windows client animations={original}", flush=True)
    if original:
        yield
        return
    if os.getenv("RUNNER_ENVIRONMENT") != "github-hosted" or os.getenv("GITHUB_ACTIONS") != "true":
        raise RuntimeError("The motion study needs Windows animation effects enabled.")
    try:
        set_enabled(True)
        yield
    finally:
        set_enabled(False)
        print("Restored Windows client animations=False", flush=True)


def record_motion(hwnd, folder, phase, seconds, start):
    times, bars, wheels = [], [], []
    while time.perf_counter() - start < seconds:
        if ctypes.windll.user32.GetForegroundWindow() != hwnd:
            raise RuntimeError("Indicator window lost foreground")
        before = time.perf_counter()
        frame = client_image(hwnd, 360, 340)
        after = time.perf_counter()
        if frame.getpixel((8, 8)) == TEAL and not missing_client_band(frame):
            times.append(1000 * ((before + after) / 2 - start))
            bars.append(np.array(frame.crop((60, 66, 300, 74))))
            wheels.append(np.array(frame.crop((164, 114, 196, 146))))
        time.sleep(.013)
    np.savez_compressed(folder / (phase + ".npz"), ms=times, bar=bars, wheel=wheels)
    return times


def record_waiting(hwnd, folder):
    # Only this continuous animation can be sampled again without replaying
    # input. Keep the entire missed take. Never join windows or score pixels
    # to decide which recording to use.
    rejected = folder / "waiting-rejected.npz"
    rejected.unlink(missing_ok=True)
    for attempt in range(2):
        times = record_motion(hwnd, folder, "waiting", 4.8, time.perf_counter())
        issue = sampling_issue(times)
        if issue is None:
            return
        if attempt:
            raise RuntimeError(f"{folder}: waiting recording failed twice. {issue}")
        (folder / "waiting.npz").replace(rejected)
        print(f"{folder}: {issue}. Recording waiting motion once more.", flush=True)


def indicators(binary, folder):
    with desktop(binary, folder, arguments=["--study"], inspect_controls=True) as (capture, key, _, _, _):
        def snap(name):
            return capture(name, "Glass indicators", 1, witness_pixels=[((8, 8), TEAL), ((352, 332), TEAL)])
        hwnd = snap("initial")
        for index, vk in enumerate((0x24, *map(ord, "12345"), 0x23, ord("6"), 0x24, ord("7"), ord("8"), 0x24)):
            key(hwnd, vk, settle=.65)  # Let the 500 ms numeric fill settle.
            snap(f"frame-{index}")
        for phase, vk in (("known", "2"), ("waiting", "W"), ("reduced", "R"), ("resume", "W"),
                          ("half", "3"), ("restart", "W"), ("finished", 0x23)):
            key(hwnd, ord(vk) if isinstance(vk, str) else vk, settle=.65 if phase == "known" else .12)
            snap(phase)
            if phase == "waiting":
                record_waiting(hwnd, folder)
            elif phase in ("reduced", "resume", "restart"):
                record_motion(hwnd, folder, phase, 1.0, time.perf_counter())


def timers(binary, folder):
    with desktop(binary, folder, arguments=["--study"], inspect_controls=True) as (capture, key, _, _, _):
        def snap(name):
            return capture(name, "Glass indicators", 1, witness_pixels=[((8, 8), TEAL), ((352, 332), TEAL)])
        hwnd = snap("initial")
        key(hwnd, ord("2"), settle=.65)
        snap("known")
        for phase, command in (("up", "T"), ("down", "D"), ("stepped", "S"),
                               ("stepped-again", "S"), ("stepped-third", "S")):
            start = time.perf_counter()
            key(hwnd, ord(command), settle=0)
            record_motion(hwnd, folder, phase, 3.2, start)
            snap(phase)
        key(hwnd, ord("T"))
        time.sleep(.72)
        key(hwnd, ord("3"))
        snap("interrupt")
        record_motion(hwnd, folder, "idle", 2.7, time.perf_counter())
        snap("idle")


def groups(binary, folder, layout):
    uneven, vertical = layout != "pair", layout == "vertical"
    args = (["--uneven-vertical" if vertical else "--uneven", "--study"] if uneven else [])
    bg = (31, 89, 107) if uneven else TEAL
    with desktop(binary, folder, arguments=args, inspect_controls=True) as (capture, _, click, pointer, _):
        def snap(name):
            return capture(name, "Glass toolbar", 1, witness_pixels=[((8, 8), bg)])
        hwnd = snap("joined")
        def at(offset):
            return (160, 160 + offset) if vertical else (160 + offset, 100)
        def press(offset, name):
            click(hwnd, *at(offset))
            pointer(hwnd, 8, 8, 0)
            snap(name)
        if uneven:
            for gap in (-4, 0, 4, 8):
                press(48, f"gap-{gap}")
            # Repeat SwiftUI's hit-last drag paths on the frontmost Increase face.
            for stage, endpoint in (("cancel-drag", 4), ("reentered", 48)):
                pointer(hwnd, *at(30), 2)
                pointer(hwnd, *at(4), 0)
                pointer(hwnd, *at(endpoint), 4)
                pointer(hwnd, 8, 8, 0)
                snap(stage)
            press(-52, "back-to-overlap")
            # 190 pt falls inside both the middle and last circles. SwiftUI dispatches to Increase.
            press(30, "overlap-hit")
            press(0, "reset")
        else:
            press(0, "empty-bridge")
            for gap in (4, 0):
                press(-26, f"closing-{gap}")
            for gap in range(4, 33, 4):
                press(22 + (gap - 4) // 2, f"opening-{gap}")
            for gap in range(28, 7, -4):
                press(-22 - (gap + 4) // 2, f"return-{gap}")


if __name__ == "__main__":
    from appearance import dark_apps

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bin", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    for theme in ("light", "dark"):
        with dark_apps() if theme == "dark" else nullcontext():
            with animation_session():
                indicators(args.bin / "indicators.exe", args.output / f"indicators-{theme}")
                timers(args.bin / "indicators.exe", args.output / f"indicators-{theme}" / "timed")
            for layout in ("pair", "horizontal", "vertical"):
                groups(args.bin / "toolbar.exe", args.output / f"groups-{theme}" / layout, layout)
