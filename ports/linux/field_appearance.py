"""Test prompt and ring changes with real X11 input. Requires xdotool, NumPy and Pillow.

cargo build --locked --manifest-path ports/linux/Cargo.toml --example fixture_fields
xvfb-run -a python3 ports/linux/field_appearance.py ports/linux/target/debug/examples/fixture_fields
"""
import subprocess
import sys
import time

import numpy as np
from PIL import ImageGrab


def xdo(*args):
    if args[0] == "key":
        args = ("key", "--delay", "60", *args[1:])
    return subprocess.check_output(["xdotool", *args], text=True, timeout=30).strip()


def frame():
    return np.asarray(ImageGrab.grab(bbox=(x, y, x + 320, y + 252)), dtype=int)


def wait_for(check, message):
    deadline = time.monotonic() + 15
    previous = None
    while time.monotonic() < deadline:
        pixels = frame()
        # Focus traversal can schedule a second paint for the caret.
        if check(pixels) and np.array_equal(previous, pixels):
            return pixels
        previous = pixels
        time.sleep(0.04)
    raise AssertionError(message)


def prompt(pixels):
    # Both fixture colors have a strong red channel on the neutral card.
    return (pixels[:, :, 0] - pixels[:, :, 1] > 70).sum() > 12


def blue(pixels, threshold=70):
    return (pixels[:, :, 2] - pixels[:, :, 0] > threshold).sum()


app = subprocess.Popen([sys.argv[1]])
try:
    window = xdo("search", "--sync", "--onlyvisible", "--name", "^Glassloom field appearance$").splitlines()[0]
    xdo("windowfocus", "--sync", window)
    geom = dict(line.split("=") for line in xdo("getwindowgeometry", "--shell", window).splitlines())
    x, y = int(geom["X"]), int(geom["Y"])
    assert (geom["WIDTH"], geom["HEIGHT"]) == ("320", "252"), geom
    for name, top, height in [("plain", 20, 24), ("secure", 72, 24), ("note", 124, 44), ("search", 196, 36)]:
        # Keep the rounded corners out of the content comparison.
        inset = {"note": 8, "search": 14}.get(name, 4)
        inside = np.s_[top + 4:top + height - 4, 20 + inset:300 - inset]
        outside = np.s_[top - 6:top, 52:268]
        custom = wait_for(lambda p: prompt(p[inside]) and blue(p[inside]) >= 13, name + " prompt or caret")
        assert blue(custom[outside]) == 0, name + " unexpected focus ring"
        xdo("key", "F3")
        ring = wait_for(lambda p: blue(p[outside]) > 200, name + " missing focus ring")
        assert np.array_equal(ring[inside], custom[inside]), name + " ring changed content"
        xdo("key", "F1")
        default = wait_for(lambda p: not prompt(p[inside]), name + " prompt did not reset")
        # Reset must paint a neutral prompt, not leave an empty field.
        text = default[top + 4:top + height - 4, 35:104]
        background = default[top + height // 2, 210]
        assert (np.abs(text - background).min(axis=2) > 45).sum() > 20, name + " blank prompt"
        assert np.array_equal(default[outside], ring[outside]), name + " changed ring"
        xdo("key", "a", "b", "ctrl+a")
        # The selection spans both glyphs. A lone blue caret is insufficient.
        selected = wait_for(lambda p: blue(p[inside], 45) > 80, name + " typing and selection")
        xdo("key", "F2", "F4")
        edited = wait_for(lambda p: blue(p[outside]) == 0, name + " ring did not hide")
        assert np.array_equal(selected[inside], edited[inside]), name + " changed selected text"
        xdo("key", "BackSpace")
        wait_for(lambda p: prompt(p[inside]), name + " selection did not survive the update")
        xdo("key", "c")
        wait_for(lambda p: not prompt(p[inside]), name + " placeholder covered the value")
        xdo("key", "F5")
        wait_for(lambda p: np.array_equal(p[inside], custom[inside]), name + " reset lost appearance")
        print(name, "passed")
        if name != "search":
            xdo("key", "Tab")
finally:
    app.terminate()
    app.wait(timeout=10)
