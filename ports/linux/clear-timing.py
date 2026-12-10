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


sample()
for state in ("clear", "quarter", "regular", "frosted", "return", "bare", "clear"):
    # Sample while the virtual keyboard is still connected. Waiting for wtype
    # to exit first includes its key-release and disconnect delays in the result.
    event = {"state": state, "sent_ms": round(now(), 3)}
    command = ["xdotool", "key", "c"] if backend == "x11" else ["wtype", "-s", "120", "-P", "c", "-s", "70", "-p", "c"]
    with subprocess.Popen(command) as delivery:
        while now() - event["sent_ms"] < 1200:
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
