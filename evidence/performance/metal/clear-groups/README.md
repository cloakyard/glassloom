# Metal snapshots behind Clear groups

On an [Apple M2 Max](environment.json), a grid of 48 Clear groups at 136 × 80 pt pitch needed two background copies instead of 48. In the first run, median GPU command time dropped from 3.402 ms to 0.610 ms. At the tightest spacing the groups still depended on the preceding draw. The transfer shrank but timings were mixed.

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

The [replay](../../../../scripts/metal_clear_groups.py) also tests nonintegral coordinates, four scales, clipped boundaries, overlaps, reversed order, both axes, varied radii, custom refraction and opt-outs. It paints a solid magenta background into the snapshot before each partial copy. All 276 outputs matched a fresh ordered draw on the same texture grid exactly. Changing the crop by coalescing copies changes normalized texture coordinates. Compared with the conservative planner the largest difference was one channel level out of 255. The highest mean over changed picture area was 0.001122 levels.

To repeat on macOS with the prepared development dependencies, run the Metal transfer suite in a new output folder. The new report includes one timing run. The full Metal replay also runs the ordering assertions without collecting timings.

```sh
./scripts/replay-metal target/clear-transfer --transfers-only
```
