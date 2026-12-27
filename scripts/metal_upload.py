"""Prove masked instance-buffer writes match inline Metal draws."""
import json

import numpy as np
from PIL import Image

from glass_replay import lens_parameters


def check_uploads(metal, output):
    w, h = 1918, 1078
    y, x = np.ogrid[:h, :w]
    pixels = np.stack([(x + 3*y) % 256, (x ^ y) % 256, (x - y) % 256], -1)
    source = Image.fromarray(pixels.astype(np.uint8)).convert("RGBA")
    report = {}

    def check(name, lenses, *, labels=False):
        schedule = list(metal.schedule(w, h, lenses, "planned", labels))
        masks = []
        staged = 0
        while schedule:
            n = schedule[0][1]
            assert 0 < n <= len(schedule)
            masks.append(sum(1 << (row[0] % 32) for row in schedule[:n]))
            if n > 1:
                staged += n
            schedule = schedule[n:]
        expected, original, passes, _ = metal.draw(source, lenses, labels=labels)
        actual, copied, count, _ = metal.draw(source, lenses, labels=labels, upload=True)
        assert count == passes == len(masks) and copied == original
        assert np.any(expected != np.asarray(source)[:, :, :3])
        np.testing.assert_array_equal(actual, expected, err_msg=name)
        report[name] = dict(lenses=len(lenses), masks=[f"{m:08x}" for m in masks],
                            previous_staging_bytes=staged * 224, staging_bytes=0,
                            instance_bytes=len(lenses) * 224, max_rgb_difference=0)
        print(name, len(lenses), "lenses,", count, "passes matched", flush=True)
        return masks

    def lens(x, y, dark=False):
        return lens_parameters(w, y, .5, cx=x, scale=2, continuous=(48, 48, 24), dark=dark)

    grid = [lens(119 + (i % 8)*240, 105 + (i // 8)*216, i % 2 == 0) for i in range(40)]
    for n in (1, 17, 32, 40):
        masks = check(f"grid-{n}", grid[:n])
        assert masks == [(1 << min(n-i, 32)) - 1 for i in range(0, n, 32)], masks
    sparse = [lens(w/2 + (i%8-3.5)*112, h/2 + (i//8-1)*168) for i in range(24)]
    assert check("sparse", sparse) == [0x010101 << i for i in range(8)]
    check("interleaved", sparse, labels=True)
    check("clipped", [lens(1.5, 24), lens(w - 5, h - 3), lens(48, 30, True), *grid[:3]])
    (output / "uploads.json").write_text(json.dumps(report, indent=2) + "\n")
