"""Shared inputs for the portable and native GPU replays."""
from functools import partial
from hashlib import sha256
from pathlib import Path
import json
import runpy
import struct

import numpy as np
from PIL import Image

REFERENCE = Path(__file__).resolve().parents[1] / "reference"
ART = REFERENCE / "groups"
FIXTURES = REFERENCE / "fixtures"
WEBGPU = FIXTURES / "web/glass"


def read_web_crop(directory, key):
    from fixture import read_rgb

    # Only the six bundled Clear pairs were byte identical. Fresh captures
    # and profile experiments must always read the requested appearance.
    if directory == WEBGPU and key.startswith("dark-") and key.endswith("-clear"):
        key = "light-" + key.removeprefix("dark-")
    return read_rgb(directory, key)


def check_web_capsules(render=None, *, readback=None, capture=None):
    """Grade the same desktop draw against SwiftUI and the reviewed WebGPU crop."""
    if (render is None) == (readback is None):
        raise ValueError("Supply either a live renderer or a crop reader")
    refs = FIXTURES / "macos"
    native, web = {}, {}
    for contrast in (False, True):
        for style in ("clear", "regular"):
            name = f"contrast-{style}" if contrast else style
            native[name] = {}
            for theme in ("light", "dark"):
                folder = refs / ("dark" if theme == "dark" else "")
                if contrast:
                    folder = refs / "contrast/increased" / theme
                draw = partial(render, dark=theme == "dark") if render is not None else None
                native[name][theme] = check_capsule(folder, draw, style, theme, contrast=contrast,
                                                    web=web, readback=readback, capture=capture)
    assert len(web) == 24
    maxima = {region: max(row.get(region, 0) for row in web.values())
              for region in ("interior", "rim", "shoulders")}
    print("24 desktop frames vs WebGPU · worst mean absolute RGB differences / 255", maxima, flush=True)
    print("Dark Regular with Increase Contrast vs WebGPU", web["dark-increased-steps-backdrop-regular"], flush=True)
    return native, web


def record_capsules(render, directory, host):
    """Retain lossless pixels only after the normal live comparison passes."""
    frames = {}
    check_web_capsules(render, capture=frames)
    assert len(frames) == 24
    strip = np.vstack(list(frames.values()))
    directory.mkdir(parents=True, exist_ok=True)
    Image.fromarray(strip).save(directory / "capsules.png")
    record = dict(host=host, order=list(frames), rgb=sha256(strip.tobytes()).hexdigest())
    (directory / "manifest.json").write_text(json.dumps(record, indent=2)+"\n")


def check_capsule(directory, render, style, theme, *, contrast=False, web=None, readback=None, capture=None):
    """Grade the 2× charts and, for Regular, a shorter capsule at both scales."""
    from fixture import (capsule_masks, center_y, check_contrast_capsule,
                         check_regular_capsule, read_rgb, transect_offset)

    scores = {}
    strength = {"clear": 0., "regular": .5}[style]
    for chart, reference in (("backdrop", f"swiftui-{style}"),
                             ("backdrop-shifted", f"swiftui-{style}-shifted"),
                             ("steps-backdrop", f"steps-swiftui-{style}")):
        with Image.open(directory / (chart + ".png")) as image:
            source = image.convert("RGBA")
        swift = read_rgb(directory, reference)
        assert source.width == 1400
        bare = np.asarray(source)
        cy = center_y(bare, swift)
        # Register the 272 × 96 pt crop to the native chart before reading
        # any renderer output. Windows saves this extent directly from WARP.
        x, y = source.width // 2 - 272, round(cy - 96)
        area = np.s_[y:y+192, x:x+544]
        if readback is None:
            actual = render(source, cy, strength, contrast=contrast)[area]
        else:
            assert (x, y, cy) == (428, 269, 365), (directory, chart, cy)
            actual = readback(theme, contrast, chart, style)
        assert actual.shape == (192, 544, 3), (theme, chart, style, actual.shape)
        _, masks = capsule_masks(bare[area], cy-y, scale=2, shoulders=contrast or style == "regular")
        if web is not None:
            key = f"{theme}-{'increased' if contrast else 'standard'}-{chart}-{style}"
            if capture is not None:
                pixels = actual.astype(np.uint8)
                assert np.array_equal(pixels, actual), (key, "expected 8-bit RGB")
                capture[key] = pixels
            browser = read_web_crop(WEBGPU, key)
            assert browser.shape == (192, 544, 3) and np.array_equal(browser[:2], bare[area][:2, :, :3]), key
            delta = np.abs(actual.astype(float) - browser)
            web[key] = {region: round(float(delta[mask].mean()), 3) for region, mask in masks.items()}
            assert web[key]["interior"] < 4, (key, "WebGPU", web[key])
        error = np.abs(actual.astype(float) - swift[area])
        row = {key: round(float(error[mask].mean()), 3) for key, mask in masks.items()}
        # The flat steps isolate the crest. The shifted chart puts different
        # colors and line crossings under the same shoulder.
        steps = chart == "steps-backdrop"
        if contrast:
            check_contrast_capsule(row, style, steps=steps)
        elif style == "regular":
            check_regular_capsule(row, steps=steps, dark=theme == "dark")
            if chart == "backdrop-shifted" and render is not None:
                scores.update(scaled_regular(render, source, swift, cy, theme))
        else:
            assert row["rim"] < (4 if steps else 8), (chart, row)
            assert row["interior"] < (2 if steps else 4.5), (chart, row)
        if style == "clear" and not steps:
            offset = transect_offset(actual, swift[area], cy-y, 2, increased_contrast=contrast)
            assert offset < (.5 if contrast else .25), (chart, offset)
            row["median_offset_pt"] = round(offset, 3)
        scores[chart] = row
    if style == "regular" and not contrast and render is not None:
        scores.update(short_capsule(render, theme))
    return scores


