"""Compare offscreen WGSL or HLSL against captured GPUI Metal and native SwiftUI surfaces."""
from functools import partial
from pathlib import Path
import argparse
import csv
from io import BytesIO
import json
import subprocess
import tempfile

import numpy as np
from PIL import Image, ImageCms, ImageDraw
import wgpu
from glass_replay import (FIXTURES, button_scene, button_tile, check_capsule, check_dispersion, check_pull_sheet, check_regular_scroll,
                          check_web_capsules, lens_parameters, toolbar_tiles)
from ordered_scene import check_ordered_scene
import toolbar_motion
import layer_travel
from stripe_metrics import check_displacement, compare_scale
from toolbar_layers import capture as capture_layers, paint_pair, replay_layers
from toolbar_metrics import recorded_frames, LAYOUTS, face_mask, lane, layer_masks, line_mask, rim_samples, specimen
from fixture import STRENGTHS, capsule_masks, center_y, strength_crop, tile_position, transect_offset

root = Path(__file__).resolve().parent.parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("directory", nargs="?", type=Path,
                    help="use a restored or fresh capture directory for the extended replay (default: bundled capsules)")
parser.add_argument("--inactive", type=Path, help="matching raw focus capture for this appearance")
parser.add_argument("--hlsl", action="store_true",
                    help="compile Windows HLSL through glslang and run it on the host WebGPU adapter")
capsules = parser.add_mutually_exclusive_group()
capsules.add_argument("--web-capsules", action="store_true",
                      help="compare all 24 standard and increased contrast charts with SwiftUI and WebGPU")
for style in ("clear", "regular"):
    capsules.add_argument(f"--{style}-capsules", action="store_const", const=style, dest="capsule",
                          help=f"grade {style.title()} against SwiftUI at the recorded contrast")
parser.add_argument("--save-capsules", type=Path, help="retain both WGSL draws from --web-capsules")
parser.add_argument("--export-steps", type=Path, help="save three tonal-step crops and their SwiftUI references")
parser.add_argument("--group-diffusion", type=Path, metavar="REPORT",
                    help="compare diffuse and default group edges on moving content and write JSON")
parser.add_argument("--group-refraction-scale", type=float,
                    help="only compare a group scale with 1 on the recorded SwiftUI texture studies")
parser.add_argument("--group-edge", nargs=2, type=float, metavar=("FALLOFF", "FILTER"),
                    help="compare two 0–1 group edge blends with the original SwiftUI texture study")
parser.add_argument("--moving-toolbar", type=Path, help="replay all materials in a packed SwiftUI toolbar study")
args = parser.parse_args()
if args.save_capsules and (not args.web_capsules or args.hlsl):
    parser.error("--save-capsules requires WGSL and --web-capsules")
if args.web_capsules and args.directory is not None:
    parser.error("--web-capsules selects the four recorded appearances automatically")
if args.group_edge is not None:
    if not all(0 <= v <= 1 for v in args.group_edge):
        parser.error("Group edge values must be in the range 0 to 1")
    if args.group_refraction_scale is None:
        args.group_refraction_scale = 1.
if args.group_refraction_scale is not None:
    if not 0 <= args.group_refraction_scale <= 2 or args.inactive or args.export_steps:
        parser.error("Use a group scale from 0 to 2 on its own with an active reference")
language = "HLSL" if args.hlsl else "WGSL"
if args.directory is None and not (args.inactive or args.export_steps or args.capsule or args.moving_toolbar
                                   or args.group_diffusion or args.group_refraction_scale is not None):
    args.web_capsules = True
directory = args.directory or FIXTURES / "macos"
if args.moving_toolbar:
    # The fixture supplies both fields on each render, independent of capsule charts.
    dark = increased_contrast = False
else:
    conditions = json.loads((directory / "conditions.json").read_text())
    dark = conditions["glass.png"]["appearance"] == "NSAppearanceNameDarkAqua"
    increased_contrast = conditions["glass.png"]["increaseContrast"]
adapter = wgpu.gpu.request_adapter_sync(power_preference="high-performance")
device = adapter.request_device_sync()
if args.hlsl:
    def compile_stage(stage, entry):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"glass.spv"
            subprocess.run(["glslang", "--quiet", "-D", "-V", "-S", stage, "-e", entry,
                            root/"ports/windows/renderer/glass.hlsl", "-o", path], check=True)
            return device.create_shader_module(code=path.read_bytes())

    vertex = compile_stage("vert", "vertex")
    fragment = compile_stage("frag", "fragment")
    if args.group_refraction_scale is None:
        print(f"HLSL via SPIR-V on {adapter.info['device']} ({adapter.info['backend_type']})")
else:
    shader = (root / "shaders/glass.wgsl").read_text()
    vertex = fragment = device.create_shader_module(code=shader)


def make_pipeline(fragment, *, ordinary=False):
    return device.create_render_pipeline(
        layout="auto",
        vertex={"module": vertex, "entry_point": "vertex"},
        fragment={"module": fragment, "entry_point": "fragment", "targets": [{"format": "rgba8unorm"}],
                  "constants": {"ordinary_surface": 1.} if ordinary else {}},
    )


pipeline = make_pipeline(fragment)
sampler = device.create_sampler(min_filter="linear", mag_filter="linear", mipmap_filter="linear")


def read_rgb(name):
    with Image.open(directory / f"{name}.png") as source:
        return np.asarray(source.convert("RGB")).astype(float)


def encode_glass(commands, texture, output, cy, strength, *, load_op="clear", clip=None,
                 dark=dark, contrast=increased_contrast, renderer=pipeline, **material):
    parameters = lens_parameters(output.width, cy, strength, dark=dark, contrast=contrast, **material)
    if args.hlsl:
        parameters += bytes(16)  # full-size texture, zero snapshot origin and cbuffer padding
    uniform = device.create_buffer_with_data(data=parameters, usage=wgpu.BufferUsage.UNIFORM)
    bindings = device.create_bind_group(layout=renderer.get_bind_group_layout(0), entries=[
        {"binding": 0, "resource": texture.create_view()},
        {"binding": 1, "resource": sampler},
        {"binding": 2, "resource": {"buffer": uniform}},
    ])
    render_pass = commands.begin_render_pass(color_attachments=[{"view": output.create_view(),
        "load_op": load_op, "store_op": "store", "clear_value": (0, 0, 0, 0)}])
    render_pass.set_pipeline(renderer)
    render_pass.set_bind_group(0, bindings)
    if clip is not None:
        render_pass.set_scissor_rect(*clip)
    render_pass.draw(3)
    render_pass.end()


