"""Observe the first visible toolbar and two focus transfers without any control input."""
import io
import json
from pathlib import Path
import subprocess
import sys
import time

from PIL import Image

from pointer_fixture import read_frame


def now():
    return time.time_ns() // 1000


def run(folder, scale, window, backend):
    frames = {}
    timeline = []
    phases = {}

    def capture(phase, duration):
        phases[phase] = now()
        start = time.monotonic()
        previous = timeline[-1][2] if timeline else None
        visible = None
        changed = start
        while True:
            a = now()
            pixels = read_frame(backend, window)
            b = now()
            frame = frames.get(pixels)
            if frame is None:
                image = Image.open(io.BytesIO(pixels))
                frame = f"frame-{len(frames)}" if image.convert("L").getextrema()[1] else "blank"
                frames[pixels] = frame
            if not timeline or timeline[-1][2] != frame:
                changed = time.monotonic()
            timeline.append([a, b, frame])
            if frame != "blank" and visible is None:
                visible = time.monotonic()
            elapsed = time.monotonic()
            # A logged render may precede visible pixels. Keep the entire
            # transition and wait for a different image to settle. On timeout
            # save the trace anyway so the grader can report the missed state.
            settled = frame != "blank" and frame != previous and elapsed - changed >= .35
            if settled and visible is not None and elapsed - visible >= duration:
                return
            if elapsed - start > 7:
                return
            time.sleep(.016)

    def focus(active):
        if backend == "x11":
            subprocess.run(["xdotool", "windowfocus", "--sync", window if active else other], check=True)
        else:
            title = "Glass sampler" if active else "Glass focus fixture"
            subprocess.run(["swaymsg", f'[title="^{title}$"]', "focus"], check=True, stdout=subprocess.DEVNULL)

    capture("launch", 1.5)
    # Keep a second client outside the sampled region. No pointer or key
    # events are sent to the toolbar during the observation.
    phases["companion"] = now()
    if backend == "x11":
        command = ["xmessage", "-title", "Glass focus fixture", "-geometry", "90x50+1120+820", "Focus"]
    else:
        command = [sys.executable, "-c", """
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
w = Gtk.Window(title="Glass focus fixture")
w.set_default_size(120, 80)
w.show_all()
Gtk.main()
"""]
    helper = subprocess.Popen(command)
    try:
        if backend == "x11":
            other = subprocess.check_output(["xdotool", "search", "--sync", "--onlyvisible", "--name",
                                             "^Glass focus fixture$"], timeout=6, text=True).strip()
        else:
            for _ in range(60):
                if "Glass focus fixture" in subprocess.check_output(["swaymsg", "-t", "get_tree"], text=True):
                    break
                time.sleep(.1)
            else:
                raise RuntimeError("Second window never appeared")
        focus(False)
        capture("inactive", .75)
        focus(True)
        capture("restored", .75)
    finally:
        helper.terminate()
        helper.wait(timeout=5)

    events = []
    for line in (folder / "app.log").read_text().splitlines():
        if line.startswith("sampler "):
            _, timestamp, event, active = line.split()
            events.append([int(timestamp), event, active == "true"])
    for pixels, frame in frames.items():
        if frame != "blank":
            Image.open(io.BytesIO(pixels)).save(folder / f"{frame}.png")
    baseline = min(phases["launch"], events[0][0])
    report = dict(backend=backend, scale=scale, phases_us={k: v-baseline for k, v in phases.items()},
                  events_us=[[t-baseline, event, active] for t, event, active in events],
                  captures_us=[[a-baseline, b-baseline, key] for a, b, key in timeline])
    (folder / "activation.json").write_text(json.dumps(report) + "\n")


if __name__ == "__main__":
    _, scale, window, folder, *display = sys.argv[1:]
    run(Path(folder), float(scale), window, display[0] if display else "x11")
