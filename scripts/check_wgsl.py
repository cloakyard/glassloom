"""Compare offscreen WGSL or HLSL against captured GPUI Metal and native SwiftUI surfaces."""
from pathlib import Path
import argparse
import csv
from io import BytesIO
import json
import struct
import subprocess
import tempfile

import numpy as np
from PIL import Image, ImageCms, ImageDraw
import wgpu
from ordered_scene import check_ordered_scene
from scroll_metrics import Recording, COMMANDS, registration
from toolbar_metrics import recorded_frames, LAYOUTS, face_mask, lane, layer_masks, line_mask, rim_samples, specimen
from fixture import STRENGTHS, capsule_masks, center_y, strength_crop, tile_position

root = Path(__file__).resolve().parent.parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("directory", nargs="?", type=Path, default=root / "evidence/macos")
parser.add_argument("--inactive", type=Path, help="matching raw focus capture for this appearance")
parser.add_argument("--hlsl", action="store_true",
                    help="compile Windows HLSL through glslang and run it on the host WebGPU adapter")
parser.add_argument("--export-steps", type=Path, help="save three tonal-step crops and their SwiftUI references")
parser.add_argument("--group-refraction-scale", type=float,
                    help="only compare a group scale with 1 on the recorded SwiftUI texture studies")
parser.add_argument("--group-edge", nargs=2, type=float, metavar=("FALLOFF", "FILTER"),
                    help="compare two 0–1 group edge blends with the original SwiftUI texture study")
args = parser.parse_args()
if args.group_edge is not None:
    if not all(0 <= v <= 1 for v in args.group_edge):
        parser.error("Group edge values must be in the range 0 to 1")
    if args.group_refraction_scale is None:
        args.group_refraction_scale = 1.
if args.group_refraction_scale is not None:
    if not 0 <= args.group_refraction_scale <= 2 or args.inactive or args.export_steps:
        parser.error("Use a group scale from 0 to 2 on its own with an active reference")
language = "HLSL" if args.hlsl else "WGSL"
directory = args.directory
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
                            root/"ports/windows/renderer/glass.hlsl", "-o", path], check=True, stdout=subprocess.DEVNULL)
            return device.create_shader_module(code=path.read_bytes())

    vertex = compile_stage("vert", "vertex")
    fragment = compile_stage("frag", "fragment")
    if args.group_refraction_scale is None:
        print(f"HLSL via SPIR-V on {adapter.info['device']} ({adapter.info['backend_type']})")
else:
    shader = (root / "shaders/glass.wgsl").read_text()
    vertex = fragment = device.create_shader_module(code=shader)


def make_pipeline(fragment):
    return device.create_render_pipeline(
        layout="auto",
        vertex={"module": vertex, "entry_point": "vertex"},
        fragment={"module": fragment, "entry_point": "fragment", "targets": [{"format": "rgba8unorm"}]},
    )


pipeline = make_pipeline(fragment)
sampler = device.create_sampler(min_filter="linear", mag_filter="linear", mipmap_filter="linear")


def read_rgb(name):
    with Image.open(directory / f"{name}.png") as source:
        return np.asarray(source.convert("RGB")).astype(float)


def encode_glass(commands, texture, output, cy, strength, *, cx=None, load_op="clear", clip=None,
                 scale=None, inactive=False, brightness=0., group=None, vertical=False, diameters=None,
                 group_refraction_scale=1., group_edge=(0., 0.), group_shadow=0.,
                 switch=False, button=False, button_size=(100, 36), continuous=None,
                 finish=(1., 1., 1., 1.), contrast=increased_contrast, renderer=pipeline):
    w = output.width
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
    bend = 45 * (group_refraction_scale if members > 1 else 1.)
    # GlassGroupEdge stores the three profile blends as normalized bytes.
    edge = [int(np.float32(v)*np.float32(255.) + np.float32(.5))/255. for v in (*group_edge, group_shadow)]
    parameters = struct.pack("28f", cx if cx is not None else w/2, cy, half_x*scale, half_y*scale, radius*scale, scale,
                             0. if inactive else (-5.25 if switch else bend)*scale, frost*scale, strength, float(dark), float(inactive), float(contrast),
                             brightness, offset*scale, spacing*scale, members, *sizes, float(vertical), float(button), *finish, *edge)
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


