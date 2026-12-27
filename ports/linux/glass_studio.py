"""Replay Glass Studio lens drags on private Xvfb and headless Sway displays.

Run as a regular user with the packages from ports/linux/Dockerfile.

    cargo build --locked --manifest-path ports/linux/Cargo.toml --example glass_studio --example fixture_pointer --example fixture_keyboard
    python3 ports/linux/glass_studio.py target/studio-drag
    python3 ports/linux/glass_studio.py target/studio-drag --verify

Use a new output directory for each run and --examples DIR for another build
directory. The probe uses CPU Vulkan at 1×. Offline checks require Pillow and NumPy.
"""
import argparse
from contextlib import ExitStack, contextmanager
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import numpy as np
from PIL import Image

from pointer_fixture import fixture_pointer, read_frame, visible_snapshot


ROOT = Path(__file__).resolve().parents[2]
BACKENDS = ("x11", "wayland")
# Each tuple describes a visible centre and whether the button is still down.
# The right edge leaves 8 pt for expansion, even while passing over the controls.
STOPS = {
    "rest": (313, 259, False),
    "held": (313, 259, True),
    "turn": (472, 184, True),
    "reversed": (180, 365, True),
    "return": (416, 286, True),
    "regrip": (416, 286, True),
    "offset": (252, 176, True),
    "released": (252, 176, False),
    "idle": (252, 176, False),
    "corner": (366, 132, True),
    "photo": (156, 400, True),
    "slider": (765, 262, True),
    "picker": (752, 168, True),
    "switch": (849, 372, True),
    "dropped": (849, 372, False),
    "clear": (380, 380, False),
}


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def verify(folder):
    def load(name):
        with Image.open(folder / f"{name}.png") as image:
            check(image.size == (980, 640), f"{name}: unexpected window size {image.size}")
            return np.asarray(image.convert("RGB"), dtype=np.int16)

    # A second resting position exposes the photo under the initial lens.
    # Keep the original inspector and avoid using any held frame as a
    # reference, so a stuck grab is attributed to its first missed move.
    rest = load("rest")
    clear = load("clear")
    background = rest.copy()
    background[180:320, 165:450] = clear[180:320, 165:450]
    bounds = {}
    for name, (x, y, held) in STOPS.items():
        changed = np.max(np.abs(load(name) - background), axis=2) > 5
        # Ignore the 24 px software pointer in a headless Sway capture,
        # even after it has left the resting capsule.
        cols = np.flatnonzero(changed.sum(axis=0) >= 26)
        rows = np.flatnonzero(changed.sum(axis=1) >= 26)
        check(cols.size and rows.size, f"{name}: no visible lens")
        left, right, top, bottom = map(int, (cols[0], cols[-1], rows[0], rows[-1]))
        cx, cy = (left + right) / 2, (top + bottom) / 2
        w, h = right - left + 1, bottom - top + 1
        bounds[name] = [left, top, w, h]
        check(max(abs(cx - x), abs(cy - y)) <= 2,
              f"{name}: expected centre {(x, y)}, saw {(cx, cy)}")
        extra = 16 if held else 0
        check(max(abs(w - 243 - extra), abs(h - 105 - extra)) <= 4,
              f"{name}: incorrect lift or release {w}×{h}")
        check(changed.sum() > w * h * .5, f"{name}: not enough changed pixels")

    panel = np.s_[60:448, 633:945]
    check(np.array_equal(rest[panel], clear[panel]), "drag changed the inspector")
    toggle = np.s_[357:390, 875:935]
    change = np.max(np.abs(rest[toggle] - load("off")[toggle]), axis=2)
    check((change > 30).sum() > 400, "switch did not respond to a fresh click")
    check(np.array_equal(rest[toggle], load("on")[toggle]), "switch did not turn back on")
    return bounds


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


def replay(backend, geometry, folder):
    frames = {}
    visible_snapshot(backend, geometry, folder / "launch.png")
    with fixture_pointer(backend, 1, geometry) as pointer:
        def move(x, y):
            pointer("move", x, y, delay=.008)

        def capture(name, pause=.35):
            time.sleep(pause)
            frames[name] = read_frame(backend, geometry)

        move(314, 260)
        capture("rest")
        pointer("press")
        capture("held")
        move(473, 185)
        capture("turn", .12)
        move(335, 258)
        move(181, 366)
        capture("reversed", .12)
        move(285, 321)
        move(417, 287)
        capture("return")

        # Grab 7 pt inside the resting right rim while it is retracting.
        # A grab relative to the expanded rim would jump on the next move.
        pointer("release", delay=.008)
        move(532, 287)
        pointer("press", delay=.008)
        capture("regrip")
        move(368, 177)
        capture("offset")
        pointer("release")
        capture("released", .55)
        move(480, 400)
        capture("idle")

        # Inside the bounding box, beyond the capsule's curved edge.
        # The photo takes the press and the next rapid pickup.
        move(366, 132)
        pointer("press")
        capture("corner")
        pointer("release", delay=0)
        move(156, 400)
        pointer("press")
        capture("photo")
        for name, (x, y) in (("slider", (765, 262)), ("picker", (752, 168)),
                             ("switch", (900, 372))):
            move(x, y)
            capture(name)
        pointer("release")
        capture("dropped", .55)
        move(380, 380)
        pointer("press")
        pointer("release")
        capture("clear", .6)
        for name in ("off", "on"):
            move(900, 372)
            pointer("press")
            pointer("release")
            move(500, 380)
            capture(name, .65)

    # Avoid PNG encoding in the middle of the live gesture.
    for name, frame in frames.items():
        with Image.open(io.BytesIO(frame)) as image:
            image.save(folder / f"{name}.png")


