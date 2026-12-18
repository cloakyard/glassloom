# Filtering only the levels the glass samples

The [Vulkan probe](../../../ports/linux/examples/backdrop_regions.rs) draws eight 48 pt glass controls in one row on a 1920 × 1080 texture. Each pair uses the same textured backdrop, lens positions, shader, cache and direct render target. The row moves half a pixel per frame over a 12-frame cycle. The control projects the copy from level four every time, as in [the previous renderer](https://github.com/cloakyard/glassloom/blob/8353a523428e544a99e9b8ce9f803472b67d5600/ports/linux/renderer/liquid_glass.rs). The new path starts at the last level the shader can read.

The first four pairs compare full images and check that a lens changed the input. Each run then records 32 pairs per configuration, alternating which path goes first. Each pair in `paired_us` lists the old and new times in that order. `copied_and_filtered_pixels` gives the totals over the timed frames for each path, first base pixels copied and then lower-level pixels generated.

| Surface | Mean base pixels per frame | Mean lower-level pixels per frame | First median, ms | Repeat median, ms | Faster pairs across runs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Clear 1× | 340,848 → 181,804 | 113,122.875 → 0 | 47.00 → 13.08 | 85.56 → 22.20 | 62/64 |
| Clear 2× | 928,800 → 704,484 | 308,306.25 → 0 | 197.33 → 53.72 | 82.71 → 35.22 | 61/64 |
| Regular 1× | 112,560 → 65,648 | 37,344.125 → 21,540.75 | 28.72 → 34.57 | 70.78 → 60.79 | 35/64 |
| Regular 2× | 261,280 → 261,280 | 86,708.75 → 86,708.75 | 82.99 → 89.62 | 56.80 → 44.16 | 31/64 |

[First run](first.json) · [Repeat](repeat.json) · [Full-window pixel comparisons](regions.json) · [Timing and image summary](summary.json)

These are elapsed times on Mesa llvmpipe in a Linux cloud workspace, using a development build. They include encoding, submission and waiting for completion. Input upload, readback, the compositor and presentation are outside the timer. The long tails and the spread on the unchanged 2× Regular path show how much host scheduling can affect the times. Only Clear improved consistently. Repeat on physical devices before estimating a frame budget.

## Reproduce

Use a prepared Vulkan environment with the [Linux prerequisites](../../../docs/integration.md). Keep other graphics workloads idle during the paired runs.

```sh
./scripts/prepare-linux
cargo build --locked --manifest-path ports/linux/Cargo.toml --example backdrop_regions
mkdir -p target/mips
for name in first repeat
do
    ports/linux/target/debug/examples/backdrop_regions --mips > "target/mips/$name.json"
done
ports/linux/target/debug/examples/backdrop_regions > target/mips/regions.json
python3 scripts/verify-regions.py target/mips --direct --ordinary --finish --sampling --mips
```

The verifier checks both runs for complete pairs and matching work counts. Clear must generate zero lower-level pixels. Regular must reduce that work at 1× and preserve it at 2×. Timings are reported regardless of which path won. To validate the stored results, use the same verification command with `evidence/performance/mips` in place of `target/mips` and append `--check-recorded`.

The separate full-window sweep checks all 192 general comparisons and 207 ordinary and mixed comparisons, including fractional edges, high contrast, custom finishes, shadowed groups and changes in blur strength. Each path must match the reference in every channel. The [desktop planner tests](../../../patches/glass_region.rs) also cover mixed batches and a later draw that skips an overlapping lens.
