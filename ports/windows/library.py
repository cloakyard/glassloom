"""Replay library and Settings shortcuts in a real Windows desktop session."""
import argparse
import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import subprocess
import time

from PIL import ImageGrab


def replay(executable, output):
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.SetProcessDPIAware()
    hwnd_type = wintypes.HWND
    enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, hwnd_type, wintypes.LPARAM)
    user.EnumWindows.argtypes = [enum_proc, wintypes.LPARAM]
    user.GetForegroundWindow.restype = hwnd_type
    user.GetWindowThreadProcessId.argtypes = [hwnd_type, ctypes.POINTER(wintypes.DWORD)]
    user.IsWindowVisible.argtypes = [hwnd_type]
    user.GetWindowTextW.argtypes = [hwnd_type, wintypes.LPWSTR, ctypes.c_int]
    user.GetClientRect.argtypes = [hwnd_type, ctypes.POINTER(wintypes.RECT)]
    user.ClientToScreen.argtypes = [hwnd_type, ctypes.POINTER(wintypes.POINT)]
    user.SetForegroundWindow.argtypes = [hwnd_type]
    user.GetDpiForWindow.argtypes = [hwnd_type]
    output.mkdir(parents=True, exist_ok=True)
    states = []

    with (output / "app.log").open("w") as log:
        app = subprocess.Popen([str(executable.resolve())], stdout=log, stderr=subprocess.STDOUT)
        try:
            def windows():
                found = {}

                @enum_proc
                def visit(hwnd, _):
                    pid = wintypes.DWORD()
                    user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                    if pid.value == app.pid and user.IsWindowVisible(hwnd):
                        title = ctypes.create_unicode_buffer(256)
                        user.GetWindowTextW(hwnd, title, len(title))
                        if title.value:
                            found[hwnd] = title.value
                    return True

                if not user.EnumWindows(visit, 0):
                    raise ctypes.WinError(ctypes.get_last_error())
                return found

            def active(title, count):
                deadline = time.monotonic() + 15
                while time.monotonic() < deadline:
                    if app.poll() is not None:
                        raise RuntimeError(f"Library exited with {app.returncode}")
                    visible = windows()
                    hwnd = user.GetForegroundWindow()
                    if visible.get(hwnd) == title and len(visible) == count:
                        return hwnd
                    time.sleep(.1)
                raise RuntimeError(f"Expected active {title!r} and {count} windows, saw {visible}")

            def key(hwnd, vk, ctrl=False):
                if user.GetForegroundWindow() != hwnd or hwnd not in windows():
                    raise RuntimeError("Input target lost foreground")
                if ctrl:
                    user.keybd_event(0x11, 0, 0, 0)
                try:
                    user.keybd_event(vk, 0, 0, 0)
                    user.keybd_event(vk, 0, 2, 0)
                finally:
                    if ctrl:
                        user.keybd_event(0x11, 0, 2, 0)
                time.sleep(.12)

            def capture(step, title, count):
                hwnd = active(title, count)
                time.sleep(.45)
                rect, origin = wintypes.RECT(), wintypes.POINT()
                if not user.GetClientRect(hwnd, ctypes.byref(rect)) or not user.ClientToScreen(hwnd, ctypes.byref(origin)):
                    raise ctypes.WinError(ctypes.get_last_error())
                image = ImageGrab.grab(bbox=(origin.x, origin.y, origin.x + rect.right, origin.y + rect.bottom),
                                       all_screens=True).convert("RGB")
                if active(title, count) != hwnd:
                    raise RuntimeError("Window changed during capture")
                image.save(output / (step + ".png"))
                if max(high-low for low, high in image.getextrema()) < 30:
                    raise RuntimeError("Captured window has no visible content: " + step)
                states.append(dict(state=step, window=hwnd, title=title, windows=count,
                                   dpi=user.GetDpiForWindow(hwnd), size=list(image.size)))
                (output / "observations.json").write_text(json.dumps({"states": states}, indent=2) + "\n")
                return hwnd

            library = capture("library", "Place Library", 1)
            key(library, 0xBC, ctrl=True)
            settings = capture("opened", "Library Settings", 2)
            key(settings, 0xBC, ctrl=True)
            assert capture("reused", "Library Settings", 2) == settings
            key(settings, ord("A"), ctrl=True)
            for letter in "ATLAS":
                key(settings, ord(letter))
            capture("edited", "Library Settings", 2)
            key(settings, ord("W"), ctrl=True)
            assert capture("returned", "Place Library", 1) == library
            key(library, ord("P"))
            capture("typed", "Place Library", 1)
            key(library, ord("F"), ctrl=True)
            key(library, ord("P"))
            capture("refocused", "Place Library", 1)
            key(library, 0xBC, ctrl=True)
            reopened = capture("reopened", "Library Settings", 2)
            key(reopened, ord("W"), ctrl=True)
            assert capture("closed", "Place Library", 1) == library
        finally:
            if app.poll() is None:
                app.terminate()
            app.wait(timeout=10)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    replay(args.executable, args.output)