def content_scores(**profile):
    # ScreenCaptureKit delivered display-space RGB. The layer still carries the same profile.
    theme = "dark" if dark else "light"
    results = {}
    base = root/"evidence/interaction/content"
    with Image.open(base/"layers"/(theme+".png")) as still:
        display = ImageCms.ImageCmsProfile(BytesIO(still.info["icc_profile"]))
    y, x = np.ogrid[:128, :320]
    r = np.hypot(abs(x+.5-160)-52, y+.5-64)
    face = (r < 40) & (r > 12)
    rim = (r >= 40) & (r < 46) & (abs(x+.5-160) > 52)
    for scene, name in (("photo", "coffee"), ("text", "page-"+theme)):
        with Image.open(root/"reference/groups"/(name+".png")) as image:
            source = image.convert("RGBA")
        register = registration(scene, theme)
        record = Recording(base/scene/theme/"swiftui", theme, register)
        positions = np.r_[0, COMMANDS[record.steps-1]]
        errors = []
        for offset in (0, 16, 32, 48, 64):
            frame = np.flatnonzero(positions == offset)[0]
            rgb = Image.fromarray(record.images[np.r_[0, record.presented][frame]])
            native = np.asarray(ImageCms.profileToProfile(rgb, display, ImageCms.createProfile("sRGB")), dtype=float)
            panel = Image.new("RGBA", (640, 640))
            panel.paste(source, (20, 264-2*offset))
            actual = render(panel, 400, .5, scale=2, group=(2, 8, 32), **profile)[336:464, 160:480]
            errors.append(actual-native)
        diff = np.asarray(errors)
        assert abs(diff[:, :, :32]).mean() < 2
        results[scene] = {}
        for name, mask in (("face", face), ("rim", rim)):
            values = diff[:, mask]
            results[scene][name] = dict(rgb_mae=float(abs(values).mean()),
                                        change_mae=float(abs(np.diff(values, axis=0)).mean()))
    return results


def check_content():
    for scene, scores in content_scores().items():
        interior, edge = scores["face"]["rgb_mae"], scores["rim"]["rgb_mae"]
        print(f"{language} vs SwiftUI ({scene}, sRGB): face {interior:.3f}, rim {edge:.3f} / 255")
        assert interior < (12 if scene == "photo" else 6) and edge < 14, (interior, edge)