def scaled_regular(render, source, swift, cy, theme):
    """Check the shifted rim against the resampled 2× crop at desktop scales."""
    from fixture import capsule_masks

    # Match the 272 × 96 pt Web and D3D11 crop. Round the origin once so
    # the backdrop and lens stay registered on odd-sized render targets.
    width, height = 272, 96
    x, y = source.width // 2 - width, round(cy) - height
    native = Image.fromarray(swift[y:y+2*height, x:x+2*width].astype("uint8"))
    scores = {}
    rim_limits = (9.4, 9.2, 9) if theme == "dark" else (12, 11, 10.5)
    for scale, limit in zip((1, 1.25, 1.5), rim_limits, strict=True):
        size = tuple(round(n * scale / 2) for n in source.size)
        backdrop = source.resize(size, Image.Resampling.LANCZOS)
        w, h = round(width * scale), round(height * scale)
        left, top = round(x * scale / 2), round(y * scale / 2)
        actual = render(backdrop, top + h/2, .5, cx=left + w/2, scale=scale)
        expected = np.asarray(native.resize((w, h), Image.Resampling.LANCZOS))
        _, masks = capsule_masks(expected, h/2, scale=scale)
        delta = np.abs(actual[top:top+h, left:left+w].astype(float) - expected)
        row = {key: round(float(delta[mask].mean()), 3) for key, mask in masks.items()}
        assert row["rim"] < limit and row["interior"] < 6.5, (theme, scale, row)
        scores[f"shifted-{scale}x"] = row
    return scores


def short_capsule(render, theme):
    """A short straight run on a flat backdrop exposes excess shoulder inset."""
    shapes = runpy.run_path(str(Path(__file__).with_name("verify-shapes.py")))
    path = FIXTURES / "macos/shapes" / theme / "wide.png"
    ref = shapes["read"](path, 2)
    key = "glass_capsule"
    native = shapes["tiles"](ref, theme, "wide")[key]
    scores = {}
    for scale in (1, 2):
        source = Image.new("RGBA", (152*scale, 96*scale), (31, 92, 117, 255))
        pixels = render(source, 48*scale, .5, scale=scale, capsule_size=(128, 64))
        if scale == 1:
            pixels = pixels.repeat(2, axis=0).repeat(2, axis=1)
        tile = (pixels, shapes["glass_mask"](pixels, 92, theme, "wide", key))
        row = shapes["compare"]({key: native}, {key: tile}, scale, "wide")[key]
        shapes["check_regular_rim"](row, theme, scale)
        scores[f"short-{scale}x"] = row
    return scores


