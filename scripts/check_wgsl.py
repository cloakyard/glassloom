"""Render the clear material from a GPUI backdrop on the local wgpu adapter."""
from pathlib import Path
import struct
import sys

import numpy as np
from PIL import Image
import wgpu
from fixture import center_y

root = Path(__file__).resolve().parent.parent
directory = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "evidence/macos"
adapter = wgpu.gpu.request_adapter_sync(power_preference="high-performance")
device = adapter.request_device_sync()
shader = device.create_shader_module(code=(root / "shaders/glass.wgsl").read_text())
pipeline = device.create_render_pipeline(
    layout="auto",
    vertex={"module": shader, "entry_point": "vertex"},
    fragment={"module": shader, "entry_point": "fragment", "targets": [{"format": "rgba8unorm"}]},
)
print(f"Offscreen WGSL on {adapter.info['device']} through {adapter.info['backend_type']}")
for source_name, live_name in [("backdrop", "glass"), ("backdrop-shifted", "shifted")]:
    source = Image.open(directory / f"{source_name}.png").convert("RGBA")
    w, h = source.size
    scale = w / 700
    live = np.asarray(Image.open(directory / f"{live_name}.png").convert("RGB")).astype(float)
    cy = center_y(np.asarray(source), live)
    extent = (w, h, 1)
    layout = {"offset": 0, "bytes_per_row": w * 4, "rows_per_image": h}
    texture = device.create_texture(size=extent, format="rgba8unorm",
        usage=wgpu.TextureUsage.TEXTURE_BINDING | wgpu.TextureUsage.COPY_DST)
    device.queue.write_texture({"texture": texture}, source.tobytes(), layout, extent)
    output = device.create_texture(size=extent, format="rgba8unorm",
        usage=wgpu.TextureUsage.RENDER_ATTACHMENT | wgpu.TextureUsage.COPY_SRC)
    parameters = struct.pack("8fI3I", w/2, cy, 124*scale, 38*scale, 38*scale, scale, 45*scale, .45*scale, 0, 0, 0, 0)
    uniform = device.create_buffer_with_data(data=parameters, usage=wgpu.BufferUsage.UNIFORM)
    sampler = device.create_sampler(min_filter="linear", mag_filter="linear")
    bindings = device.create_bind_group(layout=pipeline.get_bind_group_layout(0), entries=[
        {"binding": 0, "resource": texture.create_view()},
        {"binding": 1, "resource": sampler},
        {"binding": 2, "resource": {"buffer": uniform}},
    ])
    commands = device.create_command_encoder()
    render = commands.begin_render_pass(color_attachments=[{"view": output.create_view(),
        "load_op": "clear", "store_op": "store", "clear_value": (0, 0, 0, 0)}])
    render.set_pipeline(pipeline)
    render.set_bind_group(0, bindings)
    render.draw(3)
    render.end()
    device.queue.submit([commands.finish()])
    raw = device.queue.read_texture({"texture": output}, layout, extent)
    image = np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 4).astype(float)
    def transect(pixels, y):
        strip = pixels[y, round(226*scale):round(474*scale), :3]
        r, g, b = strip.T
        hits = np.flatnonzero((r-g > 12) & (r-b > 32))
        assert hits.size > 4
        return hits.mean()
    errors = []
    for inset in range(2, 13):
        for side in (-1, 1):
            row = round(cy + side * (38 - inset) * scale)
            errors.append(abs(transect(image, row) - transect(live, row)) / scale)
    error = np.median(errors)
    print(f"{live_name}: median line position difference from live GPUI Metal = {error:.2f} pt")
    assert error < 1.0, "portable material diverged from the GPUI renderer"
