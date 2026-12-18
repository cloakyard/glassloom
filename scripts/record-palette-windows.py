"""Play the shared popover and color picker sequence in the Windows example."""
from contextlib import nullcontext
from pathlib import Path
import sys

ports = Path(__file__).resolve().parents[1] / "ports"
sys.path.insert(0, str(ports / "windows"))
from appearance import dark_apps
from desktop import desktop

keys = {"tab": 0x09, "shift-tab": 0x09, "escape": 0x1B, "home": 0x24, "end": 0x23}
for theme in ("light", "dark"):
    with dark_apps() if theme == "dark" else nullcontext():
        with desktop(Path(sys.argv[1]), Path(sys.argv[2]) / theme) as controls:
            capture, key, click, pointer, _ = controls
            for line in (ports / "palette.steps").read_text().splitlines():
                name, *args = line.split(":")
                if len(args) == 2:
                    click(hwnd, *map(int, args))
                elif args:
                    code = args[0]
                    key(hwnd, ord(code.upper()) if len(code) == 1 else keys[code],
                        shift=code == "shift-tab")
                background = (32, 33, 36) if theme == "dark" else (242, 243, 245)
                hwnd = capture(name, "Tint studio", 1, witness_pixels=[((10, 10), background)])
