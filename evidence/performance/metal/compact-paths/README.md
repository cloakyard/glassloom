# Sharing fill and clip data between path vertices

Revision `d98321bfd` [stores](../../../../patches/glass_paths.rs) each path's background and clipped bounds once. The [Metal shader](../../../../patches/gpui-0.2.2-metal-path-compact.patch) reads the bounds for clipping and uses the same index for the fragment fill. The commands bind two aligned ranges of the same managed buffer. The entire batch must fit before either range is written. The sprite composite, path order, sample count and blend math stay the same.

A vertex shrinks from 104 bytes to 20 bytes. Each path adds one 88-byte style. For the 68-path chart with 40,188 vertices the field data falls from 4,179,552 to 809,744 bytes, **80.6% less**. These totals exclude alignment and sprite records. An additional 256-byte binding alignment can offset the savings in a tiny batch. For example, a single triangle with one style ends at byte 344 instead of 312 when starting at zero. Both fit before a sprite at byte 512.

## Live timing

[32 windows](captures.json) ran the [same chart](../path-scenes/README.md) with private resolve and memoryless multisample storage on both sides. The [baseline binary](results.json) is byte-identical to the revised binary in the preceding study. Only the vertex and style layout changed. Each value below is the median of eight window statistics in ms. All 16 CPU comparisons improved. GPU p95 fell in seven of eight pairs at 60 Hz and six of eight at 120 Hz.

| Requested Hz | Build | CPU encoding median | GPU p95 | Update to display p95 | Enqueue to display p95 | Estimated missed slots |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 60 | Inline | 0.3124 | 2.5375 | 28.3725 | 28.4060 | 5 |
| 60 | Compact | 0.1513 | 2.4160 | 28.1005 | 28.1325 | 0 |
| 120 | Inline | 0.2195 | 2.6855 | 40.2800 | 48.5980 | 0 |
| 120 | Compact | 0.1097 | 2.6775 | 40.3985 | 48.7270 | 1 |

The 120 Hz GPU change is small. Enqueue to display p95 got worse in six of the eight 120 Hz pairs. All 3,840 measured steps reached Metal presentation, all exceeded one requested period, and the final idle seconds had zero submissions. This comparison predates the startup change.

The [timing method](../path-scenes/README.md#what-the-clocks-cover) describes the M2 Max setup on December 27, 2026. Both trials used macOS 27.3.1, 2× Aqua, 24 controls, scripted AppKit wheel input, three synchronized drawables and both launch orders. The 4K drawable extended beyond the built-in panel.

Run `python3 scripts/compact_frames.py evidence/performance/metal/compact-paths --check-recorded` or generate the [interactive report](../path-scenes/review.py) with Python 3. For a new comparison use two disposable trees at `a21a2cb84` and `d98321bfd`. Follow the [chart build steps](../path-scenes/README.md#replay-or-recapture) with both layout revisions left intact. Apply only `study.patch` to each prepared tree. Pass the two absolute probe paths in order to `python3 scripts/compact_frames.py target/my-layouts --capture "$before" "$after"`.

## Offscreen path pixels

The [managed upload probe](../transient-paths/measure.py) compared the inline and compact layouts on macOS 27.3.1 (26C91), Apple M2 Max, Xcode 27.3 and Rust 1.101.0. Each run requested Metal API Validation. A synthetic solid triangle overlaps a translucent quadratic edge in the first scene. The second paints clipped sRGB and Oklab gradients, with two triangles in the first path and an empty path between it and the quadratic edge. Mirrored geometry exercises reuse. The three initial drawable sizes are 1920 × 1080, 3840 × 2160 and 513 × 351. Each test also draws at half size.

The [fixtures](../transient-paths/fixtures.rs) mirror private input fields and call the prepared renderer's uploader, intermediate draw method and shaders. Each draw starts at an unaligned instance offset and has exactly enough room after alignment. Additional checks cover a buffer one byte short, arithmetic overflow, guard bytes, empty input, the sprite offset and every style, clip and vertex attribute in the compact streams. CPU-only checks exercise a 192-vertex batch on an exact 256-byte boundary and 40,188 synthetic vertices in 68 paths. The dense batch spans 809,824 bytes, including 80 alignment bytes and excluding sprite data.

The [comparison](check.py) rechecks all saved BGRA8 digests and attachment allocations, including the original [solid reference](../transient-paths/results.json). Each of 18 before and after image pairs uses the private, production, simulated unsupported and simulated failed-allocation configurations. These tests exclude tessellation, final sprite rendering, real input and display timing.

Run the following commands in a full checkout with Python 3. For a fresh capture, use a supported Mac and set `before` and `after` to prepared source trees at `a21a2cb84` and the compact revision. Each tree needs one matching release build with `--features presentation-trace` in its own target directory.

```sh
study=evidence/performance/metal/compact-paths
python3 "$study/check.py"
mkdir -p target/path-pixels
for build in before after; do
    tree=$before
    if [ "$build" = after ]; then tree=$after; fi
    for scene in solid gradient; do
        option=
        if [ "$scene" = gradient ]; then option=--gradients; fi
        MTL_DEBUG_LAYER=1 python3 evidence/performance/metal/transient-paths/measure.py \
          --renderer "$tree/.deps/gpui/src/platform/mac/metal_renderer.rs" \
          --release "$tree/target/release" --require-memoryless $option \
          > "target/path-pixels/$build-$scene.json"
    done
done
python3 "$study/check.py" target/path-pixels
```

## Full-window and motion checks

The [combined 0.3 comparison](regression.json) covers the same binaries as the [input trial](../startup/product/results.json), including the startup redraw change. In light and dark on the same Mac, the earlier and revised builds produced identical RGBA8 pixels for all 44 windows. Pointer results and SwiftUI comparison scores matched the [previous measurements](../path-upload/windows.json). The revised run enabled Metal API Validation. These checks preserve the existing optical differences from SwiftUI.

The 36 PNG and WebP outputs from the Metal replay also matched byte for byte. The replay uses each revision's stitched shaders. It checks other glass drawing paths separately from the gradient and buffer tests above.

For each revision run `./scripts/compare-paths "$probe"` and `./scripts/compare-shapes "$probe"` with the corresponding release probe. Save each printed directory and pass them to `python3 evidence/performance/metal/path-upload/windows.py --paths "$pathsBefore" "$pathsAfter" --shapes "$shapesBefore" "$shapesAfter"`. In each prepared tree run `python3 scripts/metal-replay.py "$outDir" "$destination"` using the GPUI output directory containing that build's `scene.h` and `stitched_shaders.metal`. Compare the PNG and WebP SHA-256 values at matching relative paths.
