"""Operate and capture foreground windows owned by the example process."""
import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import subprocess
import os
import time

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager

from window_pixels import client_image, frame_ready

BACKGROUNDS = {
    "Place Library": [(246, 246, 248), (36, 36, 38)],
    "Library Settings": [(255, 255, 255), (37, 36, 36)],
    "Glass fields": [(240, 240, 240), (41, 41, 41)],
    "Glass menu": [(56, 143, 163)],
    "Glass sheet": [(56, 143, 163), (127, 159, 167), (38, 70, 78)],
    "Glass search": [(255, 255, 255), (44, 44, 43)],
    "Glass scroll views": [(52, 83, 139), (220, 141, 98), (64, 137, 130),
                           (241, 206, 129), (132, 69, 111), (99, 172, 193),
                           (184, 80, 83), (136, 168, 93)],
    "Glass navigation": [(233, 233, 233), (48, 48, 48)],
    "Glass forms": [(240, 240, 240), (41, 41, 41)],
    "Glass stacks": [(240, 240, 240), (41, 41, 41)],
    "Glass sidebar": [(26, 56, 82)],
    "Glass button sizes": [(245, 245, 247), (31, 33, 38)],
    "Glassloom Surface": [(114, 186, 177)],
}


@contextmanager
def control_reader():
    """Reuse PowerShell between snapshots and keep the per-frame deadline."""
    probe = Path(__file__).with_name("read-controls.ps1")
    with ThreadPoolExecutor(max_workers=1) as worker, subprocess.Popen(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-File", str(probe), "-Stream"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW,
    ) as process:
        def read(hwnd, origin, patterns, buttons):
            request = dict(hwnd=hwnd, x=origin.x, y=origin.y, patterns=patterns, buttons=buttons)
            process.stdin.write(json.dumps(request, ensure_ascii=True).encode("ascii") + b"\n")
            process.stdin.flush()
            raw = worker.submit(process.stdout.readline).result(timeout=30 if buttons else 20)
            if not raw:
                raise RuntimeError("Windows UI Automation reader exited before returning a snapshot")
            return json.loads(raw.decode("utf-8-sig"))

        try:
            yield read
        finally:
            process.stdin.close()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()


@contextmanager
def desktop(executable, output, *, inspect_controls=False, inspect_button=None, arguments=()):
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.SetProcessDPIAware()
    hwnd_type = wintypes.HWND
    enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, hwnd_type, wintypes.LPARAM)
    user.EnumWindows.argtypes = [enum_proc, wintypes.LPARAM]
    user.GetForegroundWindow.restype = hwnd_type
    user.SetForegroundWindow.argtypes = [hwnd_type]
    user.SendMessageTimeoutW.argtypes = [hwnd_type, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
                                         wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
    user.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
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

    with (output / "app.log").open("w") as log, ExitStack() as stack:
        reader = None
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

            def activate(hwnd):
                if user.SetForegroundWindow(hwnd):
                    return True
                # Windows may deny a background test runner foreground access.
                # Only click a visible, owned, non-client caption. Never guess
                # at a point within the example or click an obscuring window.
                rect, pos = wintypes.RECT(), wintypes.POINT()
                if not user.GetWindowRect(hwnd, ctypes.byref(rect)) or not user.GetCursorPos(ctypes.byref(pos)):
                    return
                point = wintypes.POINT((rect.left + rect.right) // 2, rect.top + 16)
                hit = ctypes.c_size_t()
                xy = (point.x & 0xffff) | ((point.y & 0xffff) << 16)
                if not user.SendMessageTimeoutW(hwnd, 0x84, 0, xy, 2, 250, ctypes.byref(hit)) or hit.value != 2:
                    return  # WM_NCHITTEST must return HTCAPTION
                if user.WindowFromPoint(point) != hwnd or hwnd not in windows():
                    return
                if not user.SetCursorPos(point.x, point.y):
                    return
                try:
                    # Allow the desktop to deliver the move before the caption
                    # press and verify the cursor still targets this window.
                    time.sleep(.10)
                    cursor = wintypes.POINT()
                    if (user.GetCursorPos(ctypes.byref(cursor))
                            and (cursor.x, cursor.y) == (point.x, point.y)
                            and user.WindowFromPoint(point) == hwnd and hwnd in windows()):
                        user.mouse_event(2, 0, 0, 0, 0)
                        time.sleep(.05)
                        user.mouse_event(4, 0, 0, 0, 0)
                        return True
                finally:
                    user.SetCursorPos(pos.x, pos.y)

            def active(title, count):
                deadline = time.monotonic() + 15
                activate_after = time.monotonic() + 1.5
                requested = False
                while time.monotonic() < deadline:
                    if app.poll() is not None:
                        raise RuntimeError(f"Library exited with {app.returncode}")
                    visible = windows()
                    hwnd = user.GetForegroundWindow()
                    if visible.get(hwnd) == title and len(visible) == count:
                        return hwnd
                    # A process launched from a background validation task can
                    # start behind the desktop. Request activation once for the
                    # first owned window only. Never repair later focus loss.
                    if not states and not requested and count == len(visible) == 1 and time.monotonic() >= activate_after:
                        first, = visible
                        if visible[first] == title:
                            # The window can be visible before its caption responds.
                            # Stop retrying as soon as activation was actually requested.
                            requested = activate(first)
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
                nonlocal reader
                hwnd = active(title, count)
                rect, origin = wintypes.RECT(), wintypes.POINT()
                if not user.GetClientRect(hwnd, ctypes.byref(rect)) or not user.ClientToScreen(hwnd, ctypes.byref(origin)):
                    raise ctypes.WinError(ctypes.get_last_error())
                corners = [(x, y) for x in (2, rect.right // 2, rect.right - 3)
                           for y in (2, rect.bottom // 2, rect.bottom - 3)]
                allowed = BACKGROUNDS.get(title, ())
                if not (allowed or witness_pixels):
                    raise ValueError("Missing capture witness for " + title)
                if modal:
                    allowed = [*allowed, (201, 199, 200)]
                time.sleep(.35)
                image = None
                for attempt in range(20):
                    time.sleep(.25)
                    if any(user.WindowFromPoint(wintypes.POINT(origin.x + x, origin.y + y)) != hwnd for x, y in corners):
                        continue
                    image = client_image(hwnd, rect.right, rect.bottom)
                    if frame_ready(image, allowed, witness_pixels, multicolor=title == "Glass scroll views"):
                        break
                else:
                    if image is None:
                        raise RuntimeError(f"{title} was obscured at {step}")
                    area = image.width * image.height
                    count, color = max(image.getcolors(area))
                    raise RuntimeError(f"Rejected {title} at {step}. Last dominant RGB {color} "
                                       f"covered {count/area:.1%}. Expected {witness_pixels or allowed}")
                if active(title, count) != hwnd:
                    raise RuntimeError("Window changed during capture")
                image.save(output / (step + ".png"))
                x, y = initial_positions.setdefault(hwnd, (origin.x, origin.y))
                states.append(dict(translation_px=[origin.x-x, origin.y-y], state=step, window=hwnd, title=title, windows=count,
                                   dpi=user.GetDpiForWindow(hwnd), size=list(image.size)))
                if callable(inspect_controls):
                    states[-1]["automation"] = inspect_controls(hwnd, origin)
                elif inspect_controls or inspect_button:
                    if reader is None:
                        reader = stack.enter_context(control_reader())
                    states[-1]["automation"] = reader(
                        hwnd, origin, title in ("Glass menu", "Glass sheet"), inspect_button)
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
