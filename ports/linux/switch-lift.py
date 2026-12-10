"""Time the first two held presses in a fresh GPUI process without prior interaction."""
import json
import os
from pathlib import Path
import sys
import time

import numpy as np
from PIL import Image
from pointer_fixture import fixture_pointer, snapshot

backend, scale, geometry, out = sys.argv[1:]
scale, out = int(scale), Path(out)
frames, events = [], []
size = 80*scale, 52*scale
launch = float(os.environ["GLASS_LAUNCH"])
immediate = os.environ["GLASS_IMMEDIATE"] == "1"
startup = geometry == "-"
turn = None
submit = "GLASS_SWITCH_SUBMIT" in os.environ


def capture(start):
    path = out/"sample.png"
    before = time.monotonic()
    snapshot(backend, geometry, str(path))
    after = time.monotonic()
    with Image.open(path) as image:
        assert image.size == (360*scale, 200*scale)
        frames.append(image.crop(tuple(v*scale for v in (140, 74, 220, 126))).convert("RGB"))
    path.unlink()
    return [round(1000*(t-start), 3) for t in (before, after)]


with fixture_pointer(backend, scale, lambda: geometry) as pointer:
    if startup:
        # Import image codecs and connect the virtual seat in parallel with
        # the app. The first screenshot still has to prove the thumb is visible.
        mapped = Path(os.environ["XDG_RUNTIME_DIR"])/"mapped"
        while not mapped.exists():
            assert time.monotonic()-launch < 10, "Window never mapped"
            time.sleep(.002)
        geometry = mapped.read_text().strip()
    # The settings portal can deliver Dark after a light first frame.
    # Record that discrepancy and only compare presses in the requested theme.
    dark = os.environ.get("GLASS_APPEARANCE") == "dark"
    other_appearance = 0
    while True:
        visible = capture(launch)
        row = np.asarray(frames[-1])[26*scale]
        if (row.min(axis=1) > 235).sum() == 32*scale:
            if (row[58*scale, 0] > 56) == dark:
                break
            other_appearance += 1
        frames.pop()
        assert time.monotonic()-launch < 5, "No resting switch in the requested appearance"
    if os.environ.get("GLASS_SWITCH_TURN") == "1":
        # Reverse during launch, then check that a worker
        # reply cannot repaint a released thumb or publish a stale value.
        assert startup and not immediate
        pointer("move", 172, 100)
        start = time.monotonic()
        pointer("press", delay=.035)
        pointer("move", 190, 100, delay=.205)
        turn = dict(press_ms=round(1000*(start-launch), 3), right=capture(start))
        pointer("move", 164, 100, delay=.085)
        turn["back"] = capture(start)
        release = time.monotonic()
        pointer("release", delay=.40)
        turn["release_ms"] = round(1000*(release-start), 3)
        turn["settled"] = capture(release)
        time.sleep(.55)
        turn["late"] = capture(release)
    elif not immediate:
        time.sleep(1)
    for name in ("first", "repeat"):
        early = submit and name == "first"
        pointer("move", 172, 100, delay=0 if early else .05)
        capture(time.monotonic())
        start = time.monotonic()
        before = time.time_ns() // 1000
        pointer("press", delay=0)
        after = time.time_ns() // 1000
        sent = time.monotonic()
        samples = []
        while time.monotonic() - start < .80:
            samples.append(capture(start))
            time.sleep(.006)
        samples.append(capture(start))
        # Cross the drag threshold on the original side, then release without toggling.
        pointer("move", 164, 100)
        pointer("release", delay=.8)
        capture(time.monotonic())
        events.append(dict(name=name, press_ms=round(1000*(start-launch), 3),
                           sent_ms=round(1000*(sent-start), 3), samples_ms=samples))
        if early:
            events[-1]["dispatch_us"] = [before, after]

atlas = Image.new("RGB", (size[0], size[1]*len(frames)))
for i, frame in enumerate(frames):
    atlas.paste(frame, (0, i*size[1]))
atlas.save(out/"lift.png")
print(json.dumps(dict(backend=backend, scale=scale, startup=startup, turn=turn, immediate=immediate,
                      other_appearance=other_appearance, visible_ms=visible, events=events), indent=2))
