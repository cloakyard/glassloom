"""Drive a real window border on a disposable desktop, without requesting a repaint."""
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
# First pause on both sides of each transition. The remaining strokes
# release immediately, including a reversal without an intervening mouse-up.
DRAGS = [
    [540, 532, 520, 400, 360, 400, 520, 532, 540, 552],
    [360], [540], [640], [360, 640],
]


def replay(folder, pointer, capture, offset, *, native=False):
    records = []
    start = time.monotonic()

    def paints():
        lines = (folder / "app.log").read_text(errors="replace").splitlines()
        return [line for line in lines if line.startswith("edge ")]

    def observe(step, width):
        elapsed = round(1000 * (time.monotonic() - start))
        retries = capture(step)
        frames = paints()
        with (folder / f"{step}.png").open("rb") as image:
            actual, = struct.unpack(">I", image.read(20)[16:20])
        record = dict(step=step, requested=width, actual=actual, ms=elapsed, paints=len(frames),
                      observed=frames[-1] if frames else "")
        if retries:
            record["desktop_retries"] = retries
        return record

    def released(record, width):
        # ScreenCaptureKit can return an intermediate width before the
        # SwiftUI log has even left live resize. Wait only for that log.
        # A different idle width is a real miss and must stay visible.
        observed = record["observed"].split()[:3]
        for _ in range(12):
            if observed[2:] != ["held"]:
                break
            time.sleep(.016)
            frames = paints()
            if len(frames) > record["paints"]:
                observed = frames[-1].split()[:3]
        return observed == ["edge", str(width), "idle"]

    def sample(step, width):
        record = observe(step, width)
        # On mouse-up ScreenCaptureKit can still size its buffer from the
        # penultimate drag event. Keep that frame. Only resample the native
        # reference once the app confirms the requested, released width.
        if (native and step.startswith("release-") and record["actual"] != width
                and released(record, width)):
            (folder / f"{step}.png").rename(folder / f"{step}-before.png")
            record = {**observe(step, width), "before": record}
        print(record, flush=True)
        records.append(record)
        (folder / "trace.json").write_text(json.dumps(records, indent=2) + "\n")

        return record["actual"]

    width = sample("start", 640)
    drags = DRAGS
    if folder.name == "fine":
        drags = [[532, *range(536, 550), 552]]
    for stroke, stops in enumerate(drags):
        pointer("move", width + offset)
        time.sleep(.15)
        pointer("press")
        try:
            time.sleep(.08)
            for index, stop in enumerate(stops):
                distance = stop - width
                count = max(1, abs(distance) // (12 if stroke == 0 else 24))
                for i in range(1, count+1):
                    if stroke == 0 and i == count and count > 1:
                        # Let a slow drag reach the last waypoint without
                        # overlapping the previous compositor transaction.
                        time.sleep(.12)
                    pointer("move", width + round(distance*i/count) + offset)
                    if i < count:
                        time.sleep(.018 if stroke == 0 else .008)
                width = stop
                if stroke == 0:
                    time.sleep(.40)
                    sample(f"held-{index}", width)
        finally:
            pointer("release")
        time.sleep(.14)
        sample(f"release-{stroke}", width)
        time.sleep(.65)
        # A coalesced last motion can leave the window short of the
        # pointer. Grab the real border again instead of clicking content.
        width = sample(f"settled-{stroke}", width)


def mac(executable, folder, mode, helper):
    native = mode == "swiftui"
    args = ["-NSQuitAlwaysKeepsWindows", "NO"] if native else ["--edge-study"]
    with (folder / "app.log").open("w") as log:
        app = subprocess.Popen([executable, *args], stdout=log, stderr=log,
                               env={**os.environ, "TOOLBAR_EDGE": "1", "STUDY_DIR": str(folder)})
        try:
            # Before activation the app can report the intended Share focus
            # and all six glyphs without painting the keyboard ring yet.
            ready = "edge 640 " if native else "edge-active 640 Share"
            for _ in range(150):
                if app.poll() is not None:
                    raise RuntimeError((executable, app.returncode))
                if ready in (folder / "app.log").read_text(errors="replace"):
                    break
                time.sleep(.1)
            else:
                raise RuntimeError(f"Missing toolbar startup paint {ready!r}")
            time.sleep(.65)
            with subprocess.Popen([helper, str(app.pid), folder], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True) as device:
                def send(*parts):
                    print(*parts, file=device.stdin, flush=True)
                    assert device.stdout.readline().strip() == "ok", parts

                assert device.stdout.readline().strip() == "ready"
                try:
                    replay(folder, send, lambda step: send("capture", step), -1, native=native)
                finally:
                    device.stdin.close()
            assert device.returncode == 0
        finally:
            app.terminate()
            app.wait(timeout=5)


def windows(executable, folder):
    # Windows Server defaults to moving an outline. The hosted run also
    # needs the held client size. Never persist this change to the profile.
    import ctypes
    from ctypes import wintypes
    spi = ctypes.WinDLL("user32", use_last_error=True).SystemParametersInfoW
    def enabled():
        state = wintypes.BOOL()
        if not spi(38, 0, ctypes.byref(state), 0):  # SPI_GETDRAGFULLWINDOWS
            raise ctypes.WinError(ctypes.get_last_error())
        return bool(state.value)
    def change(value):
        if not spi(37, int(value), None, 2) or enabled() != value:  # SPI_SETDRAGFULLWINDOWS
            raise RuntimeError("Unable to set live window dragging")
    original = enabled()
    try:
        if not original:
            change(True)
        windows_drag(executable, folder)
    finally:
        if not original:
            change(False)
        (folder / "drag.json").write_text(json.dumps(
            dict(initial=original, during=True, restored=enabled())) + "\n")


def windows_drag(executable, folder):
    import ctypes
    from ctypes import wintypes
    from PIL import ImageGrab
    sys.path.insert(0, str(ROOT / "ports/windows"))
    from desktop import desktop
    user = ctypes.WinDLL("user32", use_last_error=True)
    flush = ctypes.OleDLL("dwmapi").DwmFlush
    user.GetForegroundWindow.restype = wintypes.HWND
    user.WindowFromPoint.argtypes = [wintypes.POINT]
    user.WindowFromPoint.restype = wintypes.HWND
    user.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
    user.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    with desktop(Path(executable), folder, arguments=["--edge-study"]) as (capture, *_):
        hwnd = capture("ready", "Adaptive toolbar", 1, witness_pixels=[((8, 230), (255, 255, 255))])
        origin = wintypes.POINT()
        assert user.ClientToScreen(hwnd, ctypes.byref(origin))

        def pointer(action, x=None):
            if action == "release":
                user.mouse_event(4, 0, 0, 0, 0)
                return
            assert user.GetForegroundWindow() == hwnd
            if action == "move":
                assert user.SetCursorPos(origin.x + x, origin.y + 140)
            else:
                pt = wintypes.POINT()
                assert user.GetCursorPos(ctypes.byref(pt)) and user.WindowFromPoint(pt) == hwnd
                user.mouse_event(2, 0, 0, 0, 0)

        def snap(step):
            # Read the desktop. PrintWindow can cause the repaint we are testing.
            # Include composited windows. The server's desktop copy can
            # otherwise contain a band from the console behind the client.
            early = step.startswith("release-")
            started = time.monotonic()
            retries = []
            while True:
                if not early:
                    flush()
                rect, pt = wintypes.RECT(), wintypes.POINT()
                assert user.GetForegroundWindow() == hwnd
                assert user.GetClientRect(hwnd, ctypes.byref(rect))
                assert user.ClientToScreen(hwnd, ctypes.byref(pt))
                assert (pt.x, pt.y, rect.bottom) == (origin.x, origin.y, 280)
                bounds = (pt.x, pt.y, pt.x+rect.right, pt.y+rect.bottom)
                image = ImageGrab.grab(bounds, include_layered_windows=True)
                # Only retry a contaminated blank margin. Never inspect the
                # commands to choose a frame or retry the mouse-up sample.
                margin = image.crop((6, 0, 7, 50)).convert("L").getextrema()[0]
                if early or margin >= 240:
                    image.save(folder / f"{step}.png")
                    return retries
                ms = round(1000 * (time.monotonic() - started))
                retries.append(dict(ms=ms, margin=margin))
                if ms >= 1000:
                    raise RuntimeError(f"{step}: missing toolbar background {retries}")
                time.sleep(.05)

        replay(folder, pointer, snap, 2)


def linux(backend, folder, window):
    sys.path.insert(0, str(ROOT / "ports/linux"))
    from pointer_fixture import fixture_pointer, snapshot, visible_snapshot
    time.sleep(1.3)

    def geometry():
        if backend == "x11":
            return window
        raw = subprocess.check_output(["swaymsg", "-t", "get_tree", "-r"])
        def nodes(node):
            yield node
            for child in node["nodes"] + node["floating_nodes"]:
                yield from nodes(child)
        node, = [n for n in nodes(json.loads(raw)) if n["name"] == "Adaptive toolbar"]
        r, inner = node["rect"], node["window_rect"]
        return json.dumps(dict(x=r["x"] + inner["x"], y=r["y"] + inner["y"],
                               width=inner["width"], height=inner["height"]))

    with fixture_pointer(backend, 1, geometry()) as pointer:
        def point(action, x=0):
            pointer(action, x, 140, delay=0)
        def snap(step):
            # A cold shader cache can leave the first frame black. Only
            # wait for initial mapping, never retry a mouse-up observation.
            read = visible_snapshot if step == "start" else snapshot
            read(backend, geometry(), str(folder / f"{step}.png"))
        replay(folder, point, snap, 0)


if __name__ == "__main__":
    mode, dest, source, *extra = sys.argv[1:]
    out = Path(dest).resolve()
    out.mkdir(exist_ok=True, parents=True)
    if mode in ("mac", "swiftui"):
        mac(source, out, mode, *extra)
    elif mode == "windows":
        windows(source, out)
    else:
        assert mode in ("x11", "wayland")
        linux(mode, out, source)
