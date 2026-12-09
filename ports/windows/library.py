"""Replay library and Settings shortcuts in a real Windows desktop session."""
import argparse
import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import subprocess
import os
import time

from PIL import ImageGrab
from contextlib import contextmanager


@contextmanager
def desktop(executable, output):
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
    user.SetWindowPos.argtypes = [hwnd_type, hwnd_type, ctypes.c_int, ctypes.c_int,
                                  ctypes.c_int, ctypes.c_int, wintypes.UINT]
    user.GetWindowRect.argtypes = [hwnd_type, ctypes.POINTER(wintypes.RECT)]
    user.WindowFromPoint.argtypes = [wintypes.POINT]
    user.WindowFromPoint.restype = hwnd_type
    user.GetDpiForWindow.argtypes = [hwnd_type]
    output.mkdir(parents=True, exist_ok=True)
    states = []

    with (output / "app.log").open("w") as log:
        app = subprocess.Popen([str(executable.resolve())], stdout=log, stderr=subprocess.STDOUT,
                               creationflags=subprocess.CREATE_NO_WINDOW,
                               env={**os.environ, "GLASSLOOM_REPORT_GPU": "1"})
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

            def pointer(hwnd, x, y, event):
                if user.GetForegroundWindow() != hwnd or hwnd not in windows():
                    raise RuntimeError("Pointer target lost foreground")
                scale = user.GetDpiForWindow(hwnd) / 96
                point = wintypes.POINT(round(x * scale), round(y * scale))
                if not user.ClientToScreen(hwnd, ctypes.byref(point)) or user.WindowFromPoint(point) != hwnd:
                    raise RuntimeError("Pointer target is obscured")
                if not user.SetCursorPos(point.x, point.y):
                    raise ctypes.WinError(ctypes.get_last_error())
                time.sleep(.08)
                if event:
                    user.mouse_event(event, 0, 0, 0, 0)
                time.sleep(.12)

            def click(hwnd, x, y):
                pointer(hwnd, x, y, 2)
                pointer(hwnd, x, y, 4)

            def capture(step, title, count):
                hwnd = active(title, count)
                # Raise only this owned window for the screenshot. Recheck ownership
                # and specimen colors before saving any pixels from the desktop.
                if not user.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x13):
                    raise ctypes.WinError(ctypes.get_last_error())
                try:
                    rect, origin = wintypes.RECT(), wintypes.POINT()
                    if not user.GetClientRect(hwnd, ctypes.byref(rect)) or not user.ClientToScreen(hwnd, ctypes.byref(origin)):
                        raise ctypes.WinError(ctypes.get_last_error())
                    corners = [(x, y) for x in (2, rect.right // 2, rect.right - 3)
                               for y in (2, rect.bottom // 2, rect.bottom - 3)]
                    allowed = {
                        "Place Library": [(246, 246, 248), (36, 36, 38)],
                        "Library Settings": [(255, 255, 255), (37, 36, 36)],
                        "Glassloom Surface": [(114, 186, 177)],
                    }[title]
                    for attempt in range(20):
                        time.sleep(.25)
                        if any(user.WindowFromPoint(wintypes.POINT(origin.x + x, origin.y + y)) != hwnd for x, y in corners):
                            continue
                        image = ImageGrab.grab(bbox=(origin.x, origin.y, origin.x + rect.right, origin.y + rect.bottom),
                                               all_screens=True).convert("RGB")
                        colors = image.getcolors(rect.right * rect.bottom)
                        if max(colors)[1] in allowed and max(colors)[0] > rect.right * rect.bottom * .35:
                            break
                    else:
                        raise RuntimeError("No unobscured frame with the expected background: " + step)
                    if active(title, count) != hwnd:
                        raise RuntimeError("Window changed during capture")
                    image.save(output / (step + ".png"))
                    states.append(dict(state=step, window=hwnd, title=title, windows=count,
                                       dpi=user.GetDpiForWindow(hwnd), size=list(image.size)))
                    (output / "observations.json").write_text(json.dumps({"states": states}, indent=2) + "\n")
                finally:
                    user.SetWindowPos(hwnd, -2, 0, 0, 0, 0, 0x13)
                return hwnd

            def resize(hwnd, dx, dy):
                rect = wintypes.RECT()
                if not user.GetWindowRect(hwnd, ctypes.byref(rect)):
                    raise ctypes.WinError(ctypes.get_last_error())
                if not user.SetWindowPos(hwnd, None, 0, 0, rect.right - rect.left + dx,
                                         rect.bottom - rect.top + dy, 0x16):
                    raise ctypes.WinError(ctypes.get_last_error())

            yield capture, key, click, pointer, resize
        finally:
            if app.poll() is None:
                app.terminate()
            app.wait(timeout=10)


def replay(executable, output):
    with desktop(executable, output) as (capture, key, click, pointer, _):
        library = capture("library", "Place Library", 1)
        key(library, 0xBC, ctrl=True)
        settings = capture("opened", "Library Settings", 2)
        key(settings, 0xBC, ctrl=True)
        assert capture("reused", "Library Settings", 2) == settings
        key(settings, ord("A"), ctrl=True)
        for letter in "ATLAS":
            key(settings, ord(letter))
        click(settings, 139, 80)
        click(settings, 196, 110)
        pointer(settings, 220, 163, 2)
        try:
            pointer(settings, 314, 163, 0)
            capture("tracking", "Library Settings", 2)
            pointer(settings, 411, 163, 0)
        finally:
            pointer(settings, 411, 163, 4)
        capture("edited", "Library Settings", 2)
        key(settings, ord("W"), ctrl=True)
        assert capture("returned", "Place Library", 1) == library
        key(library, ord("P"))
        capture("typed", "Place Library", 1)
        key(library, ord("F"), ctrl=True)
        key(library, ord("P"))
        capture("refocused", "Place Library", 1)
        click(library, 435, 182)
        linked = capture("linked", "Library Settings", 2)
        key(linked, ord("W"), ctrl=True)
        assert capture("closed", "Place Library", 1) == library
        click(library, 622, 26)
        second = capture("second", "Place Library", 2)
        assert second != library
        click(second, 435, 182)
        linked = capture("second-link", "Library Settings", 3)
        key(linked, ord("W"), ctrl=True)
        assert capture("second-return", "Place Library", 2) == second


def surface(executable, output):
    with desktop(executable, output) as (capture, _, _, _, resize):
        hwnd = capture("initial", "Glassloom Surface", 1)
        resize(hwnd, 80, 40)
        assert capture("larger", "Glassloom Surface", 1) == hwnd
        resize(hwnd, -80, -40)
        assert capture("restored", "Glassloom Surface", 1) == hwnd


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--surface", action="store_true")
    args = parser.parse_args()
    (surface if args.surface else replay)(args.executable, args.output)
