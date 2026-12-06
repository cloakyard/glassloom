"""Render the ordered backdrop operation for the planned GPUI wgpu backend."""
import numpy as np
from PIL import Image
import wgpu


def check_ordered_scene(device, glass_shader, sampler, encode_glass, reference_render, increased_contrast):
    # Use the glass shader's fullscreen vertex output for solid draws and mip generation.
    helpers = device.create_shader_module(code="""
        @fragment fn stripe() -> @location(0) vec4f { return vec4f(1., .6, .2, 1.); }
        @fragment fn foreground() -> @location(0) vec4f { return vec4f(0., 1., 0., 1.); }
        @group(0) @binding(0) var src: texture_2d<f32>;
        @group(0) @binding(1) var filtering: sampler;
        @fragment fn mip(@builtin(position) p: vec4f) -> @location(0) vec4f {
            let dims = vec2f(textureDimensions(src));
            return textureSampleLevel(src, filtering, p.xy / max(floor(dims * .5), vec2f(1.)), 0.);
        }
    """)
    def pipeline(entry):
        return device.create_render_pipeline(layout="auto",
            vertex={"module": glass_shader, "entry_point": "vertex"},
            fragment={"module": helpers, "entry_point": entry, "targets": [{"format": "rgba8unorm"}]})

    stripe, foreground, mip = (pipeline(name) for name in ("stripe", "foreground", "mip"))

    def paint(cmd, view, program, *, clear=None, rect=None, bindings=None):
        desc = {"view": view, "load_op": "load", "store_op": "store"}
        if clear is not None:
            desc.update(load_op="clear", clear_value=clear)
        draw = cmd.begin_render_pass(color_attachments=[desc])
        draw.set_pipeline(program)
        if rect:
            draw.set_scissor_rect(*rect)
        if bindings:
            draw.set_bind_group(0, bindings)
        draw.draw(3)
        draw.end()

    worst = 0
    # Multiples of 16 keep four GPU and CPU box-filter mip levels aligned.
    for width, height, scale in [(704, 384, 1.), (1056, 576, 1.5)]:
        size = (width, height, 1)
        cy = height / 2
        target = device.create_texture(size=size, format="rgba8unorm",
            usage=wgpu.TextureUsage.RENDER_ATTACHMENT | wgpu.TextureUsage.COPY_SRC)
        backdrop = device.create_texture(size=size, format="rgba8unorm", mip_level_count=5,
            usage=wgpu.TextureUsage.COPY_DST | wgpu.TextureUsage.TEXTURE_BINDING | wgpu.TextureUsage.RENDER_ATTACHMENT)
        views = [backdrop.create_view(base_mip_level=i, mip_level_count=1) for i in range(5)]
        groups = [device.create_bind_group(layout=mip.get_bind_group_layout(0), entries=[
            {"binding": 0, "resource": view}, {"binding": 1, "resource": sampler},
        ]) for view in views[:-1]]
        # Moving a stripe between frames makes a stale snapshot detectable. The
        # right-side clip crosses the lens. A final opaque sibling covers its center.
        for percent, toolbar in [(p, False) for p in (0, 25, 50, 75, 100)] + [(50, True)]:
            group = (3, 8, 32) if toolbar else None
            x = round((320 + percent / 2) * scale)
            stripe_width = round(25 * scale)
            clip_x = round(310 * scale)
            fg_left, fg_top = width // 2 - 15, height // 2 - 4
            cmd = device.create_command_encoder()
            paint(cmd, target.create_view(), stripe, clear=(.2, .4, .6, 1), rect=(x, 0, stripe_width, height))
            cmd.copy_texture_to_texture({"texture": target}, {"texture": backdrop}, size)
            for view, binding in zip(views[1:], groups):
                paint(cmd, view, mip, clear=(0, 0, 0, 0), bindings=binding)
            encode_glass(cmd, backdrop, target, cy, percent / 100, load_op="load",
                         clip=(clip_x, 0, width - clip_x, height), scale=scale, group=group)
            paint(cmd, target.create_view(), foreground, rect=(fg_left, fg_top, 30, 8))
            device.queue.submit([cmd.finish()])
            raw = device.queue.read_texture({"texture": target}, {"bytes_per_row": width * 4}, size)
            output = np.frombuffer(raw, np.uint8).reshape(height, width, 4)[:, :, :3]

            source = np.empty((height, width, 4), np.uint8)
            source[:] = [51, 102, 153, 255]
            source[:, x:x + stripe_width] = [255, 153, 51, 255]
            expected = reference_render(Image.fromarray(source), cy, percent / 100, scale=scale, group=group)
            assert np.array_equal(output[:, :clip_x], source[:, :clip_x, :3]), "glass escaped its clip"
            assert np.all(output[fg_top:fg_top+8, fg_left:fg_left+30] == [0, 255, 0]), "foreground paint order"
            # Grade the lens itself, excluding its intentionally clipped side and later sibling.
            y, xcoord = np.indices((height, width))
            dx, dy = (xcoord + .5 - width / 2) / scale, (y + .5 - cy) / scale
            if toolbar:
                # Include the one-point margin beyond the rightmost circle.
                mask = (np.abs(dx) <= 75) & (np.abs(dy) <= 23) & (xcoord >= clip_x)
                edge = width // 2 + round(74 * scale)
                if increased_contrast:
                    assert np.array_equal(output[:, edge:], source[:, edge:, :3]), "unexpected side stroke"
                else:
                    assert np.all(output[height//2, edge] < source[height//2, edge, :3]), "missing side stroke"
                assert np.array_equal(output[:, edge+2:], source[:, edge+2:, :3]), "stroke escaped its margin"
            else:
                mask = (np.hypot(np.maximum(abs(dx) - 86, 0), dy) < 38) & (xcoord >= clip_x)
            mask[fg_top:fg_top+8, fg_left:fg_left+30] = False
            error = np.abs(output[mask] - expected[mask]).mean()
            worst = max(worst, error)
            assert error < 1., f"ordered snapshot at {percent}% and {scale}× diverged by {error:.2f}/255"
    print(f"Ordered GPU scene: 12 frames, moving stripe, toolbar rim, clip and foreground passed at 1× and 1.5×; worst MAE {worst:.2f}/255")