def check_regular_scroll(render, theme):
    """Replay each pair of compact Regular lenses on the recorded scroll offsets."""
    wheel = runpy.run_path(str(Path(__file__).with_name("verify-wheel-diagonals.py")))
    study = wheel["study"]
    folder = FIXTURES / "macos/regular-rim"
    baseline = json.loads((folder / "replay-rim.json").read_text())
    scores = {}
    for page in ("vertical", "horizontal"):
        limits = baseline[page][theme]
        assert set(limits) == set(wheel["STAGES"])
        scores[page] = {}
        for stage in wheel["STAGES"]:
            path = folder / page / theme / (stage + ".png")
            reference = study["SCROLL"]["read_image"](path, 2)
            source = Image.fromarray(study["bare_backdrop"](reference, 2, page)).convert("RGBA")
            pair = []
            for scale in (1, 2):
                image = source.resize((520*scale, 352*scale), Image.Resampling.BOX)
                actual = np.asarray(image.convert("RGB")).copy()
                for x in (100, 330):
                    pixels = render(image, 163*scale, .5, cx=x*scale, scale=scale, capsule_size=(112, 40))
                    span = slice((x-56)*scale, (x+56)*scale)
                    actual[:, span] = pixels[:, span]
                rim = wheel["lens_error"](reference, actual, scale)["rim"]
                # Allow a single sRGB level for backend and mip rounding.
                assert rim < limits[stage][scale-1] + 1, (theme, page, stage, scale, rim)
                pair.append(rim)
            scores[page][stage] = pair
    return scores


def lens_parameters(w, cy, strength, *, dark, cx=None, capsule_size=(248, 76),
                    scale=None, inactive=False, brightness=0., group=None, vertical=False, diameters=None,
                    group_refraction_scale=1., group_edge=(0., 0.), group_shadow=0., group_diffusion=0., group_radius=22,
                    switch=False, button=False, button_size=(100, 36), continuous=None,
                    finish=(1., 1., 1., 1.), contrast=False, dispersion=0., sheet_depth=0.):
    scale = w / 700 if scale is None else scale
    frost = np.interp(strength, [0, 0.5, 1], [18., 12., 32.] if inactive else [0.45, 8.0, 30.0])
    half_width, radius = capsule_size[0]/2, capsule_size[1]/2
    offset, spacing, members = 0, 0, 1
    if button:
        half_width, radius = button_size[0]/2, button_size[1]/2
    if switch:
        half_width, radius = 26, 16
    if group:
        members, gap, spacing = group
        if diameters:
            first, second = gap if isinstance(gap, tuple) else (gap, gap)
            half_width = (sum(diameters) + first + second) / 2
            radius, offset = max(diameters)/2, (first-second)/2
        else:
            radius = group_radius
            offset = (members - 1) * (2*radius + gap) / 2
            half_width = radius + offset
    half_x, half_y = (radius, half_width) if vertical else (half_width, radius)
    if continuous is not None:
        width, height, radius = continuous
        half_x, half_y, spacing = width/2, height/2, -1
    sizes = [d*scale for d in (diameters or (0, 0, 0))]
    if members == 1:
        sizes[0] = dispersion * scale
    if inactive:
        bend = 0. if group or switch or button else min(45 / (1 + strength), 1.25 * min(half_x, half_y))
    else:
        bend = -5.25 if switch else 45 * (group_refraction_scale if members > 1 else 1.)
    if sheet_depth:
        bend, frost, sizes[2] = sheet_depth, 0., -sheet_depth * scale
    # Match the layout bits and the four normalized GlassGroupEdge fields.
    edge = [int(np.float32(v)*np.float32(255.) + np.float32(.5))/255. for v in (*group_edge, group_shadow, group_diffusion)]
    layout = int(vertical) | (int(button) << 1)
    return struct.pack("28f", cx if cx is not None else w/2, cy, half_x*scale, half_y*scale, radius*scale, scale,
                       bend*scale, frost*scale, strength, float(dark), float(inactive), float(contrast),
                       brightness, offset*scale, spacing*scale, members, *sizes, layout, edge[3], *finish, *edge[:3])


