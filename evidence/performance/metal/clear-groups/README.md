# Metal snapshots behind Clear groups

At 128 × 64 pt pitch, a grid of 48 Clear groups now uses six snapshots. On an Apple M2 Max, median GPU command time fell from 3.083 ms to 0.678 ms. The adjacent 127 × 64 pt grid still requires 47 snapshots.

## Dense groups at 2x

The [planner](../../../../patches/glass_region.rs) now uses the vertex shader’s exact expansion of a Clear group. It rounds the result outward once to find the first and last possible writes. A base-level read starts at a texel center. The transfer covers the maximum displacement, the frost offset and half a texel for coordinate error, rounded up to include the second bilinear tap. This also bounds a join where the normal changes direction.

For example, at 2× the 44 pt circles have a 57.2 px maximum ray, 0.9 px frost and a 2 px exterior strip. The filter needs at most 59 px on either side of the expanded quad. A 64 px gap between neighboring groups allows both exterior strips, that filter and a pixel for fractional positioning. At 62 px the planner preserves the dependency. The same rule handles vertical groups.

The [paired recording](dense.json) compares `f22fcb12c` with `fceda855e` on macOS 27.3.1, December 29, 2026. Both used the same prepared shader, upload code, Metal pipeline and eight-by-six photo grid. Each run alternated the planners for four warm-up and 40 measured pairs at each pitch. The repeat reversed the pitch order and starting planner. Timings cover GPU copies and draws. No pointer, touch, CPU submission or display timing was measured.

| Pitch in points | Copies | Median ms | Repeat median ms | Repeat p95 ms | Pairs faster |
| --- | ---: | ---: | ---: | ---: | ---: |
| 127 × 64 | 47 → 47 | 2.723 → 2.772 | 3.125 → 3.117 | 4.441 → 4.496 | 39/80 |
| 128 × 64 | 47 → 6 | 3.083 → 0.678 | 3.314 → 0.712 | 5.067 → 1.248 | 80/80 |
| 128 × 76 | 48 → 2 | 3.166 → 0.637 | 4.329 → 0.831 | 4.833 → 0.908 | 80/80 |
| 136 × 80 | 2 → 2 | 0.791 → 0.797 | 0.814 → 0.818 | 0.843 → 0.842 | 36/80 |
| 144 × 88 | 2 → 2 | 0.849 → 0.851 | 0.849 → 0.861 | 0.894 → 0.922 | 35/80 |
| 180 × 108 | 2 → 2 | 0.903 → 0.910 | 0.918 → 0.915 | 1.175 → 0.979 | 36/80 |

At 128 × 64 pt the copied area fell from 3,136,512 to 2,412,544 pixels. The six remaining copies respect dependencies between rows. When the number of copies stayed the same, timings were mixed. Wider grids with two passes showed no consistent improvement.

All [314 layouts](dense-layouts.json) matched fresh ordered rendering exactly on the same texture grid. The replay includes 36 quarter-pixel motion checks at both sides of the sharing boundary in both orientations. It fills the previous texture with magenta to expose any missing pixels. Comparing the six photo grids across planner versions, the peak channel change was one level out of 255 when crops merged. The other grids stayed identical.

Run `python3 evidence/performance/metal/clear-groups/dense.py` to review the timings. To record again, run `./scripts/prepare`, build the probe as in [the Metal replay](../../../../scripts/replay-metal), then pass `--build PATH_TO_GPUI_OUT_DIR NEW_REPORT.json` to the same Python script. The build directory must contain `scene.h` and `stitched_shaders.metal`. The comparison reads the preceding planner from Git.

## Initial Clear group comparison

On an [Apple M2 Max](environment.json), a grid of 48 Clear groups at 136 × 80 pt pitch needed two background copies instead of 48. In the first run, median GPU command time dropped from 3.402 ms to 0.610 ms. At 128 × 64 pt pitch the groups still depended on the preceding draw. The transfer shrank but timings were mixed.

## Why a smaller read works

The [Clear group ray](../../../verification/moving-optics/clear-groups/README.md) bends by at most 1.30 radii with the default refraction. The [planner](../../../../patches/glass_region.rs) multiplies the bound by the configured scale of the bend. It includes the frost radius, fractional coverage, bilinear neighbors and a rounding margin on both axes. Even at a join the ray cannot be longer than the bound. The renderer keeps the original coordinate system for each planned texture and can share a snapshot when all reads and writes permit it.

This applies to active, uniformly sized Clear groups sampling only the base level on Metal. Higher mip levels, mixed diameters, shadow requests, increased contrast, inactive windows and other strengths retain their previous rules. No other renderer uses the new bound.

## Repeated GPU timings

The [paired measurements](results.json) use a 2× offscreen grid of eight columns and six rows. Each cell contains two 44 pt circles with an 8 pt gap and 32 pt container spacing. The same launch picture and shader ran with both the previous conservative read bounds and the new bounds. After four warm-up pairs we alternated the order of the two modes for 40 pairs, then repeated the experiment. Browser validation was running concurrently. No pointer, touch or display timing is involved. Command buffer timestamps include copies and draws. They exclude CPU submission, input delivery and presentation.

| Pitch in points | Passes | Copied pixels | Median ms, first | Median ms, repeat | p95 ms, repeat |
| --- | ---: | ---: | ---: | ---: | ---: |
| 128 × 64 | 47 → 47 | 4,855,976 → 3,136,512 | 3.250 → 3.207 | 3.472 → 3.881 | 5.038 → 5.469 |
| 136 × 80 | 48 → 2 | 4,878,300 → 2,210,816 | 3.402 → 0.610 | 4.238 → 0.614 | 4.804 → 0.865 |
| 144 × 88 | 48 → 2 | 4,952,796 → 2,525,184 | 3.128 → 0.483 | 4.213 → 0.750 | 5.191 → 0.934 |
| 180 × 108 | 18 → 2 | 4,911,368 → 3,680,640 | 2.431 → 0.904 | 2.356 → 0.911 | 2.999 → 0.974 |

The [replay](../../../../scripts/metal_clear_groups.py) also tests nonintegral coordinates, four scales, clipped boundaries, overlaps, reversed order, both axes, varied radii, custom refraction and opt-outs. It paints a solid magenta background into the snapshot before each partial copy. All 276 outputs in the initial recording matched a fresh ordered draw on the same texture grid exactly. Changing the crop by coalescing copies changes normalized texture coordinates. Compared with the conservative planner the largest difference was one channel level out of 255. The highest mean over changed picture area was 0.001122 levels.

To repeat on macOS with the prepared development dependencies, run the Metal transfer suite in a new output folder. The new report includes one timing run. The full Metal replay also runs the ordering assertions without collecting timings.

```sh
./scripts/replay-metal target/clear-transfer --transfers-only
```
