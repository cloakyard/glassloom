"""Play the shared notebook command sequence in the Windows example."""
from contextlib import nullcontext
from pathlib import Path
import sys

ports = Path(__file__).resolve().parents[1] / "ports"
sys.path.insert(0, str(ports / "windows"))
from appearance import dark_apps
from desktop import desktop

keys = {"tab": 0x09, "enter": 0x0D, "down": 0x28, "escape": 0x1B, "home": 0x24, "end": 0x23}
for theme in ("light", "dark"):
    with dark_apps() if theme == "dark" else nullcontext():
        with desktop(Path(sys.argv[1]), Path(sys.argv[2]) / theme) as controls:
            capture, key, click, pointer, _ = controls
            for line in (ports / "notebook.steps").read_text().splitlines():
                name, *args = line.split(":")
                if len(args) == 2:
                    click(hwnd, *map(int, args))
                elif args:
                    *mods, code = args[0].split("-")
                    key(hwnd, ord(code.upper()) if len(code) == 1 else keys[code],
                        shift="shift" in mods, ctrl="ctrl" in mods)
                background = (32, 35, 38) if theme == "dark" else (245, 246, 248)
                hwnd = capture(name, "Field Notes", 1, witness_pixels=[((10, 10), background)])
