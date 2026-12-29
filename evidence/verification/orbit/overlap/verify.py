"""Verify failure signatures and the exact pair comparisons in this recording."""
from pathlib import Path
from PIL import Image, ImageChops

root = Path(__file__).resolve().parent


def difference(folder, name):
    paths = [root / folder / f"{name}-{state}.png" for state in ("shown", "hidden")]
    shown, hidden = [Image.open(path).convert("RGB") for path in paths]
    assert shown.size == hidden.size == ((16, 10) if "rail" in name else (202, 32))
    changed = ImageChops.difference(shown, hidden)
    n = sum(count for count, color in changed.getcolors(shown.width * shown.height) if any(color))
    peak = max(high for _, high in changed.getextrema())
    if n == 0:
        assert paths[0].read_bytes() == paths[1].read_bytes()
    print(folder, name, n, "changed pixels, maximum channel difference", peak)
    return n, peak


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to check the recordings")
    assert difference("hosted", "WebGPU-player") == (66, 1)
    assert difference("before", "WebGPU-player") == (2, 1)
    for backend in ("WebGL2", "WebGPU"):
        for state in ("player-keyboard", "player-touch", "rail-touch"):
            assert difference("after", f"{backend}-{state}") == (0, 0)
        # The keyboard run must exercise a different visible state.
        player = root / "after" / f"{backend}-player"
        ring, plain = [Image.open(f"{player}-{mode}-shown.png") for mode in ("keyboard","touch")]
        assert ImageChops.difference(ring.convert("RGB"), plain.convert("RGB")).getbbox()
