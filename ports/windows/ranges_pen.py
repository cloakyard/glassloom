"""Inject a synthetic Win32 pen into one foreground ranges example."""
import argparse
import ctypes
from ctypes import wintypes as w
import json
import os
from pathlib import Path
import sys
import time

from range_automation import Ranges
from desktop import desktop
from touch_input import pen_device, DOWN, UPDATE, UP, CANCELLED, IN_RANGE, IN_CONTACT

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from linked_ranges import GAUGE, SLIDER, STEPPER


def replay(exe, out):
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.SendMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
    user.SendMessageW.restype = w.LPARAM
    os.environ["GLASSLOOM_TRACE_PEN"] = "1"
    with desktop(exe, out, arguments=["--study"]) as (capture, key, click, *_):
        hwnd = capture("initial", "Glass ranges", 1, witness_pixels=[((8, 8), (56, 143, 163))])
        ranges = Ranges(hwnd, out, SLIDER, STEPPER, GAUGE)

        def expect(stage, value, focus=SLIDER):
            deadline = time.monotonic() + 3
            while True:
                ranges.record(stage)
                rows = ranges.history[stage]
                values = [row["value"] for row in rows.values()]
                focused = [name for name, row in rows.items() if row["focused"]]
                if values == [value] * 3 and focused == ([focus] if focus else []):
                    return
                if time.monotonic() >= deadline:
                    raise RuntimeError((stage, values, focused))
                time.sleep(.05)

        with pen_device(hwnd) as send:
            send(180, 77, UPDATE | IN_RANGE)
            expect("hover", 50, None)
            send(180, 77, DOWN | IN_RANGE | IN_CONTACT)
            send(255, 77, UPDATE | IN_RANGE | IN_CONTACT)
            expect("preview", 80)
            # Interrupt a real in-flight stroke, before the device reports UP.
            user.SendMessageW(hwnd, 0x001F, 0, 0)  # WM_CANCELMODE
            expect("cancel", 50)
            send(255, 77, UP)
            expect("late-up", 50)
            # A chord changes the tool without another pointer down. Release
            # the barrel and move the tip again before the physical lift.
            send(180, 77, DOWN | IN_RANGE | IN_CONTACT)
            send(105, 77, UPDATE | IN_RANGE | IN_CONTACT)
            expect("tip-preview", 20)
            send(110, 77, UPDATE | IN_RANGE | IN_CONTACT, barrel=True)
            expect("barrel", 50)
            send(255, 77, UPDATE | IN_RANGE | IN_CONTACT)
            send(255, 77, UP)
            expect("tip-lift", 50)
            send(350, 70, DOWN | IN_RANGE | IN_CONTACT)
            send(350, 70, UP)
            expect("tap", 55)
            key(hwnd, 0x26)
            expect("keyboard", 60)
            click(hwnd, 350, 82)
            expect("mouse", 55)
            key(hwnd, ord("4"), settle=.5)
            send(360, 154, DOWN | IN_RANGE | IN_CONTACT)
            send(210, 154, UPDATE | IN_RANGE | IN_CONTACT)
            send(210, 154, UP)
            expect("double-scale", 20)
            # Independently check an UP requested with POINTER_FLAG_CANCELED.
            # Some pen drivers drop this bit. Grade the delivered flags and
            # keep that case distinct from the mandatory rollback above.
            send(210, 154, DOWN | IN_RANGE | IN_CONTACT)
            send(510, 154, UPDATE | IN_RANGE | IN_CONTACT)
            expect("before-up", 80)
            send(510, 154, UP | CANCELLED)
            trace = [line.split() for line in (out / "app.log").read_text().splitlines()
                     if line.startswith("pen ")]
            print("Win32 pen samples", trace, flush=True)
            starts = [i for i, sample in enumerate(trace) if sample[1] == "Started"]
            assert len(starts) == 5, trace
            lift, = [sample for sample in trace[starts[-1]:] if sample[1] == "Ended"]
            flags, message = map(int, lift[2:])
            cancelled = bool((flags | message) & CANCELLED)
            expect("flagged-up" if cancelled else "ordinary-up", 20 if cancelled else 80)

    events = [line for line in (out / "app.log").read_text().splitlines()
              if line.startswith(("slider ", "stepper ", "edit "))]
    expected = ["edit true", "slider 80", "slider 50", "edit false",
                "edit true", "slider 20", "slider 50", "edit false",
                "stepper 55", "slider 60", "stepper 55",
                "edit true", "slider 20", "edit false", "edit true", "slider 80"]
    if cancelled:
        expected.append("slider 20")
    assert events == expected + ["edit false"], events
    (out / "pen.json").write_text(json.dumps(dict(source="InjectSyntheticPointerInput",
        stages=list(ranges.history), events=events, samples=trace, cancelled_up=cancelled), indent=2) + "\n")
    print("Pen passed", len(ranges.history), "UI Automation checks and", len(events), "callbacks")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("example", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    replay(args.example, args.out)
