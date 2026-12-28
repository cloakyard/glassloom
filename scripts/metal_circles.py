"""Compare the scheduled Metal circles with fresh snapshots in paint order."""
import json
import struct

import numpy as np
from PIL import Image

from glass_replay import lens_parameters


def check_circles(metal, output):
    results = {}
    for width, height, scale, expected in (
        (960, 540, 1, 1), (1440, 810, 1.5, 8), (1920, 1080, 2, 1), (1920, 1088, 2, 1),
        (1918, 1078, 2, 8), (2880, 1620, 3, 1), (3840, 2160, 2, 1), (3838, 2158, 2, 8),
    ):
        y, x = np.ogrid[:height, :width]
        art = Image.fromarray(np.stack([((x + 3*y) // 3) % 2, ((5*x - y) // 17) % 2,
                                        ((x // 8) ^ (y // 23)) % 2], -1).astype(np.uint8) * 255).convert("RGBA")

        poison = Image.new("RGBA", art.size, (255, 0, 255, 255))

        def check(name, lenses):
            key = f"{width}x{height}-{name}"
            original, _, fresh, _ = metal.draw(art, lenses, "sequential")
            assert fresh == len(lenses)
            # A full reference draw just filled the transfer margins with
            # valid data. Overwrite them before testing the smaller copies.
            metal.draw(poison, lenses, "untrimmed")
            actual, pixels, passes, _ = metal.draw(art, lenses, "planned", upload=True)
            assert np.count_nonzero(np.any(actual != np.asarray(art)[:, :, :3], axis=2)) > 5000
            np.testing.assert_array_equal(original, actual, err_msg=key)
            results[key] = dict(lenses=len(lenses), passes=passes, pixels=pixels, max_rgb_error=0)
            if name == "grid":
                # The ordered comparison holds UVs constant. Compare a second
                # time without cropping to catch drift from the new origin.
                full, _, _, _ = metal.draw(art, lenses, "full")
                visible = int(np.any(full != np.asarray(art)[:, :, :3], axis=2).sum())
                assert visible > 5000
                delta = np.abs(actual.astype(np.int16) - full)
                peak, mean = int(delta.max()), float(delta.sum() / (3 * visible))
                assert peak <= 4 and mean < .1, (key, peak, mean)
                results[key].update(full_max_error=peak, full_mean_error=round(mean, 6))
            return passes

        def circle(i, dx=0., dy=0., step=56 * scale, **kwargs):
            return lens_parameters(width, height / 2 + (i // 8 - 1) * 84 * scale + dy, .5,
                                   cx=width / 2 + (i % 8 - 3.5) * step + dx, scale=scale,
                                   capsule_size=(48, 48), dark=bool(i % 2), **kwargs)

        grid = [circle(i) for i in range(24)]
        passes = check("grid", grid)
        assert passes == expected, (width, height, passes)
        assert check("reverse", grid[::-1]) == passes
        continuous = [circle(i, continuous=(48, 48, 24)) for i in range(24)]
        assert check("continuous", continuous) == (12 if scale == 1.5 else 8)
        # Travel a full mip block in device pixels. On the trailing
        # side a later write can share an earlier read. Reversing order
        # turns it into a read of an earlier write, which needs a barrier.
        if (width, height) in ((960, 540), (1440, 810), (1920, 1080), (3840, 2160)):
            for dx in range(1, 8 if scale == 1 else 16):
                shifted = [circle(i, dx) for i in range(24)]
                forward = check(f"move-{dx}", shifted)
                reverse = check(f"return-{dx}", shifted[::-1])
                if width in (960, 1920, 3840) and dx == 4 * scale:
                    assert (forward, reverse) == (1, 1)
                if width in (960, 1920) and dx in (2 * scale, 6 * scale):
                    assert (forward, reverse) == ((1, 8) if dx == 2 * scale else (8, 1))
        if width != 1920 or height != 1080:
            continue
        for dx in (0.25, 1., 1.5, 2., 4., 7.75, 8., 12., 15.75):
            check(f"shift-{dx}", [circle(i, dx, -.25, dispersion=1.25) for i in range(24)])
        for spacing in (95, 96, 97, 100, 104, 108, 111):
            check(f"gap-{spacing}", [circle(i, step=spacing) for i in range(24)])
        for frost in (8.25, 16., 20.):
            custom = []
            for i in range(24):
                values = list(struct.unpack("28f", circle(i, .5, -.25)))
                values[6:8] = [values[4], frost]  # bend exactly one radius
                custom.append(struct.pack("28f", *values))
            check(f"frost-{frost}", custom)
        check("clipped", [circle(i, -540.5) for i in range(8)])
        for index, barrier in enumerate((circle(3, 50, 10, contrast=True), circle(4, -48, 38, inactive=True),
                                         circle(12, 23, 10, button=True), circle(3, 43, 5, sheet_depth=30))):
            pile = [*grid[:8], barrier, *grid[8:]]
            check(f"overlap-{index}", pile)
            check(f"reverse-overlap-{index}", pile[::-1])
    (output / "circles.json").write_text(json.dumps(results, indent=2) + "\n")