def render(source, cy, strength, *, stripe_mips=False, **material):
    w, h = source.size
    extent = (w, h, 1)
    layout = {"offset": 0, "bytes_per_row": w * 4, "rows_per_image": h}
    levels = min(max(w, h).bit_length(), 5)
    texture = device.create_texture(size=extent, format="rgba8unorm", mip_level_count=levels,
        usage=wgpu.TextureUsage.TEXTURE_BINDING | wgpu.TextureUsage.COPY_DST)
    # Rebuild the four color mips from the captured backdrop. Live Metal generates them on GPU.
    mip = source
    for level in range(levels):
        mw, mh = mip.size
        device.queue.write_texture({"texture": texture, "mip_level": level}, mip.tobytes(),
            {"bytes_per_row": mw * 4, "rows_per_image": mh}, (mw, mh, 1))
        if level + 1 < levels:
            if stripe_mips:
                # The vertical bars repeat every row. Model the Vulkan UNORM
                # mip conversion with nearest-even rounding at each level.
                pair = np.asarray(mip)[0].reshape(-1, 2, 4)
                row = pair.mean(1).round().astype(np.uint8)
                mip = Image.fromarray(row[None]).resize((mw // 2, mh // 2), Image.Resampling.NEAREST)
            else:
                mip = mip.resize((max(mw // 2, 1), max(mh // 2, 1)), Image.Resampling.BOX)
    output = device.create_texture(size=extent, format="rgba8unorm",
        usage=wgpu.TextureUsage.RENDER_ATTACHMENT | wgpu.TextureUsage.COPY_SRC)
    commands = device.create_command_encoder()
    encode_glass(commands, texture, output, cy, strength, **material)
    device.queue.submit([commands.finish()])
    raw = device.queue.read_texture({"texture": output}, layout, extent)
    return np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 4)[:, :, :3].astype(float)


if args.moving_toolbar:
    from hashlib import sha256
    from moving_toolbar import capture
    if args.hlsl or args.capsule or args.web_capsules or args.group_diffusion or args.group_refraction_scale is not None:
        parser.error("Run --moving-toolbar alone with WGSL")
    capture(args.moving_toolbar, render, "wgsl", dict(device=adapter.info["device"],
            backend=adapter.info["backend_type"], shader_sha256=sha256(shader.encode()).hexdigest()))
    raise SystemExit

if args.capsule or args.web_capsules:
    if args.inactive or args.group_diffusion or args.group_refraction_scale is not None or args.export_steps:
        parser.error("Capsule comparisons require an active window and no other studies")
    def check_lenses(label, draw):
        if args.web_capsules:
            print(label, flush=True)
            if args.save_capsules:
                from glass_replay import record_capsules
                from hashlib import sha256
                import platform
                shared = draw is render
                code = shader if shared else ordinary_shader(shader)
                host = dict(system=platform.freedesktop_os_release()["PRETTY_NAME"],
                            architecture=platform.machine(), adapter=dict(adapter.info),
                            wgpu=wgpu.__version__, shader=sha256(code.encode()).hexdigest())
                record_capsules(draw, args.save_capsules / ("wgsl" if shared else "ordinary"), host)
            else:
                check_web_capsules(draw)
            return
        theme = "dark" if dark else "light"
        print(label, check_capsule(directory, draw, args.capsule, theme, contrast=increased_contrast))
        if args.capsule == "regular" and not increased_contrast:
            print(label, "compact rim [1×, 2×]", check_regular_scroll(draw, theme))

    check_lenses(f"{language} {adapter.info['device']}", render)
    if not args.hlsl:
        from ordinary_shader import ordinary_shader
        ordinary = make_pipeline(device.create_shader_module(code=ordinary_shader(shader)), ordinary=True)
        check_lenses("Linux ordinary", lambda *a, **kw: render(*a, renderer=ordinary, **kw))
    raise SystemExit(0)


def content_scores(**profile):
    # Retain the original five checkpoints for the paired calibration sweep.
    theme = "dark" if dark else "light"
    results = {}
    for scene in ("photo", "text"):
        steps, native = toolbar_motion.reference(scene, theme)
        positions = toolbar_motion.TRAVEL[steps]
        errors = []
        offsets = (0, 16, 32, 48, 64)
        for offset, actual in zip(offsets, toolbar_tiles(render, scene, theme, offsets, **profile), strict=True):
            frame = np.flatnonzero(positions == offset)[0]
            errors.append(actual.astype(float) - native[frame])
        diff = np.asarray(errors)
        assert abs(diff[:, :, :32]).mean() < 2
        results[scene] = {}
        for name, mask in (("face", toolbar_motion.FACE), ("rim", toolbar_motion.RIM)):
            values = diff[:, mask]
            results[scene][name] = dict(rgb_mae=float(abs(values).mean()),
                                        change_mae=float(abs(np.diff(values, axis=0)).mean()))
    return results


def check_content():
    theme = "dark" if dark else "light"
    for scene in ("photo", "text"):
        frames = toolbar_motion.replay(render, scene, theme)
        shaded = toolbar_motion.replay(render, scene, theme, group_shadow=1.)
        toolbar_motion.shadow_delta(frames, shaded)
        toolbar_motion.compare_shadow(frames, shaded, scene, theme)


if args.group_diffusion:
    import toolbar_diffusion
    if increased_contrast or args.group_refraction_scale is not None or args.inactive or args.export_steps:
        parser.error("Measure diffusion alone with a standard active reference")
    theme = "dark" if dark else "light"
    report = toolbar_diffusion.capture_theme(render, theme)
    report.update(language=language, theme=theme, adapter=adapter.info["device"], backend=adapter.info["backend_type"])
    args.group_diffusion.write_text(json.dumps(report, indent=2) + "\n")
    raise SystemExit(0)

if args.group_refraction_scale is not None:
    if increased_contrast:
        parser.error("Use standard contrast for the group recordings")
    theme = "dark" if dark else "light"
    scores = compare_scale(render, theme, args.group_refraction_scale, args.group_edge)
    extra = {}
    if args.group_edge is not None:
        extra["group_edge"] = args.group_edge
        for name, profile in [("default", {}), ("edited", dict(group_edge=args.group_edge,
                                                               group_refraction_scale=args.group_refraction_scale))]:
            for scene, scores_by_mask in content_scores(**profile).items():
                scores.setdefault(scene, {})[name] = {
                    mask: {key: round(value, 3) for key, value in values.items()}
                    for mask, values in scores_by_mask.items()
                }
    print(json.dumps(dict(shader=language, device=adapter.info["device"], backend=adapter.info["backend_type"],
                          appearance=theme, group_scale=args.group_refraction_scale, **extra, scores=scores), indent=2))
    raise SystemExit(0)


def check_group_shadow():
    for scale in (1, 1.5, 2):
        n = int(160 * scale)
        source = Image.new("RGBA", (n, n), (224, 178, 128, 255))
        group = (2, 8, 32)
        for vertical in (False, True):
            settings = dict(scale=scale, group=group, vertical=vertical, contrast=False)
            base = render(source, n/2, .5, **settings)
            def darkening(amount):
                return base - render(source, n/2, .5, group_shadow=amount, **settings)
            full = darkening(1.)
            half = darkening(.5)
            # Sample below the lowest member and above the highest. A rotated
            # layout should still cast its shadow down the screen.
            x = int((80 if vertical else 106) * scale)
            y = int((128 if vertical else 102) * scale)
            assert full.min() >= 0 and full.max() <= 3
            assert full[y + int(3*scale), x].max() >= 2
            assert not full[:n-y].any() and not full[y + int(10*scale):].any()
            assert not full[n//2-1:n//2+1, x].any()
            assert np.all(half <= full) and 0 < half.sum() < full.sum()
        for amount, kwargs in [
                (0., dict(group=group)), (1., dict(group=group)),
                (.5, dict(group=group, inactive=True)), (.5, dict(group=group, contrast=True)),
                (.5, {}), (.5, dict(button=True)), (.5, dict(switch=True))]:
            settings = dict(scale=scale, contrast=False)
            settings.update(kwargs)
            original = render(source, n/2, amount, **settings)
            edited = render(source, n/2, amount, group_shadow=1., **settings)
            np.testing.assert_array_equal(edited, original)
        for kwargs in [dict(group=group, group_refraction_scale=0.),
                       dict(group=(3, (-8, 8), 32), diameters=(36, 60, 44))]:
            settings = dict(scale=scale, contrast=False, **kwargs)
            base = render(source, n/2, .5, **settings)
            edited = render(source, n/2, .5, group_shadow=1., **settings)
            assert np.any(base > edited) and np.all(base >= edited)
    print(f"{language} group shadow passed at 1×, 1.5× and 2× in both orientations")


def check_group_edge():
    for scale in (1, 2):
        source = Image.new("RGBA", (160*scale, 80*scale), (55, 83, 136, 255))
        for x in range(16, 160, 32):
            source.paste((230, 162, 68, 255), (x*scale, 0, (x+16)*scale, 80*scale))
        for strength, options, changes in [
            (.5, dict(group=(2, 8, 32)), True),
            (.5, dict(group=(3, (8, -8), 32), diameters=(36, 60, 44)), True),
            (.5, {}, False), (.5, dict(button=True), False), (.5, dict(switch=True), False),
            (0., dict(group=(2, 8, 32)), False), (1., dict(group=(2, 8, 32)), False),
            (.5, dict(group=(2, 8, 32), inactive=True), False),
            (.5, dict(group=(2, 8, 32), contrast=True), False),
            (.5, dict(group=(2, 8, 32), group_refraction_scale=0.), False),
        ]:
            settings = dict(scale=scale, contrast=False)
            settings.update(options)
            baseline = render(source, 40*scale, strength, **settings)
            for edge in [dict(group_edge=(1., 0.)), dict(group_edge=(0., 1.)),
                         dict(group_diffusion=1.), dict(group_diffusion=.5, group_edge=(1., 1.))]:
                edited = render(source, 40*scale, strength, **edge, **settings)
                different = np.any(edited != baseline, axis=2)
                assert bool(different.any()) == changes, (scale, strength, options, edge)
                if changes and options["group"][0] == 2:
                    y, x = np.ogrid[:80*scale, :160*scale]
                    r = np.hypot(abs((x+.5)/scale-80)-26, (y+.5)/scale-40)
                    assert not different[r < 16].any(), "Group center changed"
                    assert not different[:, :28*scale].any(), "Escaped the group"
    print(f"{language} group edge blends isolated at 1× and 2×")


def check_finish():
    # Isolate the reflection on a flat, chromatic backdrop. These are response
    # checks, independent of the thresholds against recorded SwiftUI pixels.
    neutral = (1., 1., 1., 1.)
    cases = [
        ("clear", 0., {}),
        ("regular", 0.5, {}),
        ("frosted", 1., {}),
        ("button", 0.35, {"button": True}),
        ("group", 0.5, {"group": (3, 4, 12)}),
        ("continuous", 0.5, {"continuous": (184, 76, 24)}),
        ("thumb", 0., {"switch": True}),
        ("thumb", 0.5, {"switch": True}),
        ("thumb", 1., {"switch": True}),
        ("inactive", 0.5, {"inactive": True}),
    ]
    lifted = ordinary = None
    if not args.hlsl:
        from ordinary_shader import ordinary_shader
        # Assemble the Linux software path exactly as gpui_wgpu does.
        prefix = shader.split("@fragment fn fragment(", 1)[0]
        module = device.create_shader_module(code=prefix + (root/"ports/linux/renderer/lifted.wgsl").read_text())
        lifted = make_pipeline(module)
        ordinary = make_pipeline(device.create_shader_module(code=ordinary_shader(shader)), ordinary=True)
    for scale in (1, 2):
        source = Image.new("RGBA", (288*scale, 96*scale), (52, 94, 141, 255))
        center = (48*scale, 144*scale)
        variants = [partial(render, renderer=r) for r in (ordinary, lifted) if r is not None]
        check_dispersion(render, scale, variants)
        check_pull_sheet(render, scale, partial(render, renderer=ordinary) if ordinary else None)
        for name, strength, options in cases:
            def sample(finish, contrast=False):
                settings = dict(scale=scale, finish=finish, contrast=contrast, **options)
                pixels = render(source, center[0], strength, **settings)
                if ordinary is not None and name not in ("group", "inactive", "button"):
                    fast = render(source, center[0], strength, renderer=ordinary, **settings)
                    np.testing.assert_allclose(fast, pixels, atol=1, err_msg=f"ordinary {name}, contrast={contrast}")
                if name == "thumb" and lifted is not None:
                    fast = render(source, center[0], strength, renderer=lifted, **settings)
                    np.testing.assert_allclose(fast, pixels, atol=1, err_msg=f"lifted {strength}, contrast={contrast}")
                return pixels

            np.testing.assert_array_equal(sample((2., 0., 0., 0.), True), sample(neutral, True))
            base = sample(neutral)
            for i, value in enumerate((2., 0., 0.)):
                result = sample((*neutral[:i], value, *neutral[i+1:]))
                if name == "inactive":
                    np.testing.assert_array_equal(result, base)
                    continue
                difference = result - base
                assert not difference[:6*scale].any(), (name, i, "exterior")
                assert abs(difference[center]).max() <= 1, (name, i, "face")
                # Widening spreads light inward. Removing a reflection can only darken it.
                if i == 0:
                    assert difference.max() > 2, (name, "width")
                else:
                    assert difference.min() < -2 and difference.max() <= 1, (name, i, "gain")
            gray = sample((1., 1., 1., 0.))
            assert np.ptp(gray[center]) == 0 and np.ptp(base[center]) > 0, (name, "saturation")
            np.testing.assert_array_equal(gray[:6*scale], base[:6*scale])
    print(f"{language} glass finish passed at 1× and 2× for {len(cases)} lens cases in both contrast modes")


def check_contrast_finish():
    # The recorded Metal pass predates the Clear and Regular refinements.
    # Compare those regions directly to SwiftUI. The rest must still match Metal.
    theme = "dark" if dark else "light"
    archive = root/"evidence/macos/contrast"
    metal = archive/"metal"/theme
    native = archive/"increased"/theme
    source = Image.open(native/"steps-backdrop.png").convert("RGBA")
    with Image.open(metal/"steps-gpui-clear.png") as clear:
        cy = center_y(np.asarray(source), np.asarray(clear.convert("RGB")))
    _, masks = capsule_masks(np.asarray(source), cy)
    for style, amount in (("clear", 0.), ("regular", 0.5), ("frosted", 1.)):
        with Image.open(metal/f"steps-gpui-{style}.png") as target:
            previous = np.asarray(target.convert("RGB"), dtype=float)
        with Image.open(native/f"steps-swiftui-{style}.png") as target:
            reference = np.asarray(target.convert("RGB"), dtype=float)
        current = render(source, cy, amount, contrast=True)
        tuned = render(source, cy, amount, contrast=True, finish=(0.5, 0., 2., 0.))
        np.testing.assert_array_equal(tuned, current)
        for region, mask in masks.items():
            old = abs(previous-reference)[mask].mean()
            new = abs(current-reference)[mask].mean()
            if style == "regular" and region == "rim" and not dark:
                assert new < 0.85 * old, (style, region, old, new)
            elif (style == "clear" and region == "rim") or (dark and style == "regular"):
                assert new < 0.8 * old, (style, region, old, new)
            else:
                assert abs(current-previous)[mask].mean() < 4, (style, region)
            print(f"{language} high contrast {style} {region} vs SwiftUI {new:.2f}/255 (earlier Metal {old:.2f})")
    # The inactive curve is sampled before the active reflection. Check
    # against the full-size native chart as well as the live window replay.
    with Image.open(native/"backdrop.png") as image:
        chart = image.convert("RGBA")
    for style, amount in (("clear", 0.), ("regular", .5), ("frosted", 1.)):
        with Image.open(archive/"increased/inactive"/theme/f"chart-swiftui-{style}-inactive.png") as image:
            inactive = np.asarray(image.convert("RGB"), dtype=float)
        current = render(chart, cy, amount, contrast=True, inactive=True)
        delta = abs(current-inactive)
        face, rim = (delta[masks[k]].mean() for k in ("interior", "rim"))
        assert face < 2.5 and rim < (5 if style == "clear" else 9), (theme, style, face, rim)
        print(f"{language} high contrast inactive {style} vs SwiftUI {face:.2f} interior, {rim:.2f} rim / 255")

    # An independent native Clear window. Inactive Clear has the same
    # diffuse treatment regardless of the desktop contrast setting.
    activation = archive.parent/"activation"/theme
    with Image.open(activation/"steps-backdrop-inactive.png") as image:
        steps = image.convert("RGBA")
    with Image.open(activation/"steps-swiftui-clear-inactive.png") as image:
        target = np.asarray(image.convert("RGB"), dtype=float)
    standard = render(steps, cy, 0., contrast=False, inactive=True)
    np.testing.assert_array_equal(standard, render(steps, cy, 0., contrast=True, inactive=True))
    delta = abs(standard-target)
    face, rim = (delta[masks[k]].mean() for k in ("interior", "rim"))
    assert face < 4.5 and rim < 7, (theme, face, rim)
    print(f"{language} inactive Clear steps vs SwiftUI {face:.2f} interior, {rim:.2f} rim / 255")

    # Independent shifted chart. Keep refraction, the fitted color and the
    # high-contrast highlight under test on a second textured background.
    with Image.open(native/"backdrop-shifted.png") as image:
        shifted = image.convert("RGBA")
    for style, amount in (("clear", 0.), ("regular", 0.5)):
        with Image.open(native/f"swiftui-{style}-shifted.png") as target:
            reference = np.asarray(target.convert("RGB"), dtype=float)
        error = abs(render(shifted, cy, amount, contrast=True) - reference)
        face, rim = (error[masks[k]].mean() for k in ("interior", "rim"))
        print(f"{language} high contrast shifted {style} vs SwiftUI {face:.2f} interior, {rim:.2f} rim / 255")
        assert face < (2.5 if dark and style == "regular" else 5) and rim < 11, (style, face, rim)


check_group_shadow()
check_group_edge()
check_finish()
check_contrast_finish()


# Exercise the continuous branch in both the WGSL and translated HLSL.
# Compare with live Linux pixels, keeping the explicit circular control separate.
if not increased_contrast:
    folder = root/"evidence/interaction/shapes/linux"/("dark" if dark else "light")
    for density in (1, 2):
        directory_on_linux = folder/f"x11-{density}"
        for file, width, height, radius, y, color in [
                ("wide", 128, 64, 32, 288, "#1f5c75"), ("tall", 64, 88, 32, 288, "#1f5c75"),
                ("curves", 128, 64, 16, 64, "#666666"), ("curves", 76, 72, 36, 172, "#666666")]:
            source = Image.new("RGBA", (152*density, 96*density), color)
            image = render(source, 48*density, .5, scale=density, continuous=(width, height, radius))
            with Image.open(directory_on_linux/(file+".png")) as capture:
                live = np.asarray(capture.convert("RGB"))[(y-48)*density:(y+48)*density, 24*density:176*density]
            error = abs(live-image)
            assert error.mean() < .4 and np.percentile(error, 99.9) <= 4, (
                language, density, file, y, error.mean(), np.percentile(error, 99.9))
        # Rebuild the moving and stationary backdrops from the exposed rows.
        # Preserve the full window origin for mip alignment at each density.
        current = root/"evidence/interaction/capsule-refraction"
        theme = "dark" if dark else "light"
        for i in range(5):
            with Image.open(current/"shapes/linux"/theme/f"x11-{density}"/f"shift-{i}.png") as capture:
                live = np.asarray(capture.convert("RGB"))
            source = Image.new("RGBA", (520*density, 352*density))
            for y, top, bottom in ((12, 0, 224), (240, 224, 352)):
                strip = Image.fromarray(live[y*density:y*density+1])
                source.paste(strip.resize((source.width, (bottom-top)*density)), (0, top*density))
            lenses = [(x, 64, 128, 64, 16) for x in (100, 260, 420)]
            lenses.extend((x, 172, 76, 72, 36) for x in (100, 260, 420))
            if i == 0:
                lenses.extend((x, 288, 128, 64, r) for x, r in ((100, 16), (260, 24), (420, 32)))
            for x, y, width, height, radius in lenses:
                image = render(source, y*density, .5, cx=x*density, scale=density,
                               continuous=(width, height, radius))
                tile = np.s_[(y-44)*density:(y+44)*density, (x-72)*density:(x+72)*density]
                error = abs(live[tile]-image[tile])
                assert error.mean() < .4 and np.percentile(error, 99.9) <= 4, (
                    language, density, i, x, y, error.mean(), np.percentile(error, 99.9))
        bitmap = current/"images/linux"/theme/f"x11-{density}"
        with Image.open(bitmap/"center.png") as bare, Image.open(bitmap/"glass.png") as glass:
            replay = render(bare.convert("RGBA"), 300*density, .5, cx=460*density,
                            scale=density, continuous=(72, 32, 16))
            tile = np.s_[284*density:316*density, 424*density:496*density]
            error = abs(replay[tile]-np.asarray(glass.convert("RGB"))[tile])
            assert error.mean() < 1.5 and np.percentile(error, 99) <= 5, (language, density, error.mean(), np.percentile(error, 99))
        chart = root/"evidence/interaction/clear-capsules/after"/theme/f"x11-{density}"
        with Image.open(chart/"bare.png") as bare:
            source = bare.convert("RGBA")
        for state, strength in (("clear", 0.), ("quarter", .25)):
            with Image.open(chart/(state+".png")) as capture:
                live = np.asarray(capture.convert("RGB"))
            for width, height, y in ((72, 32, 60), (104, 48, 180), (140, 64, 300)):
                for x in (96, 280, 464):
                    replay = render(source, y*density, strength, cx=x*density, scale=density,
                                    continuous=(width, height, height/2))
                    tile = np.s_[(y-height//2)*density:(y+height//2)*density,
                                 (x-width//2)*density:(x+width//2)*density]
                    error = abs(replay[tile]-live[tile])
                    # Quarter strength samples the reconstructed lower-resolution mips.
                    mean_limit = .8 if state == "clear" else 2.25
                    assert error.mean() < mean_limit and np.percentile(error, 99) <= 5, (
                        language, density, state, width, x, error.mean(), np.percentile(error, 99))
    print(f"{language} replayed 36 Clear and quarter-strength Vulkan crops")
    print(f"{language} continuous corners matched 74 live Vulkan crops")
    print(f"{language} replayed both Vulkan bitmap densities")


# A lifted switch contracts the 24 pt track to about 18 pt inside its clear lens.
if not increased_contrast:
    for density in (1, 2):
        panel = Image.new("RGBA", (160*density, 80*density), "#388fa3")
        panel.paste("#0075f9", (53*density, 28*density, 107*density, 52*density))
        for side in (-1, 1):
            x = (80+side*9)*density
            image = render(panel, 40*density, 0., cx=x, scale=density, switch=True)
            column = image[:, x]
            stripe = np.flatnonzero(column[:, 2]-column[:, 1] > 70)
            assert abs(len(stripe)/density-18) <= 1
            assert np.array_equal(image[:, :30], np.asarray(panel)[:, :30, :3])
    print(f"{language} switch: both thumb positions contract the track to 18 ± 1 pt at 1× and 2×")


# At the left edge of a 36 pt button, a 4 pt stripe should appear twice.
# Probe the reflected copy and the undisturbed stripe through the full strength range.
if not increased_contrast:
    for density in (1, 2):
        panel = Image.new("RGBA", (160*density, 80*density), "#388fa3")
        panel.paste("#000000", (41*density, 0, 45*density, 80*density))
        contrast = []
        for step in range(21):
            values = render(panel, 40*density, step/20, scale=density, button=True)
            assert np.array_equal(values[:, :24*density], np.asarray(panel)[:, :24*density, :3])
            profile = values[40*density].mean(axis=1)
            base = profile[60*density:90*density].mean()
            contrast.append(base-profile[42*density:44*density].mean())
            if step == (10 if dark else 7):
                assert base-profile[30*density:33*density].min() > 15
                assert abs(base-profile[36*density]) < 10
        assert contrast[0] > contrast[10] > contrast[20], contrast
        # Keep the local pixel unchanged while the far end of the button
        # crosses a neutral edge. Flat and split fills must agree at Clear.
        size = (160*density, 80*density)
        split = Image.new("RGBA", size, "#303030")
        split.paste("#d0d0d0", (80*density, 0, *size))
        for amount in (0., .35, .5):
            def button_row(image):
                return render(image, 40*density, amount, scale=density, button=True)[40*density]
            row = button_row(split)
            for x, level in ((60, 48), (100, 208)):
                flat = button_row(Image.new("RGBA", size, (level, level, level, 255)))
                delta = (row[x*density]-flat[x*density]).mean()
                # Both samples are deep inside the lens. This neutral split
                # fully engages the gray curve, without any rim contribution.
                def ramp(lo, hi):
                    t = np.clip((level/255-lo)/(hi-lo), 0, 1)
                    return t*t*(3-2*t)
                mid = ramp(.365, .735)*(1-ramp(.79, 1.))
                bias = 255*(-.118*mid-.019*level/255 if dark else .104*(1-ramp(.025, .40))+.007-.015*mid)
                assert abs(delta-2*amount*bias) <= 1, (dark, density, x, amount, delta)
            # Blue shadow and warm highlights average to a neutral center.
            # The local saturated colors still need the original response.
            colorful = Image.new("RGBA", size, "#203868")
            colorful.paste("#e0c898", (80*density, 0, *size))
            row = button_row(colorful)
            for x, rgb in ((60, "#203868"), (100, "#e0c898")):
                flat = button_row(Image.new("RGBA", size, rgb))
                assert np.array_equal(row[x*density], flat[x*density])
    print(f"{language} button: neutral and colored splits, refracted stripe and 21 strengths passed at 1× and 2×")

    # Change only the field outside the left edge. The face and far rim
    # must stay fixed. The near reflection follows the shared highlight dial.
    for density in (1, 1.5, 2):
        w, h = round(160*density), round(80*density)
        left = round(34*density)
        responses = []
        for gain in (0., 1., 2.):
            rows = []
            for outside in ("#101010", "#f3f3f3"):
                panel = Image.new("RGBA", (w, h), "#646464")
                draw = ImageDraw.Draw(panel)
                draw.rectangle((w//2, 0, w, h), fill="#b0b0b0")
                draw.rectangle((0, 0, round(24*density), h), fill=outside)
                frame = render(panel, h//2, .5 if dark else .35, scale=density, button=True,
                               button_size=(92, 28), finish=(1., gain, 1., 1.))
                rows.append(frame[h//2, left:w-left])
            response = rows[1] - rows[0]
            assert not response[round(2*density):].any(), "external reflection leaked into face"
            responses.append(response[0].mean())
        off, normal, doubled = responses
        assert off == 0 and normal > 15 and abs(doubled - 2*normal) <= 2, (density, responses)

    from button_optics import LAST, SCROLL, compare
    from button_scroll_metrics import SIDE, X, Y, positions_for, reference, still
    shade = "dark" if dark else "light"
    for scene, last in LAST.items():
        source = button_scene(scene)
        frames = np.stack([button_tile(render, source, i, dark) for i in range(last + 1)])
        compare(frames, shade, scene)
        if scene != "stripes":
            case = "wheel" if scene == "camera" else "brick"
            study = SCROLL / "exposure/photos" / shade
            face = (abs(X) < 72) & (abs(Y) < 21)
            for app in ("gpui", "swiftui"):
                face &= (still(study/app/"enabled.png") == still(study/app/"disabled.png")).all(-1)
            for app in ("gpui", "swiftui"):
                error = abs(frames[0] - still(study/app/case/"return.png"))
                assert error[face].mean() < (1 if app == "gpui" else 7), (app, scene)
                if app == "swiftui":
                    assert error[SIDE].mean() < 8, (app, scene)

    # Check the new shader against the original Metal face away from the
    # changed rim. The Linux button is wider because its label measures 4 pt more.
    mac = SCROLL / "exposure" / shade / "gpui/60"
    count = len(json.loads((mac/"timeline.json").read_text())["frames_ms"])
    captures = {"Metal": recorded_frames(mac, count, compact=True, dimensions=(224, 80))}
    for desktop in ("wayland", "x11"):
        with Image.open(SCROLL/"reflection/linux"/shade/(desktop+"-2")/"scroll.png") as im:
            captures[desktop] = np.asarray(im).reshape(-1, 80, 224, 3)

    chart = button_scene("stripes")
    assert not np.ptp(np.asarray(chart), axis=0).any(), "Stripe mip replay requires identical rows"
    expected = reference("stripes")
    y, x = np.mgrid[-39.5:40, -111.5:112]
    samples = {w: np.stack([button_tile(render, chart, i, dark, w) for i in range(1, 49)]) for w in (92, 96)}
    for platform, originals in captures.items():
        macos = platform == "Metal"
        width = 92 if macos else 96
        offsets, _ = positions_for(originals, expected, platform)
        atlas = dict(zip(offsets, originals, strict=True))
        exposed = abs(originals[:, 40].astype(float)-originals[:, 2]).mean(axis=(0, 2))
        span = np.flatnonzero(exposed > 1)
        assert (span[0], span[-1]) == (110-width, 113+width), (platform, span)
        delta = abs(samples[width].astype(np.int16) - np.stack([atlas[i] for i in range(1, 49)]))
        regions = {"face": (abs(x) < 72) & (abs(y) > 17) & (abs(y) < 21)}
        if not macos:
            regions["rim"] = (abs(abs(x)-width) < 2.1) & (abs(y) < 10)
        for name, mask in regions.items():
            values = delta[:, mask].mean(axis=(1, 2))
            print(f"{language} moving {name} vs {platform} at {width} pt: {np.mean(values):.3f} mean, {max(values):.3f} worst")
            assert max(values) < 1, (platform, name, max(values))


# A signed press offset must affect only glass coverage, in both directions.
sample = Image.new("RGBA", (320, 160), (106, 124, 145, 255))
rest = render(sample, 80, 0.5, scale=1)
for step in [-20, 20]:
    pressed = render(sample, 80, 0.5, scale=1, brightness=step/255)
    assert np.max(abs(pressed[65:95, 90:230, :3].astype(float) - rest[65:95, 90:230, :3] - step)) <= 1
    assert np.array_equal(pressed[:30], rest[:30])
print(f"{language} button face: ±20 RGB levels inside the lens, exterior unchanged")



# Check all three joins in an even row at fractional scale, including the outer bounds.
for gap in (8, 32):
    stripe = Image.new("RGBA", (576, 144), (56, 143, 163, 255))
    row = render(stripe, 72, .5, scale=1.5, group=(4, gap, 32))
    pitch = int(1.5 * (44 + gap))
    covered = np.max(abs(row[72] - row[72, 0]), axis=1) > 2
    assert np.all(covered[288 + np.array([-3, -1, 1, 3]) * pitch // 2])
    assert np.all(covered[288 + np.array([-1, 0, 1]) * pitch] == (gap == 8))
    assert not covered[:64].any() and not covered[-64:].any()
print(f"{language} four-member row: three joins, separation and outer bounds passed at 1.5×")


for gap in (8, 32):
    panel = Image.new("RGBA", (384, 384), (56, 143, 163, 255))
    for vertical in (True, False):
        pixels = render(panel, 192, .5, scale=1.5, group=(3, gap, 32),
                        vertical=vertical, diameters=(36, 60, 44))
        if vertical:
            pixels = pixels.swapaxes(0, 1)
        covered = np.max(abs(pixels - pixels[0, 0]), axis=2) > 2
        centers = 192 + (1.5 * np.array([-52-gap, -4, 48+gap])).astype(int)
        joins = 192 + (1.5 * np.array([-34-gap/2, 26+gap/2])).astype(int)
        assert np.all(covered[192, joins] == (gap == 8))
        assert np.all(abs(covered[:, centers].sum(axis=0) - [54, 90, 66]) <= 2)
print(f"{language} mixed circles: both axes, diameters and both joins passed at 1.5×")


# A correct midpoint can hide a sharp cusp. Sample both flanks against the actual
# SwiftUI regular-glass trios, independently of the live Metal implementation.
def check_contours(uneven=False):
    errors = []
    theme = "dark" if dark else "light"
    panel = Image.new("RGBA", (640, 640), (31, 89, 107, 255))
    cases = [("touching", 0), ("approach-8", 8), ("approach-16", 16)]
    if uneven:
        cases = [("first-join", (8, 32)), ("hit-first", (-8, 8)), ("both-overlap", (-8, -8)),
                 ("hit-last", (8, -8)), ("second-join", (32, 8))]
    for vertical in (False, True):
        if uneven:
            fixture = "gaps/vertical" if vertical else "gaps/horizontal"
        else:
            fixture = "layouts/vertical" if vertical else "layouts/mixed"
        directory = root / "evidence/interaction" / fixture / theme / "swiftui"
        for name, gap in cases:
            native = specimen(directory / (name + ".png"))
            if vertical:
                native = native.swapaxes(0, 1)
            for row, sizes in enumerate(LAYOUTS[:2]):
                actual = render(panel, 320, .5, scale=2, group=(3, gap, 32),
                                vertical=vertical, diameters=sizes if row or uneven else None)
                if vertical:
                    actual = actual.swapaxes(0, 1)
                centers, offsets = lane(sizes, gap, 2)
                masks = [face_mask(frame, frame[cy, 20], 320, cy, 320+centers[0], max(sizes), 2, 148)
                         for frame, cy in [(native, 80+160*row), (actual, 320)]]
                for offset in offsets:
                    mid = masks[0].shape[1]//2 + offset
                    a, b = [m[:, mid-24:mid+24].sum(axis=0)/2 for m in masks]
                    errors.extend(abs(a-b))
    error = float(np.mean(errors))
    assert error < .6, error
    layout = "uneven" if uneven else "uniform"
    print(f"{language} vs SwiftUI ({layout} gaps): {len(errors)} cross-sections, mean width error {error:.3f} pt")


def check_rims():
    # The live window PNGs carry the display profile. The WGSL target uses sRGB values.
    theme = "dark" if dark else "light"
    errors = [[], []]
    for vertical in (False, True):
        mode = "vertical" if vertical else "mixed"
        path = root / "evidence/interaction/contours" / mode / theme / "swiftui/apart.png"
        with Image.open(path) as im:
            display = ImageCms.ImageCmsProfile(BytesIO(im.info["icc_profile"]))
            rgb = ImageCms.profileToProfile(im.convert("RGB"), display, ImageCms.createProfile("sRGB"))
            native = np.asarray(rgb, dtype=float)[:640, im.width//2-320:im.width//2+320]
        if vertical:
            native = native.swapaxes(0, 1)
        for row, sizes in enumerate(LAYOUTS):
            color = (163, 97, 122) if row == 3 else (31, 89, 107)
            panel = Image.new("RGBA", (640, 640), (*color, 255))
            actual = render(panel, 320, .5, scale=2, group=(3, 48, 32),
                            vertical=vertical, diameters=sizes if row else None)
            if vertical:
                actual = actual.swapaxes(0, 1)
            for y, x, depth in rim_samples(sizes, 48):
                diff = abs(actual[320+y, 320+x] - native[80+160*row+y, 320+x])
                for values, mask in zip(errors, (depth < 0, depth >= 0)):
                    values.append(diff[mask])
    outside, inside = (np.concatenate(values).mean() for values in errors)
    print(f"{language} vs SwiftUI (rim, sRGB): outside {outside:.3f}, inside {inside:.3f} / 255")
    assert outside < 6 and inside < 6, (outside, inside)


def check_stripes():
    # Recreate both historical stripe positions, including the exposed start of the shifted lane.
    theme = "dark" if dark else "light"
    errors = {"face": [], "rim": []}
    for mode in ("mixed", "vertical", "uneven", "uneven-vertical"):
        vertical = mode.endswith("vertical")
        gaps = (8, -8) if mode.startswith("uneven") else (8, 8)
        for name, shift in (("striped-a", 0), ("striped-b", 16)):
            path = root / "evidence/interaction/rim" / mode / theme / "swiftui" / (name+".png")
            with Image.open(path) as im:
                display = ImageCms.ImageCmsProfile(BytesIO(im.info["icc_profile"]))
                rgb = ImageCms.profileToProfile(im.convert("RGB"), display, ImageCms.createProfile("sRGB"))
                native = np.asarray(rgb, dtype=float)[:640, im.width//2-320:im.width//2+320]
            if vertical:
                native = native.swapaxes(0, 1)
            for row, sizes in enumerate(LAYOUTS):
                panel = Image.new("RGBA", (640, 160), (163, 97, 122) if row == 3 else (31, 89, 107))
                for i in range(20):
                    x = i*32+shift
                    panel.paste((46, 84, 140, 255) if i%2 else (242, 158, 38, 255), (x, 0, x+32, 160))
                if vertical:
                    panel = panel.transpose(Image.Transpose.TRANSPOSE)
                actual = render(panel, panel.height/2, .5, scale=2, group=(3, gaps, 32),
                                vertical=vertical, diameters=sizes)
                if vertical:
                    actual = actual.swapaxes(0, 1)
                diff = abs(actual-native[160*row:160*(row+1)])
                y, x = np.ogrid[:160, :640]
                for offset, r in zip(lane(sizes, gaps, 2)[0], sizes):
                    d = np.hypot(x+.5-320-offset, y+.5-80)
                    errors["face"].append(diff[(d > 14) & (d < r-4)])
                for y, x, _ in rim_samples(sizes, gaps, outer_only=True):
                    errors["rim"].append(diff[80+y, 320+x])
    face, rim = (np.concatenate(values).mean() for values in errors.values())
    print(f"{language} vs SwiftUI (stripes, sRGB): face {face:.3f}, rim {rim:.3f} / 255")
    assert face < 10 and rim < 16, (face, rim)


def check_layer_travel(theme):
    # Compare the portable renderer with a single native Metal submission.
    # The average over the full window would hide a stale rear layer.
    study = root/"evidence/macos/metal-motion/color"/theme
    for scene in layer_travel.SCENES:
        expected = layer_travel.load(study/(scene+"-travel.webp")).astype(np.int16)
        name = f"page-{theme}" if scene == "text" else scene
        with Image.open(root/"reference/groups"/(name+".png")) as image:
            source = image.convert("RGBA")
        actual = np.empty_like(expected, dtype=np.uint8)
        crossing, overlap = [], []
        for i, (offset, gap) in enumerate(zip(layer_travel.OFFSETS, layer_travel.GAPS.tolist(), strict=True)):
            for shadow in (0, 1):
                views = capture_layers(render, source, offset, shadow, gap)
                actual[i, shadow] = views[2:, 12:156, 120:280]
            delta = np.abs(actual[i] - expected[i])
            # Preserve both orders and profiles independently at each step.
            for errors, mask in zip((crossing, overlap), layer_masks(gap), strict=True):
                mask = mask[12:156, 120:280]
                if mask.any():
                    errors.append(delta[:, :, mask].mean(axis=(2, 3)))
        metrics = layer_travel.measure(actual)
        print(f"{language} vs Metal ({theme} {scene}): worst crossing {np.max(crossing):.3f}, "
              f"overlap {np.max(overlap):.3f}, means {np.mean(crossing):.3f}/{np.mean(overlap):.3f}, "
              f"shadow {metrics['shadow_change']:.3f}", flush=True)
        # The portable mip chain rounds differently from Metal. Catch a
        # changed draw order or stale sample even at a single gap.
        for region in (crossing, overlap):
            assert np.mean(region) < 2 and np.max(region) < 4, (theme, scene, np.max(region))
        assert 0 < metrics["shadow_change"] < .1, (theme, scene, metrics)


def check_layers():
    theme = "dark" if dark else "light"
    fixtures = root/"reference/groups"
    layers = replay_layers(theme, render)
    # The earlier color response reached 13.91 in light and 11.59 in dark.
    launch = np.mean([row["default"]["overlap"] for row in layers["rocket"].values()])
    assert launch < 10.5, (theme, launch)
    check_layer_travel(theme)

    # Match the no-line control in each paint order before scoring the displaced
    # response. Compare the same screen-space RGB as the live Metal measurement.
    archive = root/"evidence/interaction/lines"/theme/"swiftui/frames.webp"
    with Image.open(archive) as sheet:
        display = ImageCms.ImageCmsProfile(BytesIO(sheet.info["icc_profile"]))
        transform = ImageCms.buildTransformFromOpenProfiles(ImageCms.createProfile("sRGB"), display, "RGB", "RGB")
        names = [row["name"] for row in csv.DictReader((fixtures/"lines.csv").read_text().splitlines())]
        frames = dict(zip(names, np.asarray(sheet, dtype=float).reshape(len(names), 168, 400, 3)))
    mask = line_mask()
    errors = []
    for scene, paper, ink in (("slate", "#354f7a", "#f4df90"), ("sand", "#e7c797", "#273b60")):
        for side, order in ((-1, "left-right"), (1, "right-left")):
            for width in (0, 1, 2, 4, 8):
                panel = Image.new("RGBA", (640, 640), paper)
                if width:
                    panel.paste(ink, (320-width, 0, 320+width, 640))
                painted = paint_pair(render, paint_pair(render, panel, side), -side)
                tile = painted.crop((120, 316, 520, 484)).convert("RGB")
                actual = np.asarray(ImageCms.applyTransform(tile, transform), dtype=float)
                diff = (actual-frames[f"{scene}-{width:02}-{order}"])[mask]
                if width == 0:
                    control = diff
                else:
                    errors.append(abs(diff-control).mean())
    print(f"{language} layers (line response, display RGB): {np.mean(errors):.3f} / 255")
    assert np.mean(errors) < 8, errors


if not increased_contrast:
    check_contours()
    check_contours(uneven=True)
    check_rims()
    check_stripes()
    check_displacement(render, "dark" if dark else "light")
    check_content()
    check_layers()


print(f"Offscreen {language} on {adapter.info['device']} through {adapter.info['backend_type']}")
fixtures = [
    ("backdrop", "glass", "gpui-regular", "swiftui-clear", "swiftui-regular"),
    ("backdrop-shifted", "shifted", "gpui-regular-shifted", "swiftui-clear-shifted", "swiftui-regular-shifted"),
    ("steps-backdrop", "steps-gpui-clear", "steps-gpui-regular", "steps-swiftui-clear", "steps-swiftui-regular"),
]
for bare, clear, regular, swift_clear, swift_regular in fixtures:
    with Image.open(directory / f"{bare}.png") as backdrop:
        source = backdrop.convert("RGBA")
    w, h = source.size
    scale = w / 700
    cy = center_y(np.asarray(source), read_rgb(clear))
    y, x = np.indices((h, w)) + 0.5
    dx, dy = (x - w / 2) / scale, (y - cy) / scale
    distance = np.hypot(np.maximum(abs(dx) - 86, 0), dy) - 38
    mask = (distance < -2) & ((abs(dx) > 53) | (abs(dy) > 12))
    def export_steps(style, actual, target):
        if bare != "steps-backdrop" or args.export_steps is None:
            return
        output = args.export_steps
        output.mkdir(parents=True, exist_ok=True)
        box = (round(w/2-136*scale), round(cy-48*scale), round(w/2+136*scale), round(cy+48*scale))
        for label, pixels in ((language.lower(), actual), ("swiftui", target)):
            Image.fromarray(pixels.astype(np.uint8)).crop(box).save(output / f"{style}-{label}.png")
        (output / "conditions.json").write_text(json.dumps(dict(
            shader=language, device=adapter.info["device"], backend=adapter.info["backend_type"],
            dark=dark, scale=scale, crop=box, center=[w/2-box[0], cy-box[1]],
            increased_contrast=increased_contrast), indent=2)+"\n")

    for style, native_name, swift_name in [("clear", clear, swift_clear), ("regular", regular, swift_regular)]:
        actual = render(source, cy, 0.5 if style == "regular" else 0.0)
        native = read_rgb(native_name)
        metal_error = np.abs(actual[mask] - native[mask]).mean()
        swift = read_rgb(swift_name)
        swift_error = np.abs(actual[mask] - swift[mask]).mean()
        export_steps(style, actual, swift)
        print(f"{native_name}: material MAE vs GPUI Metal {metal_error:.2f}, vs SwiftUI {swift_error:.2f} / 255")
        assert metal_error < 4.0, "portable shader diverged from GPUI Metal"
        assert swift_error < (9 if style == "clear" else 12), "portable shader diverged from SwiftUI"
        if style == "clear" and bare != "steps-backdrop":
            error = transect_offset(actual, native, cy, scale, increased_contrast=increased_contrast)
            print(f"  median line position difference from live GPUI Metal {error:.2f} pt")
            assert error < 1.0, "portable refraction diverged from GPUI Metal"

    # A fresh capture contains full windows. The repository stores identical native
    # crop pixels in a lossless atlas so the showcase and portability test share evidence.
    archive = directory / "strength"
    fresh = (directory / "strength-000.png").is_file()
    if not fresh and not archive.exists():
        continue
    if bare == "backdrop":
        left, top, right, bottom = strength_crop(w, cy)
        region = np.s_[top:bottom, left:right]
        cw, ch = right - left, bottom - top
        atlas = None
        if not fresh:
            with Image.open(archive / "gpui-strength.webp") as packed:
                atlas = np.asarray(packed.convert("RGB")).astype(float)
        errors = []
        for index, percent in enumerate(STRENGTHS):
            frame = render(source, cy, percent / 100.)[region]
            if fresh:
                reference = read_rgb(f"strength-{percent:03d}")[region]
            else:
                tx, ty = tile_position(index, cw, ch)
                reference = atlas[ty:ty + ch, tx:tx + cw]
            errors.append(np.abs(frame - reference)[mask[region]].mean())
        print(f"Strength sweep vs live GPUI Metal: {len(errors)} positions, worst interior MAE {max(errors):.2f}/255")
        assert max(errors) < 4.0, "portable strength sweep diverged from Metal"
    if bare in ("backdrop", "steps-backdrop"):
        name = "swiftui-frosted" if bare == "backdrop" else "steps-swiftui-frosted"
        target = read_rgb(name if fresh else "strength/" + name)
        actual = render(source, cy, 1.)
        export_steps("frosted", actual, target)
        error = np.abs(actual - target)[mask].mean()
        print(f"{bare} Frosted vs SwiftUI composite: {error:.2f}/255")
        assert error < 8.0, "portable Frosted diverged from the SwiftUI composite"

check_ordered_scene(device, vertex, sampler, encode_glass, render, increased_contrast)

if args.inactive:
    focus_records = json.loads((args.inactive / "conditions.json").read_text())
    for scene in ("chart", "steps"):
        with Image.open(args.inactive / f"{scene}-backdrop-inactive.png") as image:
            source = image.convert("RGBA")
        for style, level in (("clear", 0.), ("regular", .5), ("frosted", 1.)):
            name = f"{scene}-gpui-{style}-inactive.png"
            state = focus_records[name]
            assert state["appearance"] == conditions["glass.png"]["appearance"]
            assert state["increaseContrast"] == increased_contrast and state["scale"] == source.width / 700
            assert not state["keyWindow"] and not state["mainWindow"]
            with Image.open(args.inactive / name) as image:
                metal = np.array(image.convert("RGB"), dtype=float)
            # Use the key specimen to locate the lens independent of the inactive material.
            center = center_y(np.asarray(source), read_rgb("glass" if scene == "chart" else "steps-gpui-clear"))
            _, masks = capsule_masks(np.asarray(source), center)
            delta = np.abs(render(source, center, level, inactive=True) - metal)
            errors = [delta[mask].mean() for mask in masks.values()]
            print(f"{name}: inactive {language} vs Metal {errors[0]:.2f} interior, {errors[1]:.2f} rim / 255")
            assert max(errors) < 4, (name, errors)
