"""Compare Clear and Regular group transfers with the conservative Metal planner."""
import json
from pathlib import Path

import numpy as np
from PIL import Image

from glass_replay import lens_parameters


def verify_clear_groups(metal, output, *, timing=False):
    results = {}
    image = Path(__file__).resolve().parents[1] / "reference/groups/rocket.png"

    def check(name, art, lenses, *, timed=False, same=False):
        assert name not in results
        old, before, separate, _ = metal.draw(art, lenses, "conservative")
        expected, _, ordered, _ = metal.draw(art, lenses, "sequential")
        assert ordered == len(lenses)
        # Full snapshots can hide an omitted read by leaving old pixels
        # behind. Replace all of them before exercising partial blits.
        poison = Image.new("RGBA", art.size, (255, 0, 255, 255))
        metal.draw(poison, lenses, "untrimmed")
        new, after, passes, _ = metal.draw(art, lenses, "planned", upload=True)
        np.testing.assert_array_equal(new, expected, err_msg=name)
        visible = np.any(new != np.asarray(art)[:, :, :3], axis=2)
        assert visible.sum() > 100, name
        delta = abs(old.astype(np.int16) - new)
        peak = int(delta.max())
        mean = float(delta.sum()) / (3 * int(visible.sum()))
        # Merging several crops changes normalized texture coordinates.
        # The independent ordered replay above uses the identical grid.
        assert peak <= 4 and mean < .1, (name, peak, mean)
        if same:
            assert (before, separate, peak) == (after, passes, 0), name
        row = dict(lenses=len(lenses), viewport=art.size,
                   before_pixels=before, pixels=after, before_passes=separate, passes=passes,
                   sequential_max=0, conservative_max=peak, conservative_mean=round(mean, 6))
        results[name] = row
        if timed and timing:
            times = {"conservative": [], "planned": []}
            for i in range(44):
                for mode in (times if i % 2 else reversed(times)):
                    _, _, _, ms = metal.draw(art, lenses, mode, upload=True)
                    if i >= 4:
                        times[mode].append(round(ms, 6))
            row["gpu_ms"] = times

    with Image.open(image) as photo:
        art = photo.convert("RGBA").resize((1920, 1080))
        rows = [lens_parameters(1920, 540 + i*168, .5, dark=False, scale=2,
                                group=(8, 8, 32), group_radius=24) for i in (-1, 0, 1)]
        check("regular-1080p", art, rows, timed=True)
        row = results["regular-1080p"]
        assert row["conservative_max"] == 0 and row["pixels"] < row["before_pixels"]
        assert row["before_passes"] == row["passes"] == 3

        for x, y in [(127, 64), (128, 64), (128, 76), (136, 80), (144, 88), (180, 108)]:
            width, height = 16*x, 12*y
            art = photo.convert("RGBA").resize((width, height))
            lenses = [lens_parameters(width, (i+.5)*y*2, 0., cx=(j+.5)*x*2, dark=True,
                                      scale=2, group=(2, 8, 32)) for i in range(6) for j in range(8)]
            key = f"grid-{x}-{y}"
            check(key, art, lenses, timed=True)
            row = results[key]
            assert row["pixels"] < row["before_pixels"]
            if (x, y) == (128, 64):
                assert row["passes"] == 6
            elif x == 136:
                assert row["before_passes"] == 48 and row["passes"] == 2

    y, x = np.ogrid[:721, :1023]
    grid = np.stack([((x + 3*y) // 3) % 2, ((3*x - y) // 7) % 2,
                     ((x // 19) ^ (y // 13)) % 2], -1)
    art = Image.fromarray(grid.astype(np.uint8) * 255).convert("RGBA")
    # Sweep two rows across a device pixel at the tightest sharing
    # boundary, including the return path through cached plans. A one
    # point decrease in pitch must restore the dependency in each row.
    for vertical in (False, True):
        for pitch in (254, 256):
            for phase, shift in enumerate((0., .25, .5, .75, 1., .75, .5, .25, 0.)):
                layers = []
                for i in range(2):
                    for j in range(2):
                        cx, cy = 208 + pitch*j + shift, 115 + 128*i + shift
                        if vertical:
                            cx, cy = cy, cx
                        layers.append(lens_parameters(art.width, cy, 0., cx=cx, dark=vertical,
                                                      scale=2, vertical=vertical, group=(2, 8, 32)))
                key = f"slide-{int(vertical)}-{pitch}-{phase}"
                check(key, art, layers)
                assert results[key]["passes"] == (4 if pitch == 254 else 2), key

    for scale in (1, 1.5, 2, 3):
        for vertical in (True, False):
            def lens(cx, cy, strength=0., **options):
                return lens_parameters(1023, cy, strength, cx=cx, dark=vertical,
                                       scale=scale, vertical=vertical, **options)

            for count, gap, radius in [(2, -8, 15), (2, 8, 22), (3, 16, 28), (5, 44, 36)]:
                for gain in (0., .5, 1., 2.):
                    positions = [(3.25, 3.75), (285, 220), (420.5, 244.25), (980.75, 715.5)]
                    layers = [lens(cx, cy, group=(count, gap, 32), group_radius=radius,
                                   group_refraction_scale=gain) for cx, cy in positions]
                    key = f"{scale}-{int(vertical)}-{count}-{gap}-{gain}"
                    check(key, art, layers)
                    check(key + "-reverse", art, layers[::-1])
            # Regular narrows the transfer only. Diffusion and edge filtering
            # exercise the reflected ray and the displaced detail taps.
            key = f"regular-{scale}-{int(vertical)}"
            check(key, art, [lens(420.5, 244.25, .5, group=(3, 8, 32), group_edge=(1., 1.),
                                  group_diffusion=1., group_refraction_scale=2.)])
            row = results[key]
            assert row["conservative_max"] == 0 and row["pixels"] < row["before_pixels"]
            # Preserve existing reads for mixed sizes, intermediate strengths,
            # shadows and inactive or contrast profiles.
            others = [lens(422+i*14, 304, group=(2, 8, 32), **kwargs)
                      for i, kwargs in enumerate((dict(strength=.01), dict(strength=.51), dict(strength=1.),
                                                  dict(contrast=True), dict(inactive=True), dict(group_shadow=1.)))]
            others.append(lens(455, 308, group=(3, (10, 6), 32), diameters=(36, 60, 44)))
            check(f"protected-{scale}-{int(vertical)}", art, others, same=True)
            check(f"mixed-{scale}-{int(vertical)}", art,
                  [lens(255, 339, group=(2, 8, 32)), *others, lens(547, 272, group=(2, 8, 32))])
    (output / "clear-groups.json").write_text(json.dumps(results, indent=2) + "\n")
    print("Clear and Regular groups:", len(results), "ordered Metal comparisons passed", flush=True)
