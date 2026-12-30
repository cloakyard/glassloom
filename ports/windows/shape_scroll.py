"""Trace actual client readbacks during direct touch on the Windows scroll_glass study.

Run with the foreground desktop free, default motion and 96 DPI.
Both passes restore the original desktop appearance.
"""
import hashlib
import json
from pathlib import Path
import platform
import sys
from time import perf_counter, sleep

from appearance import app_appearance
from desktop import desktop
from touch_input import Finger
from window_pixels import client_image, missing_client_band


def replay(binary, output):
    with desktop(binary, output, arguments=["--shape-scroll"]) as (capture, _, _, pointer, _):
        hwnd = capture("initial", "Glass scroll views", 1)
        finger = Finger(hwnd)
        if finger.user.GetDpiForWindow(hwnd) != 96:
            raise RuntimeError("Expected a 96 DPI desktop")
        pointer(hwnd, 10, 10, 0)
        start = perf_counter()
        events, reads, frames = [], [], {}
        skipped = 0

        def ms():
            return round((perf_counter() - start) * 1000, 3)

        def sample(label):
            nonlocal skipped
            if finger.owner() != finger.pid or finger.user.GetForegroundWindow() != hwnd:
                raise RuntimeError("Lost foreground window")
            before = ms()
            image = client_image(hwnd, 520, 352)
            after = ms()
            if missing_client_band(image):
                skipped += 1
                return
            digest = hashlib.sha256(image.tobytes()).hexdigest()
            if digest not in frames:
                frames[digest] = (len(frames), image)
            reads.append([label, before, after, frames[digest][0]])

        def observe(label, seconds):
            end = perf_counter() + seconds
            while perf_counter() < end:
                sample(label)
                sleep(.008)

        def drag(name, x, dy, stop=False, cancel=False):
            # Six approximately 30 ms updates beginning at a lens center.
            for i in range(7):
                y = 172 + dy * i
                events.append([name, "down" if i == 0 else "move", ms(), x, y])
                finger.move(x, y, delay=.030)
            events.append([name, "cancel" if cancel else "up", ms(), x, y])
            finger.release(cancel=cancel, delay=0)
            if stop:
                observe(name, .160)
                events.append([name, "catch", ms(), x, 172])
                finger.move(x, 172, delay=0)
                with finger.stationary(interval=.016):
                    observe(name + "-held", .280)
                events.append([name, "lift", ms(), x, 172])
                finger.release(delay=0)
            observe(name + "-rest", .55 if stop or cancel else 2.48)
            sample(name + "-end")
            print(name, reads[-1], len(frames), flush=True)

        try:
            sample("start")
            drag("forward", 260, -12)
            drag("reverse", 100, 10)
            drag("catch", 420, -13, stop=True)
            drag("cancel", 260, -10, cancel=True)
        finally:
            finger.cancel_all()
        for digest, (index, image) in frames.items():
            image.save(output / f"frame-{index}.png")
        result = dict(binary=hashlib.sha256(binary.read_bytes()).hexdigest(),
                      windows=platform.version(), arch=platform.machine(), skipped=skipped,
                      events=events, reads=reads, hashes=list(frames))
        (output / "trace.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    binary, root = map(Path, sys.argv[1:])
    for theme in ("light", "dark"):
        with app_appearance(dark=theme == "dark"):
            replay(binary.resolve(), root / theme)