if args.group_refraction_scale is not None:
    if increased_contrast:
        parser.error("Use standard contrast for the group recordings")
    from stripe_metrics import compare_scale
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
            for edge in [(1., 0.), (0., 1.), (1., 1.)]:
                edited = render(source, 40*scale, strength, group_edge=edge, **settings)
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
        ("inactive", 0.5, {"inactive": True}),
    ]
    lifted = None
    if not args.hlsl:
        # Assemble the Linux software path exactly as gpui_wgpu does.
        prefix = shader.split("@fragment fn fragment(", 1)[0]
        module = device.create_shader_module(code=prefix + (root/"ports/linux/renderer/lifted.wgsl").read_text())
        lifted = make_pipeline(module)
    for scale in (1, 2):
        source = Image.new("RGBA", (288*scale, 96*scale), (52, 94, 141, 255))
        center = (48*scale, 144*scale)
        for name, strength, options in cases:
            def sample(finish, contrast=False):
                settings = dict(scale=scale, finish=finish, contrast=contrast, **options)
                pixels = render(source, center[0], strength, **settings)
                if name == "thumb" and lifted is not None and not contrast:
                    fast = render(source, center[0], strength, renderer=lifted, **settings)
                    np.testing.assert_allclose(fast, pixels, atol=1)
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
    # The original increased-contrast capture supplies the tonal backdrop.
    # Use the later Metal run for the corrected high-contrast material.
    theme = "dark" if dark else "light"
    archive = root/"evidence/macos/contrast"
    metal = archive/"metal"/theme
    source = Image.open(archive/"increased"/theme/"steps-backdrop.png").convert("RGBA")
    with Image.open(metal/"steps-gpui-clear.png") as clear:
        cy = center_y(np.asarray(source), np.asarray(clear.convert("RGB")))
    _, masks = capsule_masks(np.asarray(source), cy)
    errors = []
    for style, amount in (("clear", 0.), ("regular", 0.5), ("frosted", 1.)):
        with Image.open(metal/f"steps-gpui-{style}.png") as target:
            reference = np.asarray(target.convert("RGB"), dtype=float)
        normal = render(source, cy, amount, contrast=True)
        tuned = render(source, cy, amount, contrast=True, finish=(0.5, 0., 2., 0.))
        np.testing.assert_array_equal(tuned, normal)
        errors.extend(abs(normal-reference)[mask].mean() for mask in masks.values())
    assert max(errors) < 4, errors
    print(f"{language} Increase Contrast unchanged, worst tonal region MAE vs Metal {max(errors):.2f}/255")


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

    # The exposed backdrop, button and mips share the same pixel origin
    # as the 2× Mac replay. Exclude both apps' label strokes from the face.
    shade = "dark" if dark else "light"
    stripes = root / "evidence/interaction/button/scroll/exposure"
    study = stripes / "photos" / shade
    y, x = np.mgrid[-39.5:40, -111.5:112]
    face = (abs(x) < 72) & (abs(y) < 21)
    side = (abs(abs(x)-92) < 2.1) & (abs(y) < 10)
    def crop(app, name):
        with Image.open(study/app/(name+".crop.png")) as tile:
            return np.asarray(tile.convert("RGB"))
    for app in ("gpui", "swiftui"):
        face &= (crop(app, "enabled") == crop(app, "disabled")).all(-1)
    for photo, case in (("camera", "wheel"), ("brick", "brick")):
        with Image.open(root / "reference/groups" / (photo+".png")) as source:
            frame = source.convert("RGBA").resize((1024, 1024), Image.Resampling.BILINEAR).crop((0, 0, 720, 680))
        tile = render(frame, 464, .5 if dark else .35, cx=540, scale=2,
                      button=True, button_size=(92, 28))[424:504, 428:652]
        for app in ("gpui", "swiftui"):
            error = abs(tile-crop(app, case+"/return"))
            interior, sides = error[face].mean(), error[side].mean()
            print(f"{language} button vs {app} on {photo}: face {interior:.3f}, sides {sides:.3f}")
            limits = (1, 2) if app == "gpui" else (7, 8)
            assert interior < limits[0] and sides < limits[1], (app, photo, interior, sides)


    # The measured label makes this button 92 pt wide on Mac, 96 on
    # Linux. Check each recorded silhouette before comparing its sides.
    with Image.open(root / "reference/groups/stripes.png") as im:
        chart = im.convert("RGBA").resize((1536, 720), Image.Resampling.BILINEAR)
    assert not np.ptp(np.asarray(chart), axis=0).any(), "Stripe mip replay requires identical rows"
    reference = np.asarray(chart)[424, :, 0].astype(float)
    strips = np.stack([reference[428+2*i:652+2*i] for i in range(385)])

    def normalized(rows):
        centered = rows - rows.mean(1, keepdims=True)
        return centered / np.linalg.norm(centered, axis=1, keepdims=True)

    mac = stripes / shade / "gpui/60"
    count = len(json.loads((mac/"timeline.json").read_text())["frames_ms"])
    captures = {"Metal": recorded_frames(mac, count, compact=True, dimensions=(224, 80))}
    for desktop in ("wayland", "x11"):
        with Image.open(stripes / "linux" / shade / (desktop+"-2") / "scroll.png") as im:
            captures[desktop] = np.asarray(im).reshape(-1, 80, 224, 3)
    for platform, frames in captures.items():
        width = 92 if platform == "Metal" else 96
        scores = normalized(frames[:, 2, :, 0]) @ normalized(strips).T
        assert np.all(scores.max(1) > .99)
        atlas = dict(zip(scores.argmax(1), frames, strict=True))
        exposed = abs(frames[:, 40].astype(float)-frames[:, 2]).mean(axis=(0, 2))
        span = np.flatnonzero(exposed > 1)
        assert (span[0], span[-1]) == (110-width, 113+width), (platform, span)
        rim = (abs(abs(x)-width) < 2.1) & (abs(y) < 10)
        # Compare the face above and below the label, independent of platform fonts.
        interior = (abs(x) < 72) & (abs(y) > 17) & (abs(y) < 21)
        errors = []
        for step in range(1, 49):
            image = chart.crop((step*2, 0, step*2+720, 680))
            tile = render(image, 464, .5 if dark else .35, cx=540, scale=2,
                          button=True, button_size=(width, 28), stripe_mips=platform != "Metal")[424:504, 428:652]
            delta = abs(tile-atlas[step])
            errors.append((delta[rim].mean(), delta[interior].mean()))
        for name, values in zip(("rim", "face"), np.transpose(errors), strict=True):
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


