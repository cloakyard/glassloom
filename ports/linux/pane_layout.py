"""Replay the public examples on an isolated X11 or Sway desktop."""
from contextlib import contextmanager
from datetime import datetime
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from atspi_fixture import Atspi, descendants, eventually, example_application
from pointer_fixture import fixture_pointer, read_frame
from preferences_orca import announcements
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from pane_replay import INTERACTION, STEPS, STROKE, replay

pid, factor, window, path, *display = sys.argv[1:]
backend = display[0] if display else "x11"
scale = float(factor)
out = Path(path)
name = os.environ["GLASS_PANE_LAYOUT"]
phase = os.environ["GLASS_PANE_PHASE"]
app = example_application(int(pid))
app.set_cache_mask(Atspi.Cache.NONE)
history = {}
interactive = phase == "interaction"
cases = INTERACTION if interactive else STEPS
steps = {s.name: s for s in cases[name][phase]}
move_started = None


def resize(w, h):
    global window
    if backend == "x11":
        subprocess.run(["xdotool", "windowsize", "--sync", window, str(round(w*scale)), str(round(h*scale))], check=True)
    else:
        subprocess.run(["swaymsg", f"[pid={pid}] resize set width {w} px height {h} px"],
                       check=True, stdout=subprocess.DEVNULL)

        def bounds():
            rect = subprocess.check_output(
                ["jq", "-c", "--argjson", "pid", pid, '.. | objects | select(.pid? == $pid) | .rect'],
                input=subprocess.check_output(["swaymsg", "-rt", "get_tree"])).decode().strip()
            if rect:
                box = json.loads(rect)
                if (box["width"], box["height"]) == (w, h):
                    return rect

        window = eventually(bounds, f"Expected {w} × {h} client")
    time.sleep(.15)


def key(code):
    subprocess.run(["xdotool", "key", code] if backend == "x11" else
                   ["wtype", "-s", "70", "-k", code, "-s", "70"], check=True)


def positions(image, mirrored):
    # Measure the boundaries between broad fills without consulting AT-SPI.
    # Both the keyboard focus strip and the thin rule are symmetric.
    def edge(line, left, right):
        a = next(i for i, color in enumerate(reversed(line)) if color == left)
        b = line.index(right)
        return ((len(line)-a+b)/scale-1)/2

    y = round((38 if name == "splits" else 141)*scale)
    line = [image.getpixel((x, y)) for x in range(image.width)]
    if mirrored:
        line.reverse()
    if name == "scroll_bars":
        violet = (101, 87, 162)
        panel = line[-round(9*scale)]
        if panel == violet:
            return []
        if panel == line[round(9*scale)] and panel in ((243, 243, 245), (37, 37, 40)):
            return []
        return [edge(line[::-1], panel, violet)]
    x = round(30*scale) if mirrored else image.width-round(30*scale)
    column = [image.getpixel((x, y)) for y in range(image.height)]
    blue = (35, 97, 125)
    return [edge(line, (24, 41, 64), blue), edge(column, blue, (52, 71, 100))]


def sample(stage, mirrored):
    global move_started
    started = move_started or time.perf_counter()
    move_started = None
    expected = steps[stage].sizes
    observations = []
    first = None
    while True:
        data = read_frame(backend, window)
        elapsed = round((time.perf_counter()-started)*1000, 2)
        image = Image.open(BytesIO(data)).convert("RGB")
        try:
            sizes = positions(image, mirrored)
        except (StopIteration, ValueError):
            sizes = None
        observations.append(dict(ms=elapsed, sizes=sizes))
        matched = sizes is not None and len(sizes) == len(expected) and all(
            abs(round((a+.5)*scale*2) - (b+.5)*scale*2) <= 2 for a, b in zip(sizes, expected))
        if matched and len(observations) >= 2 and observations[-2]["sizes"] == sizes:
            break
        if first is None and len(observations) == 1 and not matched:
            first = image
        if elapsed > 4000:
            image.save(out/(stage+".png"))
            raise RuntimeError((stage, expected, observations[-5:]))
        time.sleep(.025)
    if first is not None:
        first.save(out/(stage+"-first.png"))
    image.save(out/(stage+".png"))
    # Allow one more notification turn for the accessibility tree.
    time.sleep(.08)
    values, focused = {}, []
    for node in descendants(app):
        node.clear_cache()
        label = node.get_name()
        if node.get_role_name() == "separator":
            v = node.get_value_iface()
            assert label not in values
            values[label] = [v.get_current_value(), v.get_minimum_value(), v.get_maximum_value()]
        if node.get_state_set().contains(Atspi.StateType.FOCUSED):
            focused.append(label)
    history[stage] = dict(values=values, focused=focused, samples=observations)
    (out/"states.json").write_text(json.dumps(history, indent=2)+"\n")


if backend == "x11":
    subprocess.run(["xdotool", "windowmove", window, "0", "0"], check=True)
resize(720, 480 if name == "splits" else 400)
# The first shader compilation can outlast a gesture on software Vulkan.
# Do not send input to an unmapped or still-black surface.
started = time.monotonic()


def painted():
    with Image.open(BytesIO(read_frame(backend, window))) as image:
        return image.convert("L").getextrema() != (0, 0)


eventually(painted, "No initial pane frame before input")
(out/"ready.json").write_text(json.dumps({"waitMs": round((time.monotonic()-started)*1000)}))
with fixture_pointer(backend, scale, lambda: window) as pointer:
    @contextmanager
    def drag(x, y, end_x, end_y):
        global move_started
        pointer("move", x, y)
        pointer("press")
        try:
            move_started = time.perf_counter()
            pointer("move", end_x, end_y, delay=0)
            yield
        finally:
            pointer("release")
            pointer("move", 8, 8)

    def click(x, y):
        pointer("move", x, y)
        pointer("press")
        pointer("release")
        pointer("move", 8, 8)

    @contextmanager
    def sweep(stage, x, y, dx, dy):
        # Send the next move after one readback, even if the compositor
        # still shows the last position. Encode PNGs only after release.
        pointer("move", x, y)
        pointer("press")
        frames = []
        start = time.perf_counter()
        try:
            for distance in STROKE:
                sent = time.perf_counter()
                pointer("move", x + dx*distance, y + dy*distance, delay=0)
                data = read_frame(backend, window)
                end = time.perf_counter()
                image = Image.open(BytesIO(data)).convert("RGB")
                frames.append((dict(distance=distance, sizes=positions(image, False),
                                    sentMs=round(1000*(sent-start), 2), readMs=round(1000*(end-start), 2)), image))
            yield
        finally:
            pointer("release")
            pointer("move", 8, 8)
        for i, (_, image) in enumerate(frames):
            image.save(out/f"{stage}-{i}.png")
        (out/f"{stage}.json").write_text(json.dumps([f for f, _ in frames], indent=2)+"\n")

    reader = os.environ["GLASS_PANE_ORCA"] if interactive else None
    with announcements(backend, out, key, executable=reader) as starts:
        start = datetime.now()

        def observe(stage, mirrored):
            global start
            if starts is not None:
                starts[stage] = start
            sample(stage, mirrored)
            if starts is not None:
                time.sleep(.4)
                start = datetime.now()

        replay(name, phase, drag=drag, resize=resize, key=key, click=click, sample=observe, sweep=sweep)
