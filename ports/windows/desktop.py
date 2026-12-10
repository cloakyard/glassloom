"""Operate and capture foreground windows owned by the example process."""
import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import subprocess
import os
import time

from window_pixels import client_image, missing_client_band
from contextlib import contextmanager


@contextmanager
def desktop(executable, output, *, inspect_controls=False, inspect_button=None, arguments=()):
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
    initial_positions = {}

    with (output / "app.log").open("w") as log:
        app = subprocess.Popen([str(executable.resolve()), *arguments], stdout=log, stderr=subprocess.STDOUT,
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

            def key(hwnd, vk, ctrl=False, shift=False, alt=False, *, settle=.12):
                if user.GetForegroundWindow() != hwnd or hwnd not in windows():
                    raise RuntimeError("Input target lost foreground")
                modifiers = [vk for vk, held in ((0x11, ctrl), (0x10, shift), (0x12, alt)) if held]
                for mod in modifiers:
                    user.keybd_event(mod, 0, 0, 0)
                try:
                    user.keybd_event(vk, 0, 0, 0)
                    user.keybd_event(vk, 0, 2, 0)
                finally:
                    for mod in reversed(modifiers):
                        user.keybd_event(mod, 0, 2, 0)
                time.sleep(settle)

            def pointer(hwnd, x, y, event, data=0, *, settle=True):
                if user.GetForegroundWindow() != hwnd or hwnd not in windows():
                    raise RuntimeError("Pointer target lost foreground")
                scale = user.GetDpiForWindow(hwnd) / 96
                point = wintypes.POINT(round(x * scale), round(y * scale))
                if not user.ClientToScreen(hwnd, ctypes.byref(point)) or user.WindowFromPoint(point) != hwnd:
                    raise RuntimeError("Pointer target is obscured")
                if not user.SetCursorPos(point.x, point.y):
                    raise ctypes.WinError(ctypes.get_last_error())
                if settle:
                    time.sleep(.08)
                if event:
                    user.mouse_event(event, 0, 0, data, 0)
                if settle:
                    time.sleep(.12)

            def click(hwnd, x, y):
                pointer(hwnd, x, y, 2)
                pointer(hwnd, x, y, 4)

            def capture(step, title, count, *, modal=False, witness_pixels=()):
                hwnd = active(title, count)
                rect, origin = wintypes.RECT(), wintypes.POINT()
                if not user.GetClientRect(hwnd, ctypes.byref(rect)) or not user.ClientToScreen(hwnd, ctypes.byref(origin)):
                    raise ctypes.WinError(ctypes.get_last_error())
                corners = [(x, y) for x in (2, rect.right // 2, rect.right - 3)
                           for y in (2, rect.bottom // 2, rect.bottom - 3)]
                allowed = {
                    "Place Library": [(246, 246, 248), (36, 36, 38)],
                    "Library Settings": [(255, 255, 255), (37, 36, 36)],
                    "Glass fields": [(240, 240, 240), (41, 41, 41)],
                    "Glass menu": [(56, 143, 163)],
                    "Glass sheet": [(56, 143, 163), (127, 159, 167), (38, 70, 78)],
                    "Glass search": [(255, 255, 255), (32, 32, 32)],
                    "Glass scroll views": [(52, 83, 139), (220, 141, 98), (64, 137, 130),
                                           (241, 206, 129), (132, 69, 111), (99, 172, 193),
                                           (184, 80, 83), (136, 168, 93)],
                    "Glass navigation": [(233, 233, 233), (48, 48, 48)],
                    "Glass forms": [(240, 240, 240), (41, 41, 41)],
                    "Glass stacks": [(240, 240, 240), (41, 41, 41)],
                    "Glass sidebar": [(26, 56, 82)],
                    "Glass button sizes": [(245, 245, 247), (31, 33, 38)],
                    "Glassloom Surface": [(114, 186, 177)],
                }.get(title, [])
                if not (allowed or witness_pixels):
                    raise ValueError("Missing capture witness for " + title)
                if modal:
                    allowed = [*allowed, (201, 199, 200)]
                time.sleep(.35)
                for attempt in range(20):
                    time.sleep(.25)
                    if any(user.WindowFromPoint(wintypes.POINT(origin.x + x, origin.y + y)) != hwnd for x, y in corners):
                        continue
                    image = client_image(hwnd, rect.right, rect.bottom)
                    if (witness_pixels or title in ("Glass menu", "Glass sheet", "Glass search", "Glass scroll views", "Place Library", "Glass navigation", "Glass forms", "Glass sidebar", "Glass stacks", "Glass button sizes")) and missing_client_band(image):
                        continue
                    if witness_pixels:
                        if all(max(abs(a-b) for a, b in zip(image.getpixel(pos), rgb)) <= 2
                               for pos, rgb in witness_pixels):
                            break
                        continue
                    colors = image.getcolors(rect.right * rect.bottom)
                    if title == "Glass scroll views":
                        palette_area = sum(count for count, rgb in colors if rgb in allowed)
                        if palette_area > rect.right * rect.bottom * .80:
                            break
                        continue
                    area, rgb = max(colors)
                    match = any(max(abs(a-b) for a, b in zip(rgb, color)) <= 2 for color in allowed)
                    if match and area > rect.right * rect.bottom * .35:
                        break
                else:
                    raise RuntimeError("No unobscured frame with the expected background: " + step)
                if active(title, count) != hwnd:
                    raise RuntimeError("Window changed during capture")
                image.save(output / (step + ".png"))
                x, y = initial_positions.setdefault(hwnd, (origin.x, origin.y))
                states.append(dict(translation_px=[origin.x-x, origin.y-y], state=step, window=hwnd, title=title, windows=count,
                                   dpi=user.GetDpiForWindow(hwnd), size=list(image.size)))
                if inspect_controls or inspect_button:
                    probe = Path(__file__).with_name("read-controls.ps1")
                    raw = subprocess.check_output(["powershell.exe", "-NoProfile", "-NonInteractive",
                                                   "-File", str(probe), str(hwnd), "-ClientX", str(origin.x),
                                                   "-ClientY", str(origin.y),
                                                   *(["-Patterns"] if title in ("Glass menu", "Glass sheet") else []),
                                                   *(["-ButtonBounds", inspect_button] if inspect_button else [])], timeout=30 if inspect_button else 20)
                    states[-1]["automation"] = json.loads(raw.decode("utf-8-sig"))
                (output / "observations.json").write_text(json.dumps({"states": states}, indent=2) + "\n")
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
