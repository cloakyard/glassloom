"""Replay Glass Studio lens drags on private Xvfb and headless Sway displays.

Run as a regular user with the packages from ports/linux/Dockerfile.

    cargo build --locked --manifest-path ports/linux/Cargo.toml --example glass_studio --example fixture_pointer --example fixture_keyboard
    python3 ports/linux/glass_studio.py target/studio-drag
    python3 ports/linux/glass_studio.py target/studio-drag --verify
    python3 ports/linux/glass_studio.py target/studio-river --river
    python3 ports/linux/glass_studio.py target/studio-river --river --verify
    python3 ports/linux/glass_studio.py target/studio-grip --grip
    python3 ports/linux/glass_studio.py target/studio-grip --grip --verify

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
from PIL import Image, ImageOps

if __package__:
    from .pointer_fixture import fixture_pointer, read_frame, visible_snapshot
else:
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

# A constant grip leaves the pointer 55 pt left and 10 pt above centre.
# When released the lens travels proportionally with the available space.
GRIP_STOPS = {
    "rest": (314, 259, False),
    "compact-rest": (239, 237, False),
    "anchor": (490, 420, False),
    "compact-anchor": (415, 385, False),
    "hold": (490, 420, True),
    "compact-hold": (490, 420, True),
    "compact-nudge": (492, 422, True),
    "compact-clamp": (699.5, 529.5, True),
    "expand": (815, 579.5, True),
    "released": (490, 320, False),
    "compact-released": (415, 295, False),
    "restored": (490, 320, False),
    "before-Escape": (275, 420, True),
    "Escape": (490, 320, False),
    "after-Escape": (490, 320, False),
    "before-Tab": (340, 195, True),
    "Tab": (340, 195, False),
    "after-Tab": (340, 195, False),
    "regrip": (340, 195, True),
    "final": (490, 320, False),
}

# Clear circle, size 6, in the River delta demonstration. The first two
# resting positions do not overlap, so each reveals the other's backdrop.
RIVER_STOPS = {
    "park": (486, 407, False),
    "start": (248, 213, False),
    "hold": (248, 213, True),
    "bank": (479, 137, True),
    "channel": (350, 321, True),
    "west": (133, 246, True),
    "east": (371, 235, True),
    "land": (371, 235, False),
    "regrip": (371, 235, True),
    "south": (486, 407, True),
    "return": (165, 313, True),
    "home": (248, 213, True),
    "released": (248, 213, False),
}


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def frame(folder, name, size=(980, 640)):
    with Image.open(folder / f"{name}.png") as image:
        check(image.size == size, f"{name}: unexpected window size {image.size}")
        return np.asarray(image.convert("RGB"), dtype=np.int16)


def capsule(name, changed, x, y, held):
    # Ignore the 24 px software pointer in a headless Sway capture,
    # even after it has left the resting capsule.
    cols = np.flatnonzero(changed.sum(axis=0) >= 26)
    rows = np.flatnonzero(changed.sum(axis=1) >= 26)
    check(cols.size and rows.size, f"{name}: no visible lens")
    left, right, top, bottom = map(int, (cols[0], cols[-1], rows[0], rows[-1]))
    cx, cy = (left + right) / 2, (top + bottom) / 2
    w, h = right - left + 1, bottom - top + 1
    check(max(abs(cx - x), abs(cy - y)) <= 2,
          f"{name}: expected centre {(x, y)}, saw {(cx, cy)}")
    extra = 16 if held else 0
    check(max(abs(w - 243 - extra), abs(h - 105 - extra)) <= 4,
          f"{name}: incorrect lift or release {w}×{h}")
    check(changed.sum() > w * h * .5, f"{name}: not enough changed pixels")
    return [left, top, w, h]


def verify(folder):
    def load(name):
        return frame(folder, name)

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
        bounds[name] = capsule(name, changed, x, y, held)

    panel = np.s_[60:448, 633:945]
    check(np.array_equal(rest[panel], clear[panel]), "drag changed the inspector")
    toggle = np.s_[357:390, 875:935]
    change = np.max(np.abs(rest[toggle] - load("off")[toggle]), axis=2)
    check((change > 30).sum() > 400, "switch did not respond to a fresh click")
    check(np.array_equal(rest[toggle], load("on")[toggle]), "switch did not turn back on")
    return bounds


def verify_grip(folder):
    def load(name):
        return frame(folder, name, (830, 590) if name.startswith("compact-") else (980, 640))

    # Only compare against unobstructed pixels from the same client size.
    # Resizing changes the photo crop, caption and inspector position.
    backgrounds = {}
    for prefix in ("", "compact-"):
        name = prefix + "rest"
        x, y, _ = GRIP_STOPS[name]
        background = load(name).copy()
        patch = np.s_[y-66:y+66, x-133:x+133]
        background[patch] = load(prefix + "anchor")[patch]
        backgrounds[prefix] = background
    bounds = {}
    for name, stop in GRIP_STOPS.items():
        image = load(name)
        background = backgrounds["compact-" if name.startswith("compact-") else ""]
        changed = np.max(np.abs(image - background), axis=2) > 5
        # Verify, then exclude, the keyboard focus ring around the menu.
        menu = changed[20:70, 24:172]
        if name in ("Tab", "after-Tab"):
            check(menu.sum() > 500, f"{name}: keyboard focus did not reach the menu")
            menu[:] = False
        else:
            check(not menu.any(), f"{name}: unexpected menu change")
        bounds[name] = capsule(name, changed, *stop)
    # These comparisons stay exact even when the software pointer differs.
    for first, again in [("hold", "compact-hold"), ("released", "Escape"),
                         ("Escape", "after-Escape"), ("Tab", "after-Tab")]:
        check(bounds[first] == bounds[again], f"{again}: lens drifted from {first}")
    start, end = bounds["compact-hold"], bounds["compact-nudge"]
    check([end[i] - start[i] for i in range(2)] == [2, 2], "missed the 2 pt nudge after resize")
    for first, again in [("released", "restored"), ("before-Tab", "regrip"), ("released", "final")]:
        check(np.array_equal(load(first), load(again)), f"{again}: did not restore {first} pixels")
    return bounds


def river_controls(image, refraction=True):
    """Check visible selection and thumb positions after the last focus transfer."""
    red, green, blue = image.transpose(2, 0, 1)
    accent = (red < 90) & (green > 75) & (green < 170) & (blue > 200)
    check(accent[156:180, 744:834].sum() > 1200, "Circle is not selected")
    toggle = accent[357:390, 875:935].sum()
    check(toggle > 400 if refraction else toggle < 20, f"expected Refraction {'on' if refraction else 'off'}")
    check(not accent[254:271, 673:713].any(), "strength track still has a fill")
    check(np.min(image[259:265, 666:673]) > 235, "strength thumb did not reach Clear")
    check(np.min(image[583:589, 124:130]) > 235, "zoom thumb did not stay at 100%")


def river_circle(name, changed):
    x, y, held = RIVER_STOPS[name]
    diameter = 216 if held else 200
    # Measure the painted silhouette independently of the requested path.
    # The pointer (if present) is inside the lens throughout both drags.
    cols = np.flatnonzero(changed.sum(axis=0) >= 12)
    rows = np.flatnonzero(changed.sum(axis=1) >= 12)
    check(cols.size and rows.size, f"{name}: no visible circle")
    left, right, top, bottom = map(int, (cols[0], cols[-1], rows[0], rows[-1]))
    w, h = right - left + 1, bottom - top + 1
    cx, cy = (left + right + 1) / 2, (top + bottom + 1) / 2
    check(max(abs(cx - x), abs(cy - y)) <= 2,
          f"{name}: expected centre {(x, y)}, saw {(cx, cy)}")
    check(max(abs(w - diameter), abs(h - diameter)) <= 4,
          f"{name}: expected diameter {diameter}, saw {w}×{h}")
    # Reject a square with the correct bounding box, a stale trail or a
    # missing section of the rim. Test all eight arcs, including diagonals.
    yy, xx = np.nonzero(changed)
    dx, dy = xx + .5 - x, yy + .5 - y
    radius = np.hypot(dx, dy)
    check((radius > diameter / 2 + 4).sum() < 20, f"{name}: pixels outside the circle")
    check((radius < diameter * .4).sum() > .35 * diameter ** 2, f"{name}: missing glass interior")
    rim = np.abs(radius - diameter / 2) <= 5
    sectors = np.histogram(np.arctan2(dy[rim], dx[rim]), bins=8, range=(-np.pi, np.pi))[0]
    check(sectors.min() >= 100, f"{name}: incomplete glass rim")
    return [left, top, w, h]


def river_refraction(start, off, on):
    # Check refraction independently of the toggle's own animation. Compare
    # the body of the lens, excluding the cursor, outer rim and grip.
    river_controls(off, refraction=False)
    river_controls(on)
    y, x = np.ogrid[:640, :980]
    radius = np.hypot(x + .5 - 248, y + .5 - 213)
    outside = (radius > 105) & (x < 600)
    check(np.array_equal(on[outside], off[outside]), "refraction changed the backdrop")
    sample = (radius >= 35) & (radius <= 82)
    check(np.array_equal(start[sample], on[sample]), "refraction did not restore the lens")
    change = np.max(np.abs(on[sample] - off[sample]), axis=1)
    fraction = float((change > 5).mean())
    check(fraction > .1, f"refraction changed only {fraction:.2%} of the sampled lens")
    return round(fraction, 4)


def verify_river(folder):
    start = frame(folder, "start")
    park = frame(folder, "park")
    background = start.copy()
    background[100:326, 135:361] = park[100:326, 135:361]
    river_controls(start)
    # Compare the unobscured top of the photograph with the bundled River
    # delta JPEG at 100% cover scale. Exclude the menu, inspector and fade.
    with Image.open(ROOT / "crates/glassloom/examples/fieldwork/river.jpg") as photo:
        reference = np.asarray(ImageOps.fit(photo, (980, 640), method=Image.Resampling.BILINEAR))
    region = np.s_[80:360, 30:580]
    error = float(np.abs(reference[region] - background[region]).mean())
    check(error < 10, f"River delta photo or zoom differs, mean channel error {error:.2f}")
    bounds = {}
    for name in RIVER_STOPS:
        image = frame(folder, name)
        check(np.array_equal(start[:, 628:], image[:, 628:]), f"{name}: inspector changed")
        changed = np.max(np.abs(image - background), axis=2) > 5
        bounds[name] = river_circle(name, changed)
    check(np.array_equal(start, frame(folder, "released")), "return frame differs from start")
    for first, again in [("hold", "home"), ("east", "regrip")]:
        check(np.array_equal(frame(folder, first), frame(folder, again)), f"{again}: stale held frame")
    fraction = river_refraction(start, frame(folder, "off"), frame(folder, "on"))
    return bounds, round(error, 3), fraction


def river_drag(pointer, move, capture):
    def click(x, y):
        move(x, y)
        pointer("press")
        pointer("release", delay=.18)

    click(875, 574)  # Next photo
    click(789, 168)  # Circle
    for _ in range(3):
        click(922, 312)  # Size 3 → 6
    move(702, 262)
    pointer("press")
    move(648, 262)
    pointer("release")  # Strength 14% → Clear
    for name in ("park", "start"):
        click(*RIVER_STOPS[name][:2])
        capture(name, .55)
    for hold, route, end in [
        ("hold", ("bank", "channel", "west", "east"), "land"),
        ("regrip", ("south", "return", "home"), "released"),
    ]:
        pointer("press")
        capture(hold, .55)
        for name in route:
            move(*RIVER_STOPS[name][:2])
            capture(name, .2)
        pointer("release")
        capture(end, .55)
    for name in ("off", "on"):
        click(900, 372)
        move(592, 360)
        capture(name, .55)


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


def baseline_drag(pointer, move, capture):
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


def grip_drag(pointer, move, capture, resize, key):
    # A still pointer must keep the same off-centre grip while the compositor
    # resizes the client. Establish two clean backgrounds at each size first.
    # Keep the software cursor within the part of both reference captures
    # that will be replaced with the unobstructed photograph.
    move(280, 255)
    capture("rest")
    resize(830, 590)
    capture("compact-rest")
    resize(980, 640)
    move(490, 420)
    pointer("press")
    pointer("release")
    capture("anchor", .6)
    resize(830, 590)
    capture("compact-anchor")
    resize(980, 640)
    move(435, 410)
    pointer("press")
    capture("hold", .6)
    resize(830, 590)
    capture("compact-hold")
    move(437, 412)
    capture("compact-nudge")
    move(760, 575)
    capture("compact-clamp")
    resize(980, 640)
    capture("expand")
    move(435, 310)
    pointer("release")
    capture("released", .6)
    resize(830, 590)
    capture("compact-released")
    resize(980, 640)
    capture("restored")

    # Escape rolls back. Transferring keyboard focus keeps the last valid
    # position. Neither accepts a stale move or up from the old drag.
    for shortcut, x, y in [("Escape", 220, 410), ("Tab", 285, 185)]:
        move(435, 310)
        pointer("press")
        move(x, y)
        capture(f"before-{shortcut}", .6)
        key(shortcut)
        capture(shortcut, .6)
        move(510, 297)
        pointer("release")
        capture(f"after-{shortcut}", .6)
    move(285, 185)
    pointer("press")
    capture("regrip", .6)
    move(435, 310)
    pointer("release")
    capture("final", .6)


def replay(backend, geometry, folder, route, pid, keyboard):
    frames = {}
    visible_snapshot(backend, geometry, folder / "launch.png")
    with fixture_pointer(backend, 1, lambda: geometry) as pointer:
        def move(x, y):
            pointer("move", x, y, delay=.008)

        def capture(name, pause=.35):
            time.sleep(pause)
            frames[name] = read_frame(backend, geometry)

        def key(name):
            if backend == "x11":
                subprocess.run(["xdotool", "key", name], check=True)
            else:
                keyboard.stdin.write(name.encode() + b"\n")
                keyboard.stdin.flush()
                check(keyboard.stdout.readline().strip() == b"ok", f"could not send {name}")

        def resize(width, height):
            nonlocal geometry
            if backend == "x11":
                subprocess.run(["xdotool", "windowsize", "--sync", geometry, str(width), str(height)],
                               check=True, timeout=5)
            else:
                # Pin the top-left so the stationary pointer stays fixed
                # relative to the window, even under Sway's centred resize.
                origin = json.loads(geometry)
                command = (f"[pid={pid}] resize set width {width} px height {height} px, "
                           f"move position {origin['x']} px {origin['y']} px")
                subprocess.run(["swaymsg", command], check=True, stdout=subprocess.DEVNULL)
                origin.update(width=width, height=height)
                wait_for(lambda: sway_window(pid) == origin, "resized client")
                geometry = json.dumps(origin)
            time.sleep(.25)

        if route is grip_drag:
            route(pointer, move, capture, resize, key)
        else:
            route(pointer, move, capture)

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


def session(backend, folder, examples, route):
    # This process runs on a dedicated session bus with a temporary HOME.
    with ExitStack() as stack:
        keyboard = None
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
        replay(backend, geometry, folder, route, app.pid, keyboard)


def capture(backend, folder, examples, route):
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
        if route is river_drag:
            command.append("--river")
        elif route is grip_drag:
            command.append("--grip")
        if backend == "x11":
            command = ["xvfb-run", "-a", "-s", "-screen 0 1024x720x24 -nolisten tcp", *command]
        run = subprocess.run(command, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=100)
        check(run.returncode == 0, f"{backend} failed, see {folder / 'session.log'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--examples", type=Path, default=ROOT / "ports/linux/target/debug/examples")
    parser.add_argument("--verify", action="store_true", help="check existing PNGs without opening a display")
    routes = parser.add_mutually_exclusive_group()
    routes.add_argument("--river", action="store_true", help="test Clear circle drags on River delta")
    routes.add_argument("--grip", action="store_true", help="test resize, Escape and Tab during a drag")
    parser.add_argument("--session", choices=BACKENDS, help=argparse.SUPPRESS)
    args = parser.parse_args()
    examples = args.examples.resolve()
    route = grip_drag if args.grip else river_drag if args.river else baseline_drag
    if args.session:
        session(args.session, args.output, examples, route)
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
                capture(name, folder, examples, route)
                check(binary == digest(examples / "glass_studio"), f"{name}: binary changed during capture")
            check(build in (None, binary), "X11 and Wayland builds differ")
            build = binary
            if args.grip:
                measurements = verify_grip(folder)
                keys = measurements
            elif args.river:
                measurements, error, fraction = verify_river(folder)
                keys = (*RIVER_STOPS, "off", "on")
            else:
                measurements = verify(folder)
                keys = (*STOPS, "off", "on")
            hashes = {key: digest(folder / f"{key}.png") for key in keys}
            report = dict(backend=name, binary=binary, bounds=measurements, png_sha256=hashes)
            if args.river:
                report.update(scenario="river", photo_mae=error, refraction_changed=fraction)
            elif args.grip:
                report.update(scenario="grip")
            if args.verify:
                check(saved == report, f"{name}: images or measurements differ from {path}")
            else:
                path.write_text(json.dumps(report, indent=2) + "\n")
            print(f"{name} passed {len(measurements)} lens positions and inspector checks")
