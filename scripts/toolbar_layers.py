"""Replay both toolbar paint orders over the photographs in the 2× Mac field study."""
import numpy as np
from PIL import Image, ImageDraw

from layer_metrics import (ART, MARK, VIEWS, backdrop, check_position, check_shadow,
                           field_frames, scores, shadow_error)

OFFSETS = (0, 32, 64)


def pair(side, gap, shadow):
    return dict(cx=320+72*side, cy=400+16*side, strength=.5, scale=2,
                group=(2, gap, 32), group_shadow=shadow)


def paint_pair(render, panel, side, shadow=0., gap=8):
    lens = pair(side, gap, shadow)
    pixels = render(panel, **lens)
    cx, cy = lens["cx"], lens["cy"]
    result = Image.fromarray(pixels.astype(np.uint8)).convert("RGBA")
    # The next pass must sample the first group's labels as well as its material.
    pen = ImageDraw.Draw(result)
    for sign in (-1, 1):
        x = cx+(44+gap)*sign
        pen.rectangle((x-8, cy-4, x+7, cy+3), fill="white")
        if sign == 1:
            pen.rectangle((x-4, cy-8, x+3, cy+7), fill="white")
    return result


def panel_at(source, offset):
    panel = Image.new("RGBA", (640, 640))
    panel.paste(source, (2*int(160-source.width/4), 2*int(232-source.height/4)-2*offset))
    return panel


def capture(render, source, offset, shadow, gap=8):
    panel = panel_at(source, offset)
    left, right = [paint_pair(render, panel, side, shadow, gap) for side in (-1, 1)]
    frames = (left, right, paint_pair(render, left, 1, shadow, gap), paint_pair(render, right, -1, shadow, gap))
    tiles = np.stack([np.asarray(f)[316:484, 120:520, :3] for f in frames])
    # Match the opaque host overlay. It is excluded from the overlap score.
    tiles[:, 80:88, 196:204] = MARK
    return tiles


def archive(path, paper, outputs):
    # XOR against the input for the ordinary renders, and against the
    # ordinary renders for shadows. Retain every pixel at both crossings.
    if outputs is not None:
        base, shaded = outputs
        data = np.stack([base ^ paper[:, None], shaded ^ base])
        rows = data.transpose(0, 1, 3, 2, 4, 5).reshape(-1, 1600, 3)
        Image.fromarray(rows).save(path, lossless=True)
    with Image.open(path) as strip:
        assert strip.size == (1600, 2*len(OFFSETS)*168) and strip.mode == "RGB"
        stored = np.asarray(strip).reshape(2, -1, 168, 4, 400, 3).transpose(0, 1, 3, 2, 4, 5)
    base = stored[0] ^ paper[:, None]
    restored = np.stack([base, stored[1] ^ base])
    if outputs is not None:
        np.testing.assert_array_equal(restored, outputs)
    return restored


def check_reflection(render):
    # Separate a stripe *outside* the last member from the refracted face.
    # Move the stripe between renders. Compare only the lens, never the stripe.
    for scale in (1., 1.5, 2.):
        n = int(192*scale)
        base = Image.new("RGBA", (n, n), (104, 114, 124, 255))
        accent = base.copy()
        accent.paste((244, 114, 42, 255), (int(148*scale), 0, n, n))
        for vertical in (False, True):
            def response(gain=1., bend=1.):
                def draw(image):
                    if vertical:
                        image = image.transpose(Image.Transpose.TRANSPOSE)
                    pixels = render(image, n/2, .5, scale=scale, group=(2, 8, 32), vertical=vertical,
                                    finish=(1., gain, 1., 1.), group_refraction_scale=bend)
                    return pixels.swapaxes(0, 1) if vertical else pixels
                return draw(accent).astype(np.int16) - draw(base)
            i, j = n//2, int(144*scale)
            band = np.s_[i-2:i+2, j-1]
            reflected = response()
            muted = response(0.)
            half = response(.5)
            # The inward blur alone barely reaches the stripe. The new
            # reflection should carry its hue only along the nearby rim.
            assert np.abs(muted[band]).max() <= 3, (scale, vertical)
            assert reflected[band][:, 0].min() > 12 and reflected[band][:, 2].max() < -8
            assert np.all((muted[band][:, 0] < half[band][:, 0]) & (half[band][:, 0] < reflected[band][:, 0]))
            assert not reflected[:, :i].any()
            np.testing.assert_allclose(response(bend=1e-6)[band], response(bend=0.)[band], atol=1)


def replay_layers(theme, render=None, folder=None):
    if render:
        check_reflection(render)
    reference = field_frames(theme, "swiftui")
    report = {}
    for scene in ("coffee", "chelsea", "rocket"):
        with Image.open(ART/(scene+".png")) as image:
            source = image.convert("RGBA")
        pixels = np.asarray(source)[:, :, :3]
        paper = np.stack([backdrop(pixels, offset) for offset in OFFSETS])
        outputs = None
        if render:
            outputs = np.array([[capture(render, source, offset, shadow) for offset in OFFSETS]
                                for shadow in (0., 1.)])
        if folder:
            outputs = archive(folder/(scene+"-layers.webp"), paper, outputs)
        rows = {}
        for i, offset in enumerate(OFFSETS):
            key = f"{scene}-{offset:02}-"
            native = np.stack([reference[key+name] for name in ("bare", *VIEWS)])
            check_position(native[1:], pixels, offset, 8, bare=native[0])
            check_shadow(outputs[1, i], outputs[0, i], 8)
            row = {}
            for j, profile in enumerate(("default", "shadow")):
                views = outputs[j, i]
                check_position(views, pixels, offset, 8, shadow=bool(j))
                tiles = np.stack([paper[i], *views])
                row[profile] = dict(outer_shadow=shadow_error(tiles, native, 8), **scores(views, native[1:]))
            assert row["shadow"]["outer_shadow"] < row["default"]["outer_shadow"], (key, row)
            rows[str(offset)] = row
        report[scene] = rows
        for profile in ("default", "shadow"):
            overlap = np.mean([row[profile]["overlap"] for row in rows.values()])
            correlation = min(row[profile]["order_correlation"] for row in rows.values())
            print(f"{theme} {scene} {profile}: overlap {overlap:.3f}, min order correlation {correlation:.3f}")
            assert overlap < 17 and correlation > .5, (scene, rows)
    return report