def check_layers():
    # The foreground of the first pair must be in the second pair's snapshot.
    def paint_pair(image, side):
        cx, cy = 320+72*side, 400+16*side
        pixels = render(image, cy, .5, cx=cx, scale=2, group=(2, 8, 32))
        panel = Image.fromarray(pixels.astype(np.uint8)).convert("RGBA")
        pen = ImageDraw.Draw(panel)
        for sign in (-1, 1):
            x = cx+52*sign
            pen.rectangle((x-8, cy-4, x+7, cy+3), fill="white")
            if sign == 1:
                pen.rectangle((x-4, cy-8, x+3, cy+7), fill="white")
        return panel

    theme = "dark" if dark else "light"
    fixtures = root/"reference/groups"
    archive = root/"evidence/interaction/field"/theme/"swiftui/frames.webp"
    with Image.open(archive) as sheet:
        display = ImageCms.ImageCmsProfile(BytesIO(sheet.info["icc_profile"]))
        srgb = ImageCms.profileToProfile(sheet, display, ImageCms.createProfile("sRGB"))
        names = [row["name"] for row in csv.DictReader((fixtures/"field.csv").read_text().splitlines())]
        frames = dict(zip(names, np.asarray(srgb, dtype=float).reshape(len(names), 168, 400, 3)))
    crossing, overlap = layer_masks()
    for scene in ("coffee", "chelsea", "rocket"):
        source = Image.open(fixtures/(scene+".png")).convert("RGBA")
        errors, correlations = [], []
        for offset in (0, 32, 64):
            key = f"{scene}-{offset:02}-"
            panel = Image.new("RGBA", (640, 640))
            panel.paste(source, (2*int(160-source.width/4), 2*int(232-source.height/4)-2*offset))
            native, actual = [], []
            for side, order in ((-1, "left-right"), (1, "right-left")):
                result = paint_pair(paint_pair(panel, side), -side)
                actual.append(np.asarray(result, dtype=float)[316:484, 120:520, :3])
                native.append(frames[key+order])
                errors.append(abs(actual[-1]-native[-1])[overlap].mean())
            edges = [(a-b)[crossing].ravel() for a, b in (native, actual)]
            correlations.append(np.corrcoef(*edges)[0, 1])
        print(f"{language} layers ({scene}, sRGB): overlap {np.mean(errors):.3f} / 255, min rim correlation {min(correlations):.3f}")
        assert np.mean(errors) < 17 and min(correlations) > .5, (errors, correlations)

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
                painted = paint_pair(paint_pair(panel, side), -side)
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
    check_content()
    check_layers()


def transect(pixels, row, scale):
    r, g, b = pixels[row, round(226*scale):round(474*scale), :3].T
    # Clear attenuates the orange stripe's channel differences at increased contrast.
    gain = 0.41967 if increased_contrast else 1.
    hits = np.flatnonzero((r-g > 12*gain) & (r-b > 32*gain))
    assert hits.size > 4, "missing chart transect"
    return hits.mean()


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
            rows = [round(cy + side * (38 - inset) * scale) for inset in range(2, 13) for side in (-1, 1)]
            error = np.median([abs(transect(actual, row, scale) - transect(native, row, scale)) / scale for row in rows])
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
