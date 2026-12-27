"""Compare the settled RGB frames of two Orbit launches on one simulator."""
from hashlib import sha256
import json
from pathlib import Path
import sys

from PIL import Image, ImageChops, ImageOps


def compare(folder, finish):
    names = [folder / f"{prefix}{finish}.png" for prefix in ("Orbit", "Panel")]
    first, second = [ImageOps.exif_transpose(Image.open(path)) for path in names]
    assert first.mode == second.mode == "RGB" and first.size == second.size
    assert first.info.get("srgb") == second.info.get("srgb")
    assert first.info.get("icc_profile") == second.info.get("icc_profile")
    assert (first.width > first.height) == (finish == "Clear")
    # The time and date can change between XCTest launches. Retain the
    # difference bounds and check every pixel outside the status text.
    scale = json.loads((folder / "contact.json").read_bytes())["scale"]
    pad = "iPad" in json.loads((folder / "device.json").read_bytes())["type"]
    status = 24 if pad else (47 if finish == "Frosted" else 0)
    bounds = ImageChops.difference(first, second).getbbox()
    if bounds:
        assert bounds[2] <= first.width // 2 and bounds[3] <= status * scale, (finish, bounds)
    return dict(size=first.size, changedBounds=bounds,
                sha256={path.name: sha256(path.read_bytes()).hexdigest() for path in names})


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    print(json.dumps({name: compare(folder, name) for name in ("Frosted", "Clear")}, indent=2))
