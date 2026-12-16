"""Exercise the ranges example with Win32 direct touch in the foreground window."""
import ctypes
from ctypes import wintypes as w
import json
import time

from components import Ranges
from desktop import desktop


# Win32 POINTER_TOUCH_INFO. Keep the full pointer layout on 64-bit runners.
class Pointer(ctypes.Structure):
    _fields_ = [
        ("kind", w.UINT), ("id", w.UINT), ("frame", w.UINT), ("flags", w.UINT),
        ("source", w.HANDLE), ("target", w.HWND),
        ("pixel", w.POINT), ("metric", w.POINT), ("raw", w.POINT), ("raw_metric", w.POINT),
        ("time", w.DWORD), ("history", w.UINT), ("data", w.INT), ("keys", w.DWORD),
        ("performance", ctypes.c_uint64), ("button", w.UINT),
    ]


class Touch(ctypes.Structure):
    _fields_ = [
        ("pointer", Pointer), ("flags", w.UINT), ("mask", w.UINT),
        ("contact", w.RECT), ("raw", w.RECT), ("orientation", w.UINT), ("pressure", w.UINT),
    ]


DOWN, UPDATE, UP, CANCELLED = 0x10000, 0x20000, 0x40000, 0x8000
IN_RANGE, IN_CONTACT = 2, 4
CONTACT_AREA, ORIENTATION, PRESSURE = 1, 2, 4


class Finger:
    def __init__(self, hwnd):
        user = self.user = ctypes.WinDLL("user32", use_last_error=True)
        user.InitializeTouchInjection.argtypes = [w.UINT, w.UINT]
        user.InjectTouchInput.argtypes = [w.UINT, ctypes.POINTER(Touch)]
        user.GetForegroundWindow.restype = w.HWND
        user.ClientToScreen.argtypes = [w.HWND, ctypes.POINTER(w.POINT)]
        user.WindowFromPoint.argtypes = [w.POINT]
        user.WindowFromPoint.restype = w.HWND
        user.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
        self.hwnd = hwnd
        self.pid = self.owner()
        self.last = None
        if not user.InitializeTouchInjection(1, 3):  # TOUCH_FEEDBACK_NONE
            raise ctypes.WinError(ctypes.get_last_error())

    def owner(self):
        pid = w.DWORD()
        if not self.user.GetWindowThreadProcessId(self.hwnd, ctypes.byref(pid)):
            raise ctypes.WinError(ctypes.get_last_error())
        return pid.value

    def send(self, flags, point):
        x, y = point.x, point.y
        # Use slot zero in the single-contact injection device.
        # Windows chooses the pointer ID that the application receives.
        event = Touch(pointer=Pointer(kind=2, id=0, flags=flags, pixel=point),
                      mask=CONTACT_AREA | ORIENTATION | PRESSURE,
                      contact=w.RECT(x-2, y-2, x+2, y+2), orientation=90, pressure=512)
        if not self.user.InjectTouchInput(1, ctypes.byref(event)):
            error = ctypes.WinError(ctypes.get_last_error())
            raise RuntimeError(f"InjectTouchInput at {(x, y)}, flags={flags:#x}, "
                               f"contact bytes={ctypes.sizeof(event)}") from error
        self.last = None if flags & UP else point
        time.sleep(.12)

    def move(self, x, y):
        # The study simulates DPI changes in GPUI only. Use client device pixels.
        point = w.POINT(x, y)
        if (self.owner() != self.pid or self.user.GetForegroundWindow() != self.hwnd
                or not self.user.ClientToScreen(self.hwnd, ctypes.byref(point))
                or self.user.WindowFromPoint(point) != self.hwnd):
            raise RuntimeError("Touch target lost foreground or is obscured")
        phase = DOWN if self.last is None else UPDATE
        self.send(phase | IN_RANGE | IN_CONTACT, point)

    def release(self, cancel=False):
        if self.last is not None:
            if not cancel and (self.owner() != self.pid or self.user.GetForegroundWindow() != self.hwnd
                               or self.user.WindowFromPoint(self.last) != self.hwnd):
                self.send(UP | CANCELLED, self.last)
                raise RuntimeError("Touch target lost foreground before release")
            # An UP must repeat the last injected screen position exactly.
            self.send(UP | (CANCELLED if cancel else 0), self.last)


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
            finger.move(105, 77)
            expect("pending", 50, None)
            finger.move(105, 25)
            finger.release()
            expect("vertical", 50, None)
            finger.move(180, 77)
            finger.move(255, 77)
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
            key(hwnd, ord("4"), settle=.5)
            finger.move(360, 154)
            finger.move(210, 154)
            finger.release()
            expect("double-scale", 20)
        finally:
            finger.release(cancel=True)

    # A promoted mouse click or an early edit can leave the same final value.
    events = [line for line in (out / "app.log").read_text().splitlines()
              if line.startswith(("slider ", "stepper ", "edit "))]
    expected = ["edit true", "slider 80", "slider 50", "edit false",
                "stepper 55", "slider 60", "stepper 55", "edit true", "slider 20", "edit false"]
    if events != expected:
        raise RuntimeError(f"Unexpected touch callback sequence {events}")
    (out / "touch.json").write_text(json.dumps(dict(
        source="InjectTouchInput", stages=list(ranges.history), events=events), indent=2) + "\n")
    print("Win32 touch replay passed", len(ranges.history), "observations", flush=True)
