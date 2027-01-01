"""Replay Glassloom motion fixtures with the GPUI build's Metal shader and material ABI."""
import argparse
import ctypes
from functools import partial
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tempfile

import numpy as np
from PIL import Image

import toolbar_diffusion
from button_optics import LAST, verify
from glass_replay import (button_scene, button_tile, check_dispersion, check_pull_sheet, check_web_capsules,
                          check_regular_scroll, lens_parameters)
from stripe_metrics import check_displacement
from toolbar_layers import capture as split_layers, pair, panel_at, replay_layers
from layer_travel import check_travel
from metal_upload import check_uploads
from metal_margins import check_blit_margins, measure_transfers
from metal_circles import check_circles
from metal_clear_groups import verify_clear_groups
from toolbar_motion import replay, shadow_delta, verify_toolbar

ROOT = Path(__file__).resolve().parents[1]


class Metal:
    def __init__(self, build, work):
        apple = ROOT / ".deps/gpui/crates/gpui_platform_apple/src"
        glass = (apple / "glass.metal").read_bytes()
        shader = (build / "stitched_shaders.metal").read_bytes()
        if not (shader.startswith((build / "scene.h").read_bytes()) and
                shader.endswith((apple / "shaders.metal").read_bytes())):
            raise ValueError("Stale shader or bindings. Rebuild glassloom-probe before replay.")
        self.digest = hashlib.sha256(glass).hexdigest()
        library = work / "metal-replay.dylib"
        subprocess.run(["xcrun", "clang", "-dynamiclib", "-fobjc-arc", "-O2", "-I", build,
                        "-framework", "Foundation", "-framework", "Metal",
                        ROOT / "reference/interaction/MetalReplay.m", "-o", library], check=True)
        self.api = ctypes.CDLL(str(library))
        self.api.prepare_replay.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_size_t]
        self.api.render_replay.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_void_p,
                                           ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int]
        self.api.render_replay.restype = ctypes.c_double
        self.api.reset_snapshot.restype = None
        self.api.snapshot_levels.restype = ctypes.c_int
        planner = work / "region.dylib"
        subprocess.run(["rustc", "--crate-type=cdylib", "--edition=2024", "-O",
                        ROOT / "reference/interaction/MetalRegion.rs", "-o", planner], check=True)
        self.planner = ctypes.CDLL(str(planner))
        self.planner.plan_region.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p]
        self.planner.plan_region.restype = None
        self.planner.plan_passes.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
                                             ctypes.c_size_t, ctypes.c_void_p, ctypes.c_bool]
        self.planner.plan_passes.restype = None
        name = ctypes.create_string_buffer(256)
        if not self.api.prepare_replay(glass, shader, name, len(name)):
            raise RuntimeError("Unable to start the Metal glass pipeline")
        self.device = name.value.decode()

    def render(self, source, cy, strength, **settings):
        lens = lens_parameters(source.width, cy, strength, **settings)
        return self.draw(source, [lens])[0]

    def schedule(self, w, h, lenses, mode, labels):
        # The overlaid symbols represent non-glass GPUI primitives. Split
        # the input at those boundaries before asking Rust to plan a pass.
        if labels:
            for i, lens in enumerate(lenses):
                for _, count, *region in self.schedule(w, h, [lens], mode, False):
                    yield i, count, *region
        elif mode in ("planned", "untrimmed", "sequential", "conservative"):
            rows = ((ctypes.c_uint32 * 11) * len(lenses))()
            self.planner.plan_passes(w, h, b"".join(lenses), len(lenses), rows, mode != "conservative")
            if mode not in ("planned", "conservative"):
                for row in rows:
                    row[6:10] = row[2:6]
            if mode == "sequential":
                # Keep exactly the same texture coordinates and mip grids,
                # but take a fresh full snapshot for *each* original draw.
                rows = sorted(rows, key=lambda row: row[0])
                for row in rows:
                    row[1] = 1
            yield from rows
        else:
            assert mode in ("full", "cropped")
            for i, lens in enumerate(lenses):
                region = (ctypes.c_uint32 * 4)(0, 0, w, h)
                if mode == "cropped":
                    self.planner.plan_region(w, h, lens, region)
                yield i, 1, *region, *region, 5

    def draw(self, source, lenses, mode="planned", *, labels=False, upload=False):
        w, h = source.size
        assert source.mode == "RGBA" and max(w, h) >= 16
        bgra = bytearray(source.tobytes("raw", "BGRA"))
        pixels = (ctypes.c_uint8 * len(bgra)).from_buffer(bgra)
        commands = []
        copied = passes = pending = 0
        for i, *fields in self.schedule(w, h, lenses, mode, labels):
            count, x, y, width, height, left, top, cols, rows, levels = fields
            assert x <= left < left + cols <= x + width <= w
            assert y <= top < top + rows <= y + height <= h
            if not pending:
                pending = count
                copied += cols*rows
                passes += 1
            pending -= 1
            commands.append(lenses[i] + bytes((ctypes.c_uint32 * 11)(*fields, i)))
        assert pending == 0 and len(commands) == len(lenses)
        elapsed = self.api.render_replay(w, h, pixels, b"".join(commands), len(lenses), labels, upload)
        if elapsed < 0:
            raise RuntimeError("Metal readback failed")
        return np.frombuffer(bgra, np.uint8).reshape(h, w, 4)[:, :, 2::-1], copied, passes, elapsed


