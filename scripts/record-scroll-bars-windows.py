"""Play the shared bar and inspector sequence in the Windows example."""
from contextlib import nullcontext
from pathlib import Path
import sys

ports = Path(__file__).resolve().parents[1] / "ports"
sys.path.insert(0, str(ports / "windows"))
from appearance import dark_apps
from desktop import desktop

sequence = "safe_area.steps" if sys.argv[3:] == ["--safe-area"] else "scroll_bars.steps"
keys = {"left": 0x25, "right": 0x27, "escape": 0x1B, "home": 0x24, "end": 0x23}
for theme in ("light", "dark"):
    with dark_apps() if theme == "dark" else nullcontext():
        with desktop(Path(sys.argv[1]), Path(sys.argv[2]) / theme) as controls:
            capture, key, click, pointer, _ = controls
            for line in (ports / sequence).read_text().splitlines():
                name, *args = line.split(":")
                if len(args) == 4:
                    x, y, tx, ty = map(int, args)
                    pointer(hwnd, x, y, 2)
                    pointer(hwnd, tx, ty, 0)
                    pointer(hwnd, tx, ty, 4)
                elif len(args) == 2:
                    click(hwnd, *map(int, args))
                elif args:
                    code = args[0]
                    key(hwnd, ord(code.upper()) if len(code) == 1 else keys[code])
                # A flat interior pixel away from text and either inspector.
                color = {"end": (33, 126, 146), "across": (50, 134, 99),
                         "far": (50, 134, 99)}.get(name, (101, 87, 162))
                witness = 400
                if sequence == "safe_area.steps":
                    phase = name.removeprefix("rtl-")
                    witness = 320 if name.startswith("rtl") else 400
                    if phase in ("middle", "expanded", "center"):
                        witness = 360
                    if phase in ("middle", "expanded", "center", "end", "contract"):
                        color = (50, 134, 99)
                hwnd = capture(name, "Color samples", 1, witness_pixels=[((witness, 141), color)])
