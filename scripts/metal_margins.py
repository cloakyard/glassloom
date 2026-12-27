"""Check partial Metal blits against fresh copies on the identical mip grid."""
import json

import numpy as np
from PIL import Image

from glass_replay import lens_parameters


def check_blit_margins(metal, output):
    # Fine edges, flat patches and broad color changes survive different LODs.
    y, x = np.ogrid[:640, :832]
    chart = Image.fromarray(np.stack([((x + 3*y) // 7) % 2, ((3*x - y) // 41) % 2,
                                      ((x // 83) ^ (y // 29)) % 2], -1).astype(np.uint8) * 255).convert("RGBA")
    report = {}

    def check(name, lenses, *, size=(831, 639), passes=1, trim=True):
        source = chart.crop((0, 0, *size))
        expected, original, count, _ = metal.draw(source, lenses, "untrimmed")
        assert count == passes, name
        visible = int(np.any(expected != np.asarray(source)[:, :, :3], axis=-1).sum())
        assert visible > 500, (name, visible)
        # With one pass, the same dimensions and depth guarantee that the
        # cached snapshot holds this saturated color just before the blit.
        # Overlapping layers also exercise stale margins from earlier draws.
        poison = Image.new("RGBA", size, (255, 0, 255, 255))
        metal.draw(poison, lenses, "untrimmed")
        actual, copied, count, _ = metal.draw(source, lenses, "planned")
        assert count == passes and 0 < copied <= original, name
        assert (copied < original) == trim, (name, copied, original)
        error = int(np.abs(actual.astype(np.int16) - expected).max())
        assert error == 0, (name, error)
        report[name] = dict(size=size, lenses=len(lenses), passes=count, visible_pixels=visible,
                            untrimmed_pixels=original, copied_pixels=copied, max_error=error)

    def lens(x, y, scale, strength=.5, *, dark=False, **settings):
        return lens_parameters(831, y, strength, cx=x, scale=scale, dark=dark, **settings)

    capsule = dict(continuous=(80, 40, 20))
    for scale in (1, 1.5, 2, 3):
        dark = scale in (1.5, 3)
        check(f"capsule-{scale}x", [lens(415.25, 319.75, scale, dark=dark, **capsule)])
        check(f"reflection-{scale}x", [lens(415.5, 319.25, scale, .35, dark=dark, button=True)])
        check(f"shadow-{scale}x", [lens(415.75, 319.5, scale, dark=dark, group=(2, 8, 32),
                                        group_shadow=1., group_diffusion=1., vertical=dark)])
        # Independent lenses must share a single copy covering both footprints.
        check(f"shared-{scale}x", [lens(cx, 319.25, scale, dark=dark, **capsule)
                                   for cx in (245.5, 585.25)])

    # The 1x lens can crop both axes at LOD 3. The 2x lens forces
    # a full-size texture at LOD 4. Either may start the shared pass.
    mixed = [lens(245.5, 319.25, 1, **capsule), lens(585.25, 319.25, 2, **capsule)]
    check("mixed-shallow-first", mixed, size=(824, 632))
    check("mixed-deep-first", mixed[::-1], size=(824, 632))

    # One odd axis at a time. The other uses a nonzero snapshot origin.
    for size in [(831, 640), (832, 639), (832, 640)]:
        check(f"phase-{size[0]}x{size[1]}", [lens(415.5, 319.25, 2, **capsule)],
              size=size)
    # Either side of the 16-texel minimum at LOD 4, with nonintegral pitch.
    for h in (255, 271):
        check(f"pitch-{h}", [lens(415.5, 12.25, 2, **capsule)], size=(832, h))
    check("top-left", [lens(8.25, 10.5, 2, **capsule)])
    check("bottom-right", [lens(817.75, 628.5, 3, button=True, dark=True)])
    check("shallow", [lens(383.5, 305.25, 2, .06, switch=True, dispersion=.2)])
    check("clear-fractional", [lens(404.75, 315.5, 3, 0., **capsule)])
    check("contrast", [lens(405.5, 311.75, 1.5, contrast=True, button=True)])
    check("layers", [lens(340.25, 315.5, 3, 0., **capsule),
                     lens(416.75, 319.25, 3, **capsule),
                     lens(466.5, 338.75, 3, button=True, contrast=True)], passes=3)
    # Exercise every aligned mip grid, including fractional movement
    # past a block boundary. Keep transposed probes as a full-copy control.
    check("clear-base", [lens(415.5, 319.25, 2, 0., **capsule)])
    for power, strength in enumerate((0., .03125, .0625, .125, .5)):
        for side in (-1, 1):
            lenses = [lens(415.5 + side * .25, 319.75, 2, strength, **capsule)]
            schedule, = metal.schedule(832, 640, lenses, "planned", False)
            assert schedule[-1] == power + 1
            check(f"aligned-{power}-{side}", lenses, size=(832, 640))
    check("transposed", [lens(415.5, 319.25, 2, button=True, vertical=True)], trim=False)
    (output / "margins.json").write_text(json.dumps(report, indent=2) + "\n")


def measure_transfers(metal, output):
    """Time both copies in the same pipeline with the same texture and draw order."""
    from pathlib import Path

    rows = []
    with Image.open(Path(__file__).resolve().parents[1] / "reference/groups/coffee.png") as photo:
        art = photo.convert("RGBA")
    for width in (1920, 1918, 3840, 3838):
        height = width * 9 // 16
        scene = np.asarray(art.resize((width, height), Image.Resampling.BILINEAR))
        for layout in ("independent", "shared"):
            if layout == "independent":
                lenses = [lens_parameters(width, height/2 + row*168, .5, cx=width/2 + (col-3.5)*112,
                                          dark=False, scale=2, continuous=(48, 48, 24))
                          for row in (-1, 0, 1) for col in range(8)]
            else:
                lenses = [lens_parameters(width, height/2 + row*168, .5, dark=False, scale=2,
                                          group=(8, 8, 32), group_radius=24) for row in (-1, 0, 1)]
            # Warm both paths before timing. Explicitly compare both orders
            # for the same offset and keep all measured command buffer times.
            metal.api.reset_snapshot()
            timings = []
            counts = {}
            for step in range(-1, 12):
                source = Image.fromarray(np.roll(scene, step*2, axis=1))
                for first in ("untrimmed", "planned"):
                    second = "planned" if first == "untrimmed" else "untrimmed"
                    pair = dict(first=first, offset_px=step*2)
                    for mode in (first, second):
                        pixels, copied, passes, elapsed = metal.draw(source, lenses, mode)
                        assert counts.setdefault(mode, copied) == copied
                        assert passes == (8 if layout == "independent" else 3) and elapsed > 0
                        pair[mode] = round(elapsed, 6)
                        if mode == first:
                            reference = pixels
                        else:
                            np.testing.assert_array_equal(pixels, reference)
                    if step >= 0:
                        timings.append(pair)
            assert counts["planned"] < counts["untrimmed"]
            rows.append(dict(width=width, height=height, layout=layout, passes=passes,
                             copied_pixels=counts, max_rgb_error=0, gpu_ms=timings))
            print(width, layout, counts, "matched", len(timings), "pairs", flush=True)
    (output / "transfers.json").write_text(json.dumps(rows, indent=2) + "\n")
