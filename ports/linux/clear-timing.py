"""Capture three lenses in the same buffer and bracket each observation on the input clock."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from PIL import Image


backend, scale, geometry, output = sys.argv[1:]
scale, output = int(scale), Path(output)
frames, samples, events = [], [], []
epoch = time.time_ns() // 1000
start = time.monotonic_ns()
if backend == "wayland":
    rect = json.loads(geometry)
    region = f"{rect['x']+278},{rect['y']} 4x360"
    grab = ["grim", "-g", region, "-t", "ppm", "-"]
else:
    region = f"{4*scale}x{360*scale}+{278*scale}+0"
    grab = ["import", "-window", geometry, "-crop", region, "-depth", "8", "ppm:-"]


def now():
    return (time.monotonic_ns() - start) / 1e6


def sample():
    begin = now()
    pixels = subprocess.check_output(grab, timeout=3)
    end = now()
    with Image.open(io.BytesIO(pixels)) as image:
        assert image.size == (4*scale, 360*scale)
        frames.append(image.convert("RGB"))
    samples.append([round(begin, 3), round(end, 3)])


interrupt = os.environ.get("GLASS_CLEAR_INTERRUPT")
if interrupt:
    # The X11 window can map before the first frame is visible.
    while "glass-worker " not in (output/"window.log").read_text():
        assert now() < 3000, "no preparation worker"
        time.sleep(.004)
    while True:
        sample()
        if max(hi-lo for lo, hi in frames[-1].getextrema()) > 50:
            break
        assert now() < 3000, "chart is still blank"
else:
    sample()
states = ("clear", "quarter", "regular", "frosted", "return", "bare", "clear")
if interrupt == "dismiss":
    states = ("clear", "bare", *states)
for i, state in enumerate(states):
    # Sample while the virtual keyboard is still connected. Waiting for wtype
    # to exit first includes its key-release and disconnect delays in the result.
    event = {"state": state, "sent_ms": round(now(), 3)}
    key = "Escape" if i == 1 and interrupt == "dismiss" else "c"
    command = ["xdotool", "key", key] if backend == "x11" else [
        "wtype", "-s", "15" if interrupt else "120", "-P", key, "-s", "30" if interrupt else "70", "-p", key]
    duration = 1200
    if interrupt:
        # Retarget during preparation, wait through completion, then exercise warm draws.
        duration = 80 if i == 0 else 1200 if i == 1 else 350
    with subprocess.Popen(command) as delivery:
        while now() - event["sent_ms"] < duration:
            sample()
            time.sleep(.004)
        assert delivery.wait(timeout=2) == 0
    events.append(event)
assert abs((time.time_ns()//1000-epoch)/1000-now()) < 3, "input and capture clocks moved apart"
inputs = [line.split() for line in (output/"window.log").read_text().splitlines() if line.startswith("chart-input ")]
for event, (_, state, timestamp) in zip(events, inputs, strict=True):
    assert int(state) == ("bare", "clear", "quarter", "regular", "frosted", "return").index(event["state"])
    event["handled_ms"] = (int(timestamp)-epoch)/1000

# Place vertical strips side by side, preserving the entire 360 pt column from each sample.
atlas = Image.new("RGB", (4*scale*len(frames), 360*scale))
for i, image in enumerate(frames):
    atlas.paste(image, (i*4*scale, 0))
atlas.save(output/"strips.png")
(output/"timing.json").write_text(json.dumps(dict(scale=scale, backend=backend, appearance=os.environ["GLASS_APPEARANCE"],
    events=events, samples_ms=samples), indent=2)+"\n")
