"""Measure half-texel precision in the Linux copy shader before output quantization."""
import os
import platform
from pathlib import Path

import numpy as np
import wgpu


def sample_pairs(device, pixels):
    root = Path(__file__).resolve().parents[3]
    shader = device.create_shader_module(code=(root / "ports/linux/renderer/copy.wgsl").read_text())
    pipeline = device.create_render_pipeline(
        layout="auto",
        vertex={"module": shader, "entry_point": "vertex"},
        fragment={"module": shader, "entry_point": "fragment", "targets": [{"format": "rgba32float"}]},
    )
    sampler = device.create_sampler(min_filter="linear", mag_filter="linear", mipmap_filter="linear")
    width = len(pixels)
    source = device.create_texture(
        size=(width, 1, 1), format="rgba8unorm",
        usage=wgpu.TextureUsage.TEXTURE_BINDING | wgpu.TextureUsage.COPY_DST,
    )
    device.queue.write_texture({"texture": source}, pixels.tobytes(),
                               {"bytes_per_row": width * 4}, (width, 1, 1))
    group = device.create_bind_group(layout=pipeline.get_bind_group_layout(0), entries=[
        {"binding": 0, "resource": source.create_view()},
        {"binding": 1, "resource": sampler},
    ])
    # Each output pixel center falls halfway between the two input pixel centers.
    extent = (width // 2, 1, 1)
    output = device.create_texture(
        size=extent, format="rgba32float",
        usage=wgpu.TextureUsage.RENDER_ATTACHMENT | wgpu.TextureUsage.COPY_SRC,
    )
    encoder = device.create_command_encoder()
    target = encoder.begin_render_pass(color_attachments=[{
        "view": output.create_view(), "load_op": "clear", "store_op": "store",
        "clear_value": (0, 0, 0, 0),
    }])
    target.set_pipeline(pipeline)
    target.set_bind_group(0, group)
    target.draw(3)
    target.end()
    device.queue.submit([encoder.finish()])
    raw = device.queue.read_texture({"texture": output}, {"bytes_per_row": extent[0] * 16}, extent)
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 4)[:, :3].astype(float) * 255


if __name__ == "__main__":
    adapter = wgpu.gpu.request_adapter_sync()
    print(f"{platform.machine()} Python {platform.python_version()} wgpu {wgpu.__version__}")
    print(adapter.info["backend_type"], adapter.info["device"], adapter.info["description"])
    print("GALLIVM_PERF", os.environ.get("GALLIVM_PERF", "unset"))
    # Cover every byte code as the left sample. Alternate ascending and descending pairs.
    left = np.arange(256, dtype=np.uint8)
    pairs = np.column_stack((left, left ^ 1))
    pixels = np.full((pairs.size, 4), 255, dtype=np.uint8)
    pixels[:, :3] = pairs.reshape(-1, 1)
    rgb = sample_pairs(adapter.request_device_sync(), pixels)
    error = rgb - pairs.mean(axis=1, keepdims=True)
    print(f"{len(rgb)} pairs, first four red samples", rgb[:4, 0].round(6).tolist())
    print(f"Mean signed RGB error {error.mean():+.8f}, max absolute {abs(error).max():.8f} out of 255")