@contextmanager
def running(*command, **kwargs):
    with subprocess.Popen(command, **kwargs) as process:
        try:
            yield process
        finally:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()


def wait_for(query, what):
    for _ in range(120):
        result = query()
        if result:
            return result
        time.sleep(.1)
    raise RuntimeError(f"Timed out waiting for {what}")


def sway_window(pid):
    def find(node):
        if node.get("pid") == pid:
            return node["rect"]
        for child in node["nodes"] + node["floating_nodes"]:
            result = find(child)
            if result:
                return result
    return find(json.loads(subprocess.check_output(["swaymsg", "-rt", "get_tree"])))


def session(backend, folder, examples):
    # This process runs on a dedicated session bus with a temporary HOME.
    with ExitStack() as stack:
        if backend == "wayland":
            home = Path(os.environ["XDG_RUNTIME_DIR"])
            config = home / "sway.conf"
            config.write_text("output * resolution 1024x720 scale 1\nxwayland disable\n"
                              "seat seat0 fallback true\ndefault_border none\n"
                              'for_window [title="^Glass Studio"] floating enable, '
                              'resize set width 980 px height 640 px, move position center\n')
            stack.enter_context(running("sway", "--unsupported-gpu", "-c", str(config)))
            os.environ["SWAYSOCK"] = str(wait_for(lambda: next(home.glob("sway-ipc.*.sock"), None), "Sway"))
            def wayland_socket():
                return next((path.name for path in home.glob("wayland-*") if path.is_socket()), None)

            os.environ["WAYLAND_DISPLAY"] = wait_for(wayland_socket, "Wayland socket")
            subprocess.run(["dbus-update-activation-environment", "WAYLAND_DISPLAY"], check=True)
            keyboard = stack.enter_context(running(examples / "fixture_keyboard",
                                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE))
            check(keyboard.stdout.readline().strip() == b"ready", "no virtual keyboard")
        else:
            stack.enter_context(running("openbox"))
        app = stack.enter_context(running(ROOT / "scripts/ubuntu-software-vulkan", examples / "glass_studio"))
        if backend == "wayland":
            geometry = json.dumps(wait_for(lambda: sway_window(app.pid), "Glass Studio"))
        else:
            geometry = subprocess.check_output(["xdotool", "search", "--sync", "--onlyvisible",
                                                "--pid", str(app.pid)], text=True, timeout=15).strip()
            check(geometry.isdigit(), "expected one Glass Studio window")
        replay(backend, geometry, folder)


def capture(backend, folder, examples):
    folder.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as home, (folder / "session.log").open("wb") as log:
        env = dict(os.environ)
        for key in ("DISPLAY", "WAYLAND_DISPLAY", "WAYLAND_SOCKET", "SWAYSOCK", "ZED_HEADLESS"):
            env.pop(key, None)
        env.update(HOME=home, XDG_RUNTIME_DIR=home, XDG_SESSION_TYPE=backend,
                   GLASS_FIXTURE_POINTER=str(examples / "fixture_pointer"), GPUI_X11_SCALE_FACTOR="1",
                   XCURSOR_SIZE="24",
                   WLR_BACKENDS="headless", WLR_RENDERER="pixman", WLR_LIBINPUT_NO_DEVICES="1")
        command = ["dbus-run-session", "--", sys.executable, "-B", __file__, str(folder),
                   "--examples", str(examples), "--session", backend]
        if backend == "x11":
            command = ["xvfb-run", "-a", "-s", "-screen 0 1024x720x24 -nolisten tcp", *command]
        run = subprocess.run(command, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=100)
        check(run.returncode == 0, f"{backend} failed, see {folder / 'session.log'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--examples", type=Path, default=ROOT / "ports/linux/target/debug/examples")
    parser.add_argument("--verify", action="store_true", help="check existing PNGs without opening a display")
    parser.add_argument("--session", choices=BACKENDS, help=argparse.SUPPRESS)
    args = parser.parse_args()
    examples = args.examples.resolve()
    if args.session:
        session(args.session, args.output, examples)
    else:
        build = None
        for name in BACKENDS:
            folder = args.output / name
            path = folder / "bounds.json"
            if args.verify:
                saved = json.loads(path.read_text())
                binary = saved["binary"]
                check(len(binary) == 64 and all(c in "0123456789abcdef" for c in binary),
                      f"{name}: invalid binary SHA-256")
            else:
                binary = digest(examples / "glass_studio")
                capture(name, folder, examples)
                check(binary == digest(examples / "glass_studio"), f"{name}: binary changed during capture")
            check(build in (None, binary), "X11 and Wayland builds differ")
            build = binary
            measurements = verify(folder)
            hashes = {key: digest(folder / f"{key}.png") for key in (*STOPS, "off", "on")}
            report = dict(backend=name, binary=binary, bounds=measurements, png_sha256=hashes)
            if args.verify:
                check(saved == report, f"{name}: images or measurements differ from {path}")
            else:
                path.write_text(json.dumps(report, indent=2) + "\n")
            print(f"{name} passed {len(measurements)} lens positions and inspector checks")
