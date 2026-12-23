"""Wait for the numeric edge in settled comparisons only."""
import time

from PIL import Image
from pointer_fixture import snapshot


def settled_bar(backend, geometry, path, percent):
    # Screen readers can already see the destination while the 500 ms
    # transition is in flight. A busy software compositor may present late.
    deadline = time.monotonic() + 2
    target = max(4, 2.4 * percent - 1)
    while True:
        snapshot(backend, geometry, path)
        with Image.open(path) as frame:
            scale = frame.width // 360
            line = frame.crop((60*scale, 70*scale, 300*scale, 70*scale + 1)).convert("RGB")
            # Both the amber and rose fills have more red than the teal track.
            width = sum(line.getchannel("R").histogram()[181:]) / scale
        if abs(width - target) <= 1:
            return
        if time.monotonic() >= deadline:
            raise AssertionError(f"{path}: fill stopped at {width} pt, expected {target} pt")
        time.sleep(.05)
