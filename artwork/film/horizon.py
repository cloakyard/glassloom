"""Original record artwork and moving water, rendered before the shared glass shader."""

import math
import struct
from pathlib import Path

import numpy as np
import wgpu
from glass_replay import lens_parameters
from PIL import Image

HERE = Path(__file__).resolve().parent
W, H = 1920, 1080


def scenery():
    rng = np.random.default_rng(701)
    w, h = 2360, 664
    x = np.linspace(-0.09, 1.09, w, dtype="f") - 0.576
    y = np.linspace(0, 0.59, h, dtype="f")[:, None]
    radius = np.hypot(x * 16 / 9, y - 0.349)
    # A band of dust at an angle to the plane of the orbit.
    field = np.zeros((h, w), dtype="f")
    for n in (6, 12, 24, 48, 96, 192, 384, 768):
        layer = Image.fromarray(rng.standard_normal((n, n * 2), dtype="f"))
        field += np.asarray(layer.resize((w, h), Image.Resampling.BICUBIC)) * (6 / n) ** 0.48
    dust = np.exp(-18 * (y - 0.235 + x * 0.44 + 0.04 * field) ** 2)
    stars = rng.random((h, w))
    grain = rng.normal(0, 1.3, (h, w)).astype("f")
    ramp = np.array([0, 0.14, 0.26, 0.36, 0.44, 0.52, 0.59])

    def tint(value):
        return np.array(list(bytes.fromhex(value)), dtype="f")

    def plane(color, mask=1):
        a = np.empty((h, w, 4), dtype="uint8")
        a[:, :, :3] = np.clip(color + grain[:, :, None], 0, 255)
        a[:, :, 3] = np.clip(255 * mask, 0, 255)
        return a

    for night in (False, True):
        sky = (
            ["080b25", "272673", "5861c2", "8b57d9", "eb8eb6", "ffad85", "fa8174"]
            if night
            else ["0b1032", "3a398b", "9846a2", "ee5873", "ff814e", "ffb54f", "ff5856"]
        )
        palette = np.stack([tint(c) for c in sky])
        rgb = np.stack([np.interp(y, ramp, c) for c in palette.T], -1).astype("f")
        color = rgb + (dust * np.maximum(field + 0.6, 0) ** 1.8)[:, :, None] * tint("070408")
        color += (np.maximum(stars - 0.9988, 0) * 120000 * np.maximum(1 - y * 1.9, 0))[:, :, None]
        glow = np.exp(-np.abs(radius - 0.158) * 10)
        color += glow[:, :, None] * (tint("29aadb") if night else tint("ff9423"))
        color += np.exp(-np.abs(radius - 0.158) * 115)[:, :, None] * tint("a2a97e")
        disk = np.clip((0.158 - radius) * 1200, 0, 1)[:, :, None]
        shade = np.clip(1 - ((y - 0.349) / 0.158 + 1) * 0.5, 0, 1)[:, :, None]
        if night:
            face = (
                tint("101436")
                + (1 - shade) ** 3 * tint("4347ac")
                + np.exp((radius - 0.158).clip(max=0) * 130)[:, :, None] * tint("6de9f3")
            )
        else:
            face = tint("ff9853") + shade**0.7 * tint("0090d4")
        yield plane(color * (1 - disk) + face * disk)
        # Distinct ridgelines with nested spans of eroded rock and atmospheric haze.
        hills = (
            ["9b77ed", "765bd7", "3f389b", "201d67", "151345", "090e2c"]
            if night
            else ["fa7055", "ce3e65", "86256c", "471658", "241149", "0d0c28"]
        )
        for band in range(2):
            mountains = np.zeros((h, w, 3), dtype="f")
            alpha = np.zeros((h, w), dtype="f")
            for j in range(3 * band, 3 * band + 3):
                random = np.random.default_rng(37 * j + 270 + 12 * night)
                ridge = np.zeros(w, dtype="f")
                for octave in range(10):
                    n = 4 << octave
                    ridge += (
                        np.interp(np.arange(w), np.linspace(0, w, n), random.normal(size=n))
                        * 0.029
                        * 0.60**octave
                    )
                edge = 0.438 + 0.026 * j - 0.22 * abs(x) ** 1.35 + 0.021 * np.sin(x * 12 + j * 2) + ridge
                edge += 0.014 * np.cos(j * 0.61)
                mask = np.clip((y - edge) * 960 + 0.5, 0, 1).astype("f")
                depth = (y - edge).clip(0, 0.15)
                mist = np.exp(-(((x + 0.02) * 4) ** 2)) * (0.55 + 0.45 * np.cos(j * 0.85))
                light = tint("3d73c0" if night else "ff923b")
                fill = tint(hills[j]) + (mist * (0.40 + depth * 1.3))[:, :, None] * light
                fill += ((0.46 + field * 0.17) * np.exp(-depth * 34))[:, :, None] * light * 0.22
                mountains = np.where(
                    (mask > 0)[:, :, None],
                    fill * mask[:, :, None] + mountains * (1 - mask[:, :, None]),
                    mountains,
                )
                alpha = np.maximum(alpha, mask)
            yield plane(mountains, alpha)


