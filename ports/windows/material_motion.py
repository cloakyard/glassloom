"""Record the native 2x material chart in a signed-in Windows 11 guest.

Run python material_motion.py material_motion.exe reference/groups NEW_DIRECTORY
beside window_pixels.py. Only the example's client area is read.
"""

import ctypes
from ctypes import wintypes
import hashlib
import json
from pathlib import Path
import platform
import re
import subprocess
import sys
import time

from window_pixels import client_image, missing_client_band


def active_window(user, app):
    user.GetForegroundWindow.restype = wintypes.HWND
    user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user.SetForegroundWindow.argtypes = [wintypes.HWND]
    user.GetDpiForWindow.argtypes = [wintypes.HWND]
    user.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    visit = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user.EnumWindows.argtypes = [visit, wintypes.LPARAM]
    windows = []

    @visit
    def owned(hwnd, _):
        pid = wintypes.DWORD()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == app.pid:
            title = ctypes.create_unicode_buffer(128)
            user.GetWindowTextW(hwnd, title, len(title))
            if title.value == "Glassloom material motion":
                windows.append(hwnd)
        return True

    # The in-process DPI helper addresses the active window of its UI thread.
    deadline = time.monotonic() + 30
    while app.poll() is None and time.monotonic() < deadline:
        windows.clear()
        if not user.EnumWindows(owned, 0):
            raise ctypes.WinError(ctypes.get_last_error())
        if len(windows) == 1:
            hwnd, = windows
            if user.GetForegroundWindow() == hwnd:
                return hwnd
            user.SetForegroundWindow(hwnd)
        time.sleep(.1)
    raise RuntimeError(f"Material window did not activate, exit status {app.poll()}")


def presented(user, app, hwnd, out, expected):
    deadline = time.monotonic() + 20
    rect = wintypes.RECT()
    frame = previous = None
    while app.poll() is None:
        if not user.GetClientRect(hwnd, ctypes.byref(rect)):
            raise ctypes.WinError(ctypes.get_last_error())
        if (rect.right, rect.bottom) == (1600, 320):
            frame = client_image(hwnd, 1600, 320)
            # Both 16-bit row stamps must be current. PrintWindow can return
            # incomplete bands. Confirm two identical reads even for black masks.
            if all(frame.getpixel((4 + 8 * i, y)) == ((255 if expected & (1 << i) else 0),) * 3
                   for y in (4, 164) for i in range(16)) and (
                    expected > 128 or not missing_client_band(frame)):
                pixels = frame.tobytes()
                if pixels == previous:
                    return pixels
                previous = pixels
        if time.monotonic() >= deadline:
            if frame is not None:
                frame.save(out / "unexpected.png")
            raise TimeoutError(f"Waiting for both rows of {expected}, client {rect.right}x{rect.bottom}")
        time.sleep(.01)
    raise RuntimeError(f"Window exited before frame {expected}, status {app.returncode}")


def record(binary, images, out):
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.SetProcessDPIAware()
    out.mkdir(parents=True)
    with (out / "app.log").open("wb") as log, (out / "frames.rgb").open("wb") as raw:
        with subprocess.Popen([binary.resolve(), images.resolve()], stdin=subprocess.PIPE,
                              stdout=log, stderr=subprocess.STDOUT,
                              creationflags=subprocess.CREATE_NO_WINDOW) as app:
            try:
                hwnd = active_window(user, app)
                dpi = user.GetDpiForWindow(hwnd)
                for n in range(130):
                    app.stdin.write(b"next\n")
                    app.stdin.flush()
                    raw.write(presented(user, app, hwnd, out, 65535 - n if n < 2 else n - 1))
                app.stdin.close()
                if app.wait(timeout=10) != 0:
                    raise RuntimeError(f"Window exited with {app.returncode}")
            finally:
                if app.poll() is None:
                    app.kill()
    lines = (out / "app.log").read_text(encoding="utf-8").splitlines()
    specs, = [line for line in lines if line.startswith("GPUI adapter: Some(")]
    adapter = re.search(r'device_name: "([^"]+)"', specs)[1]
    driver = "WARP" if adapter == "Microsoft Basic Render Driver" else adapter
    draws = [json.loads(line) for line in lines if line.startswith("{")]
    if [draw["n"] for draw in draws] != list(range(1, 129)):
        raise ValueError("Incomplete material draw log")
    info = dict(os=f"Windows {platform.release()} {platform.version()}",
                architecture=platform.machine(), adapter=adapter, driver=f"D3D11 / {driver}",
                binary=hashlib.sha256(binary.read_bytes()).hexdigest(), renderScale=2, dpi=dpi)
    (out / "host.json").write_text(json.dumps(info, indent=2) + "\n")
    (out / "draws.json").write_text(json.dumps(draws))
    print(info)
    print("Recorded two masks and 128 paired material frames")


if __name__ == "__main__":
    record(*map(Path, sys.argv[1:]))
