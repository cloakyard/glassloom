"""Send real X11 wheel buttons or Wayland discrete axis events over each material."""
from pathlib import Path
import sys
import time

from pointer_fixture import fixture_pointer, snapshot

backend, scale, geometry, output = sys.argv[1:]
with fixture_pointer(backend, int(scale), geometry) as pointer:
    for axis, y in (("h", 88), ("v", 264)):
        for stage, amount, x in (("start", 0, 100), ("across", 1, 260), ("first", 1, 100), ("far", 5, 260),
                                 ("held", 1, 420), ("back", -1, 420), ("origin", -5, 260)):
            pointer("move", x, y)
            for _ in range(abs(amount)):
                direction = ("v" if axis == "h" else "h") if stage == "across" else axis
                pointer("wheel", direction, 1 if amount > 0 else -1)
            pointer("move", 8, 8)
            time.sleep(.35)
            snapshot(backend, geometry, Path(output) / f"{axis}-{stage}.png")