class Stage:
    def __init__(self, width=W):
        self.width = width
        adapter = wgpu.gpu.request_adapter_sync(power_preference="high-performance")
        print("Film adapter", adapter.info["device"], adapter.info["backend_type"], flush=True)
        self.device = d = adapter.request_device_sync()
        self.sampler = d.create_sampler(min_filter="linear", mag_filter="linear", mipmap_filter="linear")
        self.code = (HERE.parents[1] / "shaders/glass.wgsl").read_text()
        vertex = d.create_shader_module(code=self.code)

        def pipeline(module, name):
            return d.create_render_pipeline(
                layout="auto",
                vertex={"module": vertex, "entry_point": "vertex"},
                fragment={"module": module, "entry_point": name, "targets": [{"format": "rgba8unorm"}]},
            )

        self.glass = pipeline(vertex, "fragment")
        self.scene = pipeline(d.create_shader_module(code=(HERE / "horizon.wgsl").read_text()), "scene")
        down = d.create_shader_module(
            code="""
            @group(0) @binding(0) var src: texture_2d<f32>;
            @group(0) @binding(1) var linear: sampler;
            @fragment fn mip(@builtin(position) p: vec4f) -> @location(0) vec4f {
                return textureSampleLevel(src,linear,p.xy / vec2f(textureDimensions(src)/2u),0);
            }"""
        )
        self.down = pipeline(down, "mip")
        self.tex = self.texture((width, H, 1), 5)
        self.levels = [self.tex.create_view(base_mip_level=i, mip_level_count=1) for i in range(5)]
        self.output = self.texture((width, H, 1))
        self.target = self.output.create_view()
        self.mips = [self.bind(self.down, [view, self.sampler]) for view in self.levels[:-1]]
        self.camera = self.buffer(32)
        self.sky = self.texture((2360, 664, 6))
        for i, plane in enumerate(scenery()):
            self.write(self.sky, plane, i)
        noise = np.random.default_rng(413).normal(127, 43, (256, 256, 4)).clip(0, 255).astype("uint8")
        self.waves = self.texture((256, 256, 1))
        self.write(self.waves, noise)
        repeat = d.create_sampler(
            address_mode_u="repeat", address_mode_v="repeat", min_filter="linear", mag_filter="linear"
        )
        self.bg = self.bind(
            self.scene,
            [
                self.sky.create_view(dimension="2d-array"),
                self.sampler,
                {"buffer": self.camera},
                self.waves.create_view(),
                repeat,
            ],
        )
        self.uniforms = [self.buffer(112) for _ in range(24)]
        self.lenses = [
            self.bind(self.glass, [self.tex.create_view(), self.sampler, {"buffer": buf}])
            for buf in self.uniforms
        ]

    def buffer(self, size):
        return self.device.create_buffer(size=size, usage=wgpu.BufferUsage.UNIFORM | wgpu.BufferUsage.COPY_DST)

    def texture(self, size, levels=1):
        u = wgpu.TextureUsage
        return self.device.create_texture(
            size=size,
            format="rgba8unorm",
            mip_level_count=levels,
            usage=u.RENDER_ATTACHMENT | u.TEXTURE_BINDING | u.COPY_SRC | u.COPY_DST,
        )

    def bind(self, pipeline, items):
        return self.device.create_bind_group(
            layout=pipeline.get_bind_group_layout(0),
            entries=[{"binding": i, "resource": v} for i, v in enumerate(items)],
        )

    def write(self, tex, data, z=0):
        self.device.queue.write_texture(
            {"texture": tex, "origin": (0, 0, z)},
            data,
            {"bytes_per_row": 4 * tex.width, "rows_per_image": tex.height},
            (tex.width, tex.height, 1),
        )

    def render(self, time, palette, lenses=(), source=None, focus=(0.5, 0.5), zoom=1.0, shade=0.0):
        width = self.width
        d = self.device
        enc = d.create_command_encoder()

        def start(view, load=False):
            return enc.begin_render_pass(
                color_attachments=[
                    {
                        "view": view,
                        "load_op": "load" if load else "clear",
                        "clear_value": (0, 0, 0, 1),
                        "store_op": "store",
                    }
                ]
            )

        if source is None:
            d.queue.write_buffer(
                self.camera, 0, struct.pack("8f", width, H, time, palette, *focus, zoom, shade)
            )
            render = start(self.levels[0])
            render.set_pipeline(self.scene)
            render.set_bind_group(0, self.bg)
            render.draw(3)
            render.end()
        else:
            self.write(self.tex, source.tobytes())
        if lenses:
            enc.copy_texture_to_texture({"texture": self.tex}, {"texture": self.output}, (width, H, 1))
            for level, bindings in enumerate(self.mips):
                render = start(self.levels[level + 1])
                render.set_pipeline(self.down)
                render.set_bind_group(0, bindings)
                render.draw(3)
                render.end()
            render = start(self.target, True)
            render.set_pipeline(self.glass)
            for i, lens in enumerate(lenses):
                p = struct.unpack("28f", lens)
                x, y, w, h = p[:4]
                margin = (11 if p[27] else 1) * p[5] + 2
                left, top = max(0, int(x - w - margin)), max(0, int(y - h - margin))
                right, bottom = min(width, math.ceil(x + w + margin)), min(H, math.ceil(y + h + margin))
                if left >= right or top >= bottom:
                    continue
                d.queue.write_buffer(self.uniforms[i], 0, lens)
                render.set_scissor_rect(left, top, right - left, bottom - top)
                render.set_bind_group(0, self.lenses[i])
                render.draw(3)
            render.end()
        d.queue.submit([enc.finish()])
        raw = d.queue.read_texture(
            {"texture": self.output if lenses else self.tex},
            {"bytes_per_row": width * 4, "rows_per_image": H},
            (width, H, 1),
        )
        return Image.frombytes("RGBA", (width, H), bytes(raw))


def lens(x, y, w, h, r, strength=0.22, scale=2, dark=True, **options):
    return lens_parameters(
        W, y, strength, cx=x, dark=dark, scale=scale, continuous=(w / scale, h / scale, r / scale), **options
    )


def transport(x, y, diameter, gap, strength=0.12, dark=False):
    scale = diameter / 44
    return lens_parameters(
        W, y, strength, cx=x, dark=dark, scale=scale, group=(3, gap / scale, 32), group_shadow=0.6
    )
