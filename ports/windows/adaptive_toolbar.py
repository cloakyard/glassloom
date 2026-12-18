"""Run the public toolbar example with real mouse and keyboard input."""
from contextlib import nullcontext
from pathlib import Path
import sys

from appearance import dark_apps
from desktop import desktop

steps = Path(__file__).parents[1] / "adaptive_toolbar.steps"
for theme in ("light", "dark"):
    background = (36, 36, 38) if theme == "dark" else (255, 255, 255)
    with dark_apps() if theme == "dark" else nullcontext():
        with desktop(Path(sys.argv[1]), Path(sys.argv[2]) / theme, arguments=["--study"]) as controls:
            capture, key, click, _, _ = controls
            for line in steps.read_text().splitlines():
                name, *args = line.split(":")
                if len(args) == 2:
                    click(hwnd, *map(int, args))
                elif args:
                    key(hwnd, {"right": 0x27, "down": 0x28, "enter": 0x0D, "escape": 0x1B}[args[0]])
                hwnd = capture(name, "Adaptive toolbar", 1, witness_pixels=[((8, 150), background)])
