"""Replay live system appearance changes against explicit material overrides.

Run on an unlocked Windows 11 test desktop at 96 DPI. Each run restores the
previous per-user app appearance, including an absent registry value.
"""
import hashlib
import json
from pathlib import Path
import platform
import sys

from appearance import app_appearance
from desktop import desktop


def replay(binary, output):
    names = {}
    witness = [(8, 8), (634, 470)]
    with app_appearance(dark=False), desktop(binary, output) as (capture, key, _, _, _):
        hwnd = None

        def snap(name, shifted):
            nonlocal hwnd
            colors = [(243, 235, 224), (16, 16, 16)] if shifted else [(24, 54, 80), (255, 255, 255)]
            active = capture(name, "Materials", 1, witness_pixels=list(zip(witness, colors)))
            if hwnd is not None and active != hwnd:
                raise RuntimeError("The material window was replaced during a transition")
            hwnd = active
            names[name] = hashlib.sha256((output / (name + ".png")).read_bytes()).hexdigest()

        def press(letter):
            key(hwnd, ord(letter))

        snap("startup", False)
        shifted = False
        for mode, settings in [("regular", ""), ("protected", "SG"), ("contrast", "H"),
                               ("solid", "SHO"), ("solid-contrast", "H")]:
            for letter in settings:
                press(letter)
                if letter == "S":
                    shifted = not shifted
            snap(mode + "-light", shifted)
            press("D")
            snap(mode + "-dark", shifted)
            # Pinned dark must survive both notifications while the window is live.
            with app_appearance(dark=True):
                snap(mode + "-pinned-dark", shifted)
            snap(mode + "-pinned-return", shifted)
            press("A")
            snap(mode + "-automatic", shifted)
            with app_appearance(dark=True):
                snap(mode + "-system-dark", shifted)
            snap(mode + "-system-return", shifted)
            press("A")
            snap(mode + "-repinned", shifted)
            print(mode, len(names), flush=True)

    info = dict(binary=hashlib.sha256(binary.read_bytes()).hexdigest(),
                windows=platform.version(), arch=platform.machine(), png=names)
    (output / "session.json").write_text(json.dumps(info, indent=2) + "\n")


if __name__ == "__main__":
    replay(*map(Path, sys.argv[1:]))