def check_pull_sheet(render, scale, ordinary=None):
    # Encode source row in the grey ramp. Sample the same edge at two scales,
    # then reverse the backdrop. Check the fold separately from the short
    # spectral fringe without storing any frames from the phone recordings.
    for sign in (1, -1):
        rows = np.arange(128*scale, dtype=np.uint8) * (2 // scale)
        strip = Image.fromarray(rows if sign == 1 else 255-rows).convert("RGBA")
        chart = strip.resize((400*scale, 128*scale), Image.Resampling.NEAREST)
        opts = dict(scale=scale, continuous=(400, 112, 48), sheet_depth=25)

        def draw(dispersion=20, contrast=False, renderer=render):
            return renderer(chart, 64*scale, 0., dispersion=dispersion, contrast=contrast, **opts)

        rgb = draw().astype(int)
        neutral = draw(0).astype(int)
        mid, bottom = 200*scale, 120*scale
        delta = sign * (np.asarray(chart).astype(int)[:, mid, :3] - rgb[:, mid])
        outside = bottom - (2 if scale == 1 else 3)
        np.testing.assert_allclose(delta[outside], [62, 44, 27] if scale == 1 else [66, 45, 25], atol=2)
        np.testing.assert_allclose(delta[bottom-15*scale], 8, atol=2)
        assert not delta[50*scale:90*scale].any(), "Pull sheet blurred the face"
        np.testing.assert_array_equal(rgb[:, :, 1], neutral[:, :, 1])
        np.testing.assert_array_equal(rgb[bottom-20*scale:bottom-7*scale, mid],
                                      neutral[bottom-20*scale:bottom-7*scale, mid])
        np.testing.assert_array_equal(draw(20, True), draw(0, True))
        if ordinary:
            np.testing.assert_allclose(draw(renderer=ordinary), rgb, atol=1)


def check_dispersion(render, scale, variants=()):
    # A straight rail through a lifted lens isolates all four shoulders.
    # Reverse the signal, independently of the system appearance.
    for sign in (1, -1):
        rail = Image.new("RGBA", (96*scale, 64*scale), (128-80*sign,)*3 + (255,))
        rail.paste((128+80*sign,)*3 + (255,), (0, 18*scale, 96*scale, 46*scale))

        def prism(split, contrast=False, draw=render):
            return draw(rail, 32*scale, 0., scale=scale, switch=True, contrast=contrast,
                        dispersion=split)

        baseline = prism(0.)
        actual = prism(.2)
        diff = actual.astype(int) - baseline.astype(int)
        assert not diff[:, 38*scale:58*scale].any(), "Dispersion reached the straight section"
        assert not diff[:, :, 1].any(), "Dispersion changed green"
        y, x = np.indices(diff.shape[:2])
        for top in (True, False):
            for left in (True, False):
                corner = (y < 32*scale) == top
                corner &= (x < 48*scale) == left
                delta = (diff[:, :, 0]-diff[:, :, 2])[corner] * sign * (1 if left == top else -1)
                assert delta.max() >= 3 and delta.min() >= -2, (scale, sign, top, left, delta.min(), delta.max())
        np.testing.assert_array_equal(prism(0., True), prism(.2, True))
        for fast in variants:
            np.testing.assert_allclose(prism(.2, draw=fast), actual, atol=1)


def button_scene(name):
    with Image.open(ART / (name + ".png")) as im:
        return im.convert("RGBA").resize((2*im.width, 2*im.height), Image.Resampling.BILINEAR)


def button_fixture(source, offset, dark, width=92):
    # Preserve all four mip origins by trimming multiples of 16 pixels.
    image = source.crop((384 + 2*offset, 384, 704 + 2*offset, 544))
    lens = dict(cy=80, strength=.5 if dark else .35, cx=156, scale=2, button=True,
                button_size=(width, 28))
    return image, lens, (44, 40, 224, 80)


def button_tile(render, source, offset, dark, width=92):
    image, lens, (x, y, w, h) = button_fixture(source, offset, dark, width)
    if width == 96:
        lens["stripe_mips"] = True
    frame = render(image, **lens)
    return frame[y:y+h, x:x+w].astype(np.uint8)


def toolbar_tiles(render, scene, theme, offsets, **profile):
    name = "coffee" if scene == "photo" else "page-" + theme
    with Image.open(ART / (name + ".png")) as image:
        source = image.convert("RGBA")
    for offset in offsets:
        panel = Image.new("RGBA", (640, 640))
        panel.paste(source, (20, 264 - 2*int(offset)))
        frame = render(panel, 400, .5, scale=2, group=(2, 8, 32), **profile)
        yield frame[336:464, 160:480].astype(np.uint8)
