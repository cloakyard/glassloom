"""Render short moving rows with the production Metal cache and an ordered control."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(ROOT / "scripts"))
replay = runpy.run_path(str(ROOT / "scripts/metal-replay.py"))


def check(metal):
    reports = []
    for w, h in ((1024, 512), (1022, 510)):
        y, x = np.indices((h, w))
        a = (((x + 2 * y) // 13) % 2 * 255).astype(np.uint8)
        rgb = np.stack((a, np.roll(a, 11, 1), 255 - a), -1)
        sources = [Image.fromarray(t).convert("RGBA") for t in (rgb, 255 - rgb)]
        for count in (2, 3, 6, 7):
            digest = sha256()
            passes = []
            # The first two steps repeat geometry against opposite backdrops.
            # At the last step the final, Clear draw overlaps the first.
            for step, dx in enumerate((0, 0, 0.25, 1, 17)):
                for slot in range(2):
                    source = sources[step % 2]
                    lenses = []
                    for i in range(count):
                        overlap = dx == 17 and i == count - 1
                        x_offset = 44 if overlap else 128 * i
                        lenses.append(replay["lens_parameters"](
                            w, 100 + slot * 200, 0 if overlap else 0.5,
                            cx=100 + dx + x_offset + 40 * slot, dark=False,
                            scale=2, capsule_size=(36 + slot * 4,) * 2,
                        ))
                    pixels, _, draws, _ = metal.draw(source, lenses)
                    # Same UV grid, a full, untrimmed snapshot per input in paint order.
                    ordered = metal.draw(source, lenses, "sequential")[0]
                    np.testing.assert_array_equal(pixels, ordered)
                    if np.array_equal(pixels, np.asarray(source)[:, :, :3]):
                        raise ValueError("Empty frame")
                    if dx == 17 and draws < 2:
                        raise ValueError("Merged overlapping draws")
                    passes.append(draws)
                    digest.update(pixels.tobytes())
            reports.append(dict(view=[w, h], count=count, passes=passes, rgb=digest.hexdigest()))
    return dict(device=metal.device, shader_sha256=metal.digest, rows=reports)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bindings", type=Path, help="Directory with scene.h and stitched_shaders.metal")
    args = parser.parse_args()
    if ((ROOT / ".deps/gpui/src/platform/mac/glass_region.rs").read_bytes()
            != (ROOT / "patches/glass_region.rs").read_bytes()):
        parser.error("Run ./scripts/prepare to install the current planner")
    with TemporaryDirectory() as work:
        print(json.dumps(check(replay["Metal"](args.bindings, Path(work))), indent=2))