def travel(metal, theme, output):
    dark = theme == "dark"

    def draw(source, offset, gap, shadow):
        # Each view uses one command buffer. Draw the glyphs between backdrop
        # copies and the green registration mark after the last glass draw.
        panel = panel_at(source, offset)
        lenses = {side: lens_parameters(panel.width, dark=dark, **pair(side, gap, shadow))
                  for side in (-1, 1)}
        views = []
        for order in ((-1,), (1,), (-1, 1), (1, -1)):
            pixels = metal.draw(panel, [lenses[i] for i in order], labels=True)[0]
            views.append(pixels[316:484, 120:520])
        return np.stack(views)

    # On the return leg read back each isolated lens, then add its symbols
    # on the host. Test the live dependency against this independent path.
    split = partial(split_layers, partial(metal.render, dark=dark))
    return check_travel(theme, draw, split, output/theme)


def compare_regions(metal, output):
    report = {}
    batches = {}

    def run(label, source, lenses, repeats=1):
        # Warm up once, then balance which of the two cropped paths runs
        # first. The full-frame reference always draws in input order.
        full, pixels, _, _ = metal.draw(source, lenses, "full")
        visible = (full != np.asarray(source)[:, :, :3]).any(-1).sum()
        assert visible > 500, label
        times = {"cropped": [], "planned": []}
        for trial in range(repeats):
            for mode in (times if trial % 2 == 0 else reversed(times)):
                frame, copied, passes, elapsed = metal.draw(source, lenses, mode)
                if trial:
                    times[mode].append(round(elapsed, 4))
                    continue
                error = np.abs(frame.astype(np.int16) - full)
                stats = dict(lenses=len(lenses), full_pixels=pixels, copied_pixels=copied, passes=passes,
                             max_error=int(error.max()), mean_error=round(float(error.sum() / (3*visible)), 5))
                print(label, mode, stats, flush=True)
                assert stats["max_error"] <= 4 and stats["mean_error"] < .1, label
                if mode == "cropped":
                    report[label] = stats
                    previous = frame
                else:
                    batches[label] = stats
                    delta = np.abs(frame.astype(np.int16) - previous)
                    stats["previous_max_error"] = int(delta.max())
                    stats["previous_mean_error"] = round(float(delta.sum() / (3*visible)), 5)
                    assert stats["previous_max_error"] <= 4 and stats["previous_mean_error"] < .1, label
                    assert copied <= report[label]["copied_pixels"], label
        if repeats > 1:
            batches[label]["gpu_ms"] = times

    with Image.open(ROOT/"reference/groups/coffee.png") as image:
        art = image.convert("RGBA")
    for w, h, scale in [(960, 540, 1), (1920, 1080, 2), (3840, 2160, 2)]:
        source = art.resize((w, h), Image.Resampling.BILINEAR)
        for count in (1, 8, 24):
            cols, rows = min(8, count), max(1, count//8)
            lenses = [lens_parameters(w, h/2 + (i//cols-(rows-1)/2)*84*scale, .5,
                         cx=w/2 + (i%cols-(cols-1)/2)*56*scale, dark=False,
                         scale=scale, continuous=(48, 48, 24)) for i in range(count)]
            label = f"{w}x{h}-{count}"
            run(label, source, lenses, repeats=13)
            assert batches[label]["passes"] == cols, label
            assert report[label]["copied_pixels"] < report[label]["full_pixels"] / 3
    # Standard plates still need the source pixel at the antialiased
    # edge. Changing the input catches missing transfers on cache reuse.
    for strength, frost in [(1., 27.), (.47, 0.)]:
        plates = [struct.pack("28f", 95.5 + 150*x, 95.25 + 150*y, 48, 48, 48, 2, 0, frost,
                              strength, 0, 0, 0, .87, *([0]*8), 1, 1, 1, 1, 0, 0, 0)
                  for y in range(4) for x in range(6)]
        frame = art.resize((1920, 1080))
        expected = metal.draw(frame, plates, "full")[0]
        metal.draw(Image.new("RGBA", frame.size, "magenta"), plates)
        actual, pixels, passes, _ = metal.draw(frame, plates)
        assert passes == 4 and pixels == 362520, (strength, frost, pixels, passes)
        np.testing.assert_array_equal(actual, expected)
    # Exercise the maximum mip used by an active lens, including a
    # fractional edge location and an odd viewport with only level zero.
    for w, h, scale, strength in [(1920, 1080, 1, .5), (1920, 1080, 2, 0.), (959, 719, 1.5, 0.)]:
        label = f"shallow-{w}x{h}-{scale}x"
        lenses = [lens_parameters(w, y, strength, cx=x, dark=False, scale=scale, continuous=(48, 48, 24))
                  for x, y in [(w / 2 + .5, h / 2 + .25), (w - 32.5, h - 24.25)]]
        run(label, art.resize((w, h)), lenses, repeats=7)
        assert batches[label]["copied_pixels"] < report[label]["copied_pixels"] / 2
        assert all(row[-1] == (4 if strength else 1) for row in metal.schedule(w, h, lenses, "planned", False))

    # A small target forces identical snapshot sizes. Alternate inputs so a
    # stale chain from a previous Frosted frame cannot match by accident.
    source = art.resize((256, 192))
    reuse = []
    # At 2× the Clear button needs only the base, but its reflections
    # already need the full chain at 10%. Exercise both sides of cache growth.
    steps = [(0., False, 1), (0., True, 1), (.1, False, 3), (.1, True, 5),
             (0., True, 1), (1., True, 5), (0., False, 1), (1., False, 5)]
    for i, (strength, button, levels) in enumerate(steps):
        lens = lens_parameters(256, 96.25, strength, cx=128.5, dark=False, scale=2,
                               button=button, continuous=(48, 48, 24))
        [row] = metal.schedule(256, 192, [lens], "planned", False)
        assert list(row)[2:] == [0, 0, 256, 192, 0, 0, 256, 192, levels]
        scene = Image.fromarray(np.roll(np.asarray(source), i * 32, axis=1))
        reuse.append((scene, lens, levels, metal.draw(scene, [lens], "full")[0]))
    # No reference draw between planned passes, so it cannot refresh the chain.
    metal.api.reset_snapshot()
    for scene, lens, levels, expected in reuse:
        np.testing.assert_array_equal(metal.draw(scene, [lens])[0], expected)
        assert metal.api.snapshot_levels() == levels
    for w, h in [(960, 720), (959, 720), (960, 719), (959, 719)]:
        source = art.resize((w, h))
        # Fractional centers, clipping, mixed strengths, overlap and shadow.
        lenses = [
            lens_parameters(w, 18.5, .35, cx=60, dark=False, scale=1.5, button=True),
            lens_parameters(w, 316.25, .5, cx=491.5, dark=True, scale=2, group=(2, 8, 32), group_shadow=1.),
            lens_parameters(w, 362.5, .5, cx=581, dark=False, scale=2, vertical=True,
                            group=(3, (10, 6), 32), diameters=(36, 60, 44)),
            lens_parameters(w, 420, 0., cx=490, dark=True, scale=2, switch=True),
            lens_parameters(w, h-12, 1., cx=w-76, dark=False, scale=1.5, inactive=True),
        ]
        run(f"mixed-{w}x{h}", source, lenses)
    # Strong edges across fractional, clipped and shadowed controls.
    # The last row must see earlier layers even after the first two batch.
    y, x = np.indices((1080, 960), dtype=np.int32)
    stripes = np.where(((x + 2*y) // 15) % 2, 255, 0).astype(np.uint8)
    source = Image.fromarray(np.stack([stripes, 255-stripes, np.roll(stripes, 13, 1)], -1)).convert("RGBA")
    circles = [lens_parameters(960, cy, .5, cx=cx, dark=True, scale=2, continuous=(48, 48, 24))
               for cy in (23.25, 191.25, 359.25) for cx in (240.5, 352.5, 464.5)]
    group = lens_parameters(960, 275, .5, cx=347, dark=False, scale=2, group=(2, 8, 32), group_shadow=1.)
    for name, lenses in [("over", [*circles, group]), ("under", [group, *circles])]:
        run("striped-" + name, source, lenses)
        assert 1 < batches["striped-" + name]["passes"] < len(lenses)
    # Full-size textures are necessary on both axes at these sizes. Compare
    # every pixel with one ordered full copy per lens, including a barrier
    # that overlaps two rows, at both ends of a moving, clipped grid.
    for w, h, scale in [(959, 719, 1), (959, 719, 2), (1918, 1078, 2)]:
        scene = source.resize((w, h), Image.Resampling.NEAREST)
        for step in range(4):
            frame = Image.fromarray(np.roll(np.asarray(scene), 7 * step, axis=1))
            offset = .25 * step
            grid = [lens_parameters(w, (12 + 84 * row) * scale + offset, .5,
                                    cx=w / 2 + (col - 3.5) * 56 * scale - offset,
                                    dark=bool(step % 2), scale=scale, continuous=(48, 48, 24))
                    for row in range(3) for col in range(8)]
            barrier = lens_parameters(w, 54 * scale + offset, .5,
                                      cx=w / 2 - 1.5 * 56 * scale - offset,
                                      dark=not step % 2, scale=scale, continuous=(48, 48, 24))
            stack = grid if step < 2 else [*grid[:8], barrier, *grid[8:]]
            if step % 2:
                stack.reverse()
            label = f"resize-{w}x{h}-{scale}x-{step}"
            run(label, frame, stack)
            assert batches[label]["max_error"] == 0, label
            assert batches[label]["passes"] == (8 if step < 2 else 12), label
    (output/"batches.json").write_text(json.dumps(batches, indent=2) + "\n")
    (output/"regions.json").write_text(json.dumps(report, indent=2) + "\n")


def capture(metal, output):
    for theme in ("light", "dark"):
        folder = output / theme
        folder.mkdir(parents=True, exist_ok=True)
        dark = theme == "dark"
        render = partial(metal.render, dark=dark)
        for scene, last in LAST.items():
            source = button_scene(scene)
            grid = Image.new("RGB", (2240, (last//10 + 1)*80))
            for i in range(last+1):
                tile = button_tile(render, source, i, dark)
                grid.paste(Image.fromarray(tile), (224*(i%10), 80*(i//10)))
            grid.save(folder / (scene + ".png"))
        for scene in ("text", "photo"):
            frames = replay(render, scene, theme)
            shaded = replay(render, scene, theme, group_shadow=1.)
            delta = shadow_delta(frames, shaded)
            for name, pixels in [(scene, frames), (scene+"-shadow", delta)]:
                Image.fromarray(pixels.reshape(-1, 320, 3)).save(folder / (name + ".webp"), lossless=True)


def check_materials(metal, output):
    native, web = check_web_capsules(metal.render)
    for name, scores in native.items():
        print(name.title(), "vs SwiftUI", scores, flush=True)
        (output / f"{name}.json").write_text(json.dumps(scores, indent=2) + "\n")
    (output / "webgpu.json").write_text(json.dumps(web, indent=2) + "\n")
    compact = {}
    for theme in ("light", "dark"):
        render = partial(metal.render, dark=theme == "dark")
        for scale in (1, 2):
            check_dispersion(render, scale)
            check_pull_sheet(render, scale)
        print(theme, "lifted lens dispersion at 1× and 2× passed", flush=True)
        compact[theme] = check_regular_scroll(render, theme)
        print(theme, "compact rim [1×, 2×]", compact[theme], flush=True)
    (output / "replay-rim.json").write_text(json.dumps(compact, indent=2) + "\n")
    compare_regions(metal, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path, help="GPUI OUT_DIR containing scene.h and stitched_shaders.metal")
    parser.add_argument("output", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--uploads-only", action="store_true",
                       help="Compare aligned Metal buffers with inline material draws")
    modes.add_argument("--transfers-only", action="store_true",
                       help="Check stale margins and time paired snapshots without opening windows")
    modes.add_argument("--materials-only", action="store_true",
                       help="Compare with bundled SwiftUI and WebGPU fixtures without archived motion studies")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        metal = Metal(args.build, Path(tmp))
        host = dict(device=metal.device, shader_sha256=metal.digest,
                    os=subprocess.check_output(["sw_vers", "-productVersion"], text=True).strip(),
                    revision=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip())
        print(host, flush=True)
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / "environment.json").write_text(json.dumps(host, indent=2) + "\n")
        if not args.transfers_only and not args.materials_only:
            check_uploads(metal, args.output)
            if args.uploads_only:
                return
        if not args.materials_only:
            check_blit_margins(metal, args.output)
            check_circles(metal, args.output)
            verify_clear_groups(metal, args.output, timing=args.transfers_only)
            if args.transfers_only:
                measure_transfers(metal, args.output)
                return
        check_materials(metal, args.output)
        if args.materials_only:
            return
        capture(metal, args.output)
        layers, stripes = {}, {}
        for theme in ("light", "dark"):
            render = partial(metal.render, dark=theme == "dark")
            layers[theme] = replay_layers(theme, render, args.output/theme)
            stripes[theme] = check_displacement(render, theme)
        for name, scores in (("layers", layers), ("stripes", stripes)):
            (args.output/(name+".json")).write_text(json.dumps(scores, indent=2) + "\n")
        verify_toolbar(args.output, check_recorded=False, with_shadow=True)
        verify(args.output, check_recorded=False)
        toolbar_diffusion.record(metal, args.output/"diffusion")
        sweeps = {theme: travel(metal, theme, args.output) for theme in ("light", "dark")}
        (args.output/"travel.json").write_text(json.dumps(sweeps, indent=2) + "\n")


if __name__ == "__main__":
    main()
