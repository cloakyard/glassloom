"""Win32 direct touch injection for an unobscured example window."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import ctypes
from ctypes import wintypes as w
from functools import cache
from threading import Event
import time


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


@cache
def device():
    # Windows initializes a single injection device for the process.
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.InitializeTouchInjection.argtypes = [w.UINT, w.UINT]
    user.InjectTouchInput.argtypes = [w.UINT, ctypes.POINTER(Touch)]
    user.GetForegroundWindow.restype = w.HWND
    user.ClientToScreen.argtypes = [w.HWND, ctypes.POINTER(w.POINT)]
    user.WindowFromPoint.argtypes = [w.POINT]
    user.WindowFromPoint.restype = w.HWND
    user.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
    if not user.InitializeTouchInjection(2, 3):  # TOUCH_FEEDBACK_NONE
        raise ctypes.WinError(ctypes.get_last_error())
    return user


class Finger:
    def __init__(self, hwnd):
        self.user = device()
        self.hwnd = hwnd
        self.pid = self.owner()
        self.active = {}

    def owner(self):
        pid = w.DWORD()
        if not self.user.GetWindowThreadProcessId(self.hwnd, ctypes.byref(pid)):
            raise ctypes.WinError(ctypes.get_last_error())
        return pid.value

    def send(self, slot, flags, point=None, *, delay=.12):
        # Each frame includes the other contact at its last screen position.
        # The injection slots are zero-based. Windows assigns its own pointer IDs.
        positions = self.active.copy()
        if slot is not None:
            positions[slot] = point
        frame = (Touch * len(positions))()
        for i, (index, pt) in enumerate(sorted(positions.items())):
            if not flags & CANCELLED and (
                    self.owner() != self.pid or self.user.GetForegroundWindow() != self.hwnd
                    or self.user.WindowFromPoint(pt) != self.hwnd):
                raise RuntimeError("Touch target lost foreground or is obscured")
            phase = flags if slot is None or index == slot else UPDATE | IN_RANGE | IN_CONTACT
            x, y = pt.x, pt.y
            frame[i] = Touch(pointer=Pointer(kind=2, id=index, flags=phase, pixel=pt),
                             mask=CONTACT_AREA | ORIENTATION | PRESSURE,
                             contact=w.RECT(x-2, y-2, x+2, y+2), orientation=90, pressure=512)
        if not self.user.InjectTouchInput(len(frame), frame):
            raise ctypes.WinError(ctypes.get_last_error())
        if slot is None:
            positions.clear()
        elif flags & UP:
            del positions[slot]
        self.active = positions
        time.sleep(delay)

    def move(self, x, y, slot=0, *, delay=.12):
        # GPUI's simulated DPI changes leave the desktop at 96 DPI.
        point = w.POINT(x, y)
        if not self.user.ClientToScreen(self.hwnd, ctypes.byref(point)):
            raise ctypes.WinError(ctypes.get_last_error())
        phase = UPDATE if slot in self.active else DOWN
        self.send(slot, phase | IN_RANGE | IN_CONTACT, point, delay=delay)

    def release(self, cancel=False, slot=0, *, delay=.12):
        if slot in self.active:
            # An UP must repeat the last screen position exactly.
            self.send(slot, UP | (CANCELLED if cancel else 0), self.active[slot], delay=delay)

    @contextmanager
    def stationary(self, *, interval=.12):
        """Hold live contacts in place during a blocking UIA or DWM read."""
        if not 0 < interval <= .12:
            raise ValueError("Expected an update interval in (0, 120] ms")
        if not self.active:
            yield
            return
        stop = Event()

        def update():
            # Win32 expires an injected contact if its frames stop arriving.
            # Reuse the last screen points and recheck foreground ownership.
            slot, position = next(iter(self.active.items()))
            while not stop.wait(interval):
                self.send(slot, UPDATE | IN_RANGE | IN_CONTACT, position, delay=0)

        # Only the worker injects during this scope. Join it before the
        # caller can lift, cancel, or add a second finger.
        with ThreadPoolExecutor(max_workers=1) as worker:
            held = worker.submit(update)
            try:
                yield
            finally:
                stop.set()
                held.result()

    def cancel_all(self):
        if self.active:
            self.send(None, UP | CANCELLED)


class Pen(ctypes.Structure):
    _fields_ = [("pointer", Pointer), ("flags", w.UINT), ("mask", w.UINT), ("pressure", w.UINT),
                ("rotation", w.UINT), ("tilt_x", w.INT), ("tilt_y", w.INT)]


class Payload(ctypes.Union):
    _fields_ = [("pen", Pen), ("touch", Touch)]


class Sample(ctypes.Structure):
    _fields_ = [("kind", w.UINT), ("data", Payload)]


PT_PEN = 3


@contextmanager
def pen_device(hwnd):
    """Send tip and barrel samples only to the unobscured foreground window."""
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.CreateSyntheticPointerDevice.argtypes = [w.UINT, w.ULONG, w.UINT]
    user.CreateSyntheticPointerDevice.restype = w.HANDLE
    user.InjectSyntheticPointerInput.argtypes = [w.HANDLE, ctypes.POINTER(Sample), w.UINT]
    user.DestroySyntheticPointerDevice.argtypes = [w.HANDLE]
    user.DestroySyntheticPointerDevice.restype = None
    user.ClientToScreen.argtypes = [w.HWND, ctypes.POINTER(w.POINT)]
    user.GetForegroundWindow.restype = user.WindowFromPoint.restype = w.HWND
    user.WindowFromPoint.argtypes = [w.POINT]

    device = user.CreateSyntheticPointerDevice(PT_PEN, 1, 3)
    if not device:
        raise ctypes.WinError(ctypes.get_last_error())

    def send(x, y, flags, *, barrel=False, delay=.15):
        pt = w.POINT(x, y)
        if not user.ClientToScreen(hwnd, ctypes.byref(pt)):
            raise ctypes.WinError(ctypes.get_last_error())
        if user.GetForegroundWindow() != hwnd or user.WindowFromPoint(pt) != hwnd:
            raise RuntimeError("Pen target lost foreground or is obscured")
        pen = Pen(flags=1 if barrel else 0, pointer=Pointer(kind=PT_PEN, id=0, flags=flags, pixel=pt))
        frame = Sample(kind=PT_PEN, data=Payload(pen=pen))
        if not user.InjectSyntheticPointerInput(device, ctypes.byref(frame), 1):
            raise ctypes.WinError(ctypes.get_last_error())
        time.sleep(delay)

    try:
        yield send
    finally:
        user.DestroySyntheticPointerDevice(device)
