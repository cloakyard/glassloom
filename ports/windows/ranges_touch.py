"""Exercise the ranges example with Win32 direct touch in the foreground window."""
import json
import time

from range_automation import Ranges
from desktop import desktop
from touch_input import Finger


def replay_touch(exe, out):
    from linked_ranges import SLIDER, STEPPER, GAUGE

    with desktop(exe, out, arguments=["--study"]) as (capture, key, click, _, _):
        hwnd = capture("initial", "Glass ranges", 1, witness_pixels=[((8, 8), (56, 143, 163))])
        ranges = Ranges(hwnd, out, SLIDER, STEPPER, GAUGE)
        finger = Finger(hwnd)

        # The stepper suppresses default mouse focus. A tap must preserve
        # the slider's keyboard focus just like the existing mouse replay.
        def expect(stage, value, focus=SLIDER):
            # Win32 input is queued. A successful injection does not mean that
            # the next GPUI frame has reached the retained UIA providers yet.
            deadline = time.monotonic() + 3
            while True:
                ranges.record(stage)
                values = [row["value"] for row in ranges.history[stage].values()]
                focused = [name for name, row in ranges.history[stage].items() if row["focused"]]
                if values == [value] * 3 and focused == ([focus] if focus else []):
                    print(f"Touch {stage} {values}", flush=True)
                    return
                if time.monotonic() >= deadline:
                    raise RuntimeError(f"{stage} expected {value}, focus {focus}, got {values}, {focused}")
                time.sleep(.05)

        try:
            expect("initial", 50, None)
            # Keep Win32 contacts alive while the original COM providers
            # catch up. Stop sending updates before each explicit move or lift.
            finger.move(105, 77)
            with finger.stationary():
                expect("pending", 50, None)
            finger.move(105, 25)
            finger.release()
            expect("vertical", 50, None)
            finger.move(180, 77)
            finger.move(255, 77)
            with finger.stationary():
                expect("preview", 80)
            finger.release(cancel=True)
            expect("cancelled", 50)
            finger.move(350, 70)
            finger.release()
            expect("one-tap", 55)
            key(hwnd, 0x26)
            expect("keyboard", 60)
            click(hwnd, 350, 82)
            expect("mouse", 55)
            # Another input source can take ownership before the contact ends.
            finger.move(192, 77)
            finger.move(255, 77)
            with finger.stationary():
                expect("before-automation", 80)
                ranges.set(SLIDER, 32)
                expect("automation", 30)
            finger.move(105, 77)
            finger.release()
            expect("late-up", 30)
            finger.move(130, 77)
            finger.move(205, 77)
            with finger.stationary():
                expect("before-arrow", 60)
                key(hwnd, 0x25)
                expect("arrow", 55)
            finger.release(cancel=True)
            expect("late-cancel", 55)
            finger.move(192, 77)
            finger.move(255, 77)
            with finger.stationary():
                expect("same-preview", 80)
                ranges.set(SLIDER, 80)
            finger.release(cancel=True)
            expect("same-confirmed", 80)
            key(hwnd, ord("4"), settle=.5)
            finger.move(360, 154)
            finger.move(210, 154)
            finger.release()
            expect("double-scale", 20)
        finally:
            finger.cancel_all()

    # A promoted mouse click or an early edit can leave the same final value.
    events = [line for line in (out / "app.log").read_text().splitlines()
              if line.startswith(("slider ", "stepper ", "edit "))]
    expected = ["edit true", "slider 80", "slider 50", "edit false",
                "stepper 55", "slider 60", "stepper 55",
                "edit true", "slider 80", "edit false", "slider 30",
                "edit true", "slider 60", "edit false", "slider 55",
                "edit true", "slider 80", "edit false",
                "edit true", "slider 20", "edit false"]
    if events != expected:
        raise RuntimeError(f"Unexpected touch callback sequence {events}")
    (out / "touch.json").write_text(json.dumps(dict(
        source="InjectTouchInput", stages=list(ranges.history), events=events), indent=2) + "\n")
    print("Win32 touch replay passed", len(ranges.history), "observations", flush=True)
