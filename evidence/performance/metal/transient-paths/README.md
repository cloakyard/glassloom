# Transient Metal path attachments

On December 27, 2026 the Apple M2 Max on macOS 27.3.1 (26C91) reported
**zero allocated bytes for the 4× multisample attachment** in all nine
offscreen draws using the [transient target patch](../../../../patches/gpui-0.2.2-metal-path-target.patch).
The single-sample texture still holds the result for subsequent paint.
The [recording](results.json) includes Metal’s `allocatedSize` for each
texture and a SHA-256 digest of each resolved BGRA8 image.
The recorded run used Metal API Validation. A separate run without
validation returned the same allocation sizes and image digests.

| Starting size in pixels | Private pair | Transient pair | Dedicated bytes saved |
| --- | ---: | ---: | ---: |
| 1920 × 1080 | 42,434,560 | 8,486,912 | 33,947,648 |
| 3840 × 2160 | 169,738,240 | 33,947,648 | 135,790,592 |
| 513 × 351 | 4,030,464 | 901,120 | 3,129,344 |

## What was checked

The [runner](measure.py) extracts the prepared GPUI renderer’s target
allocation, render-pass attachment setup, vertex layout and rasterization
pipeline. A temporary copy reverses the target patch to provide the private
baseline. The [probe](probe.rs) uses the release build’s stitched Metal
shaders to render a solid triangle overlapping a translucent quadratic
edge. Each pass clears the multisample attachment and resolves it once.

Each of four configurations starts with a pathless scene and no targets.
A first path allocates both textures. A same-size notification preserves
both texture identities, then a mirrored draw exercises the clear. A
pathless resize releases both references. A new path draws at half the
dimensions, rounded down. This includes a 256 × 175 result for the odd-size
control. Both textures retain the expected dimensions, pixel formats and
sample counts.

All **27 full-frame comparisons** matched the private baseline byte for
byte, including alpha. Each of nine images had three comparisons. One used
the production allocator. Two copies of the allocator separately simulated
an unsupported family and a null return from creating the memoryless
texture. Both used private storage with the original allocation size.
These simulations ran on Apple silicon. Actual Intel hardware and real
allocation failures remain unverified.

This is an isolated resource and pixel check. It uses synthetic vertices,
a minimal scene and a stub pacing object. It bypasses the GPUI instance
upload, final sprite compositing, window presentation and user input.
The byte counts cover retained texture allocations. Tile memory use,
in-flight resources, process memory, latency and frame rate were not
measured.

The [later compact layout comparison](../compact-paths/README.md) uses the same controls. With a prepared managed uploader the current probe also exercises the actual intermediate draw, instance buffer and shader bindings. Add `--gradients` to select clipped sRGB and Oklab fills. The original fixture remains available for sources that predate the managed uploader.

## Reproduction

The renderer snapshot includes the target change in `61effe1c4`.
Prepare GPUI and build the release probe with `--features presentation-trace`.
Use the same Rust toolchain and a release directory containing one build
of each dependency. From the repository root on a supported Mac run

```sh
MTL_DEBUG_LAYER=1 python3 evidence/performance/metal/transient-paths/measure.py \
  --release "${CARGO_TARGET_DIR:-target}/release" --require-memoryless \
  > target/transient-paths.json
```

Omit `--require-memoryless` to inspect a Mac using the private fallback.
The script builds the standalone probe with `rustc` and removes its
temporary sources, executable and readbacks. It checks each run against
the private allocator on the same device. Renderer and shader hashes
identify the measured sources and may change in later builds.
