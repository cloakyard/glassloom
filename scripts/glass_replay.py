"""Shared inputs for the portable and native GPU replays."""
from pathlib import Path
import struct

import numpy as np
from PIL import Image

ART = Path(__file__).resolve().parents[1] / "reference/groups"


def check_clear_capsule(directory, render):
    """Grade the circular Clear pass against SwiftUI at the recorded 2× scale."""
    from fixture import capsule_masks, center_y, read_rgb, transect_offset

    scores = {}
    for chart, reference in (("backdrop", "swiftui-clear"),
                             ("backdrop-shifted", "swiftui-clear-shifted"),
                             ("steps-backdrop", "steps-swiftui-clear")):
        with Image.open(directory / (chart + ".png")) as image:
            source = image.convert("RGBA")
        swift = read_rgb(directory, reference)
        assert source.width == 1400
        bare = np.asarray(source)
        cy = center_y(bare, swift)
        _, masks = capsule_masks(bare, cy)
        actual = render(source, cy, 0.)
        error = np.abs(actual.astype(float) - swift)
        row = {key: round(float(error[mask].mean()), 3) for key, mask in masks.items()}
        # The flat steps isolate the crest. The shifted chart tests ray
        # placement independently of the chart used to adjust it.
        steps = chart == "steps-backdrop"
        assert row["rim"] < (4 if steps else 8), (chart, row)
        assert row["interior"] < (2 if steps else 4.5), (chart, row)
        if not steps:
            row["median_offset_pt"] = round(transect_offset(actual, swift, cy, 2), 3)
            assert row["median_offset_pt"] < .25, (chart, row)
        scores[chart] = row
    return scores


def lens_parameters(w, cy, strength, *, dark, cx=None,
                    scale=None, inactive=False, brightness=0., group=None, vertical=False, diameters=None,
                    group_refraction_scale=1., group_edge=(0., 0.), group_shadow=0., group_diffusion=0.,
                    switch=False, button=False, button_size=(100, 36), continuous=None,
                    finish=(1., 1., 1., 1.), contrast=False):
    scale = w / 700 if scale is None else scale
    frost = np.interp(strength, [0, 0.5, 1], [18., 12., 32.] if inactive else [0.45, 8.0, 30.0])
    half_width, radius, offset, spacing, members = 124, 38, 0, 0, 1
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
            radius = 22
            offset = (members - 1) * (2*radius + gap) / 2
            half_width = radius + offset
    half_x, half_y = (radius, half_width) if vertical else (half_width, radius)
    if continuous is not None:
        width, height, radius = continuous
        half_x, half_y, spacing = width/2, height/2, -1
    sizes = [d*scale for d in (diameters or (0, 0, 0))]
    if inactive:
        bend = 0. if group or switch or button else min(45 / (1 + strength), 1.25 * min(half_x, half_y))
    else:
        bend = -5.25 if switch else 45 * (group_refraction_scale if members > 1 else 1.)
    # Match the layout bits and the four normalized GlassGroupEdge fields.
    edge = [int(np.float32(v)*np.float32(255.) + np.float32(.5))/255. for v in (*group_edge, group_shadow, group_diffusion)]
    layout = int(vertical) | (int(button) << 1)
    return struct.pack("28f", cx if cx is not None else w/2, cy, half_x*scale, half_y*scale, radius*scale, scale,
                       bend*scale, frost*scale, strength, float(dark), float(inactive), float(contrast),
                       brightness, offset*scale, spacing*scale, members, *sizes, layout, edge[3], *finish, *edge[:3])


def button_scene(name):
    with Image.open(ART / (name + ".png")) as im:
        return im.convert("RGBA").resize((2*im.width, 2*im.height), Image.Resampling.BILINEAR)


def button_tile(render, source, offset, dark, width=92):
    # Preserve all four mip origins by trimming multiples of 16 pixels.
    image = source.crop((384 + 2*offset, 384, 704 + 2*offset, 544))
    settings = {"stripe_mips": True} if width == 96 else {}
    frame = render(image, 80, .5 if dark else .35, cx=156, scale=2, button=True,
                   button_size=(width, 28), **settings)
    return frame[40:120, 44:268].astype(np.uint8)


def toolbar_tiles(render, scene, theme, offsets, **profile):
    name = "coffee" if scene == "photo" else "page-" + theme
    with Image.open(ART / (name + ".png")) as image:
        source = image.convert("RGBA")
    for offset in offsets:
        panel = Image.new("RGBA", (640, 640))
        panel.paste(source, (20, 264 - 2*int(offset)))
        frame = render(panel, 400, .5, scale=2, group=(2, 8, 32), **profile)
        yield frame[336:464, 160:480].astype(np.uint8)
