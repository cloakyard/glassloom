# Reusing Linux glass materials

[Revision 91ac8d9e](https://github.com/cloakyard/glassloom/commit/91ac8d9e15e9eb8dad5e7469d6a9f6087d0baf28) gives each glass draw its own aligned uniform range. A page holds up to 32 ranges. The [renderer](../../../ports/linux/renderer/liquid_glass.rs) caches the bindings with the target and replaces a binding when its pipeline changes. Before encoding the frame it uploads the span between the first and last changed ranges on each page. The draw still samples the scene at its original position in paint order.

## Results

The [Vulkan replay](../../../ports/linux/examples/backdrop_regions.rs) alternates fresh buffers and bindings with the retained ones. Both use the same filtering depth, target, pipeline and input pixels. Each test shows 24 lenses on a 433 × 197 striped texture. One thumb moves half a pixel every other frame. After four warmup frames, each run measures 32 pairs.

The first two runs overlapped release packaging. The two isolated runs started after the browser tests and Cargo jobs ended. Values are fresh → retained.

| Run | Material | Median encoding, ms | p95 encoding, ms |
| --- | --- | ---: | ---: |
| [first](first.json) | Regular | 39.79 → 28.59 | 159.54 → 402.96 |
| [repeat](repeat.json) | Regular | 34.04 → 23.76 | 65.87 → 48.38 |
| [first](first.json) | Frosted | 37.82 → 31.64 | 82.48 → 167.24 |
| [repeat](repeat.json) | Frosted | 35.50 → 26.82 | 251.14 → 160.97 |
| [isolated-1](isolated-1.json) | Regular | 26.84 → 20.33 | 95.09 → 31.36 |
| [isolated-2](isolated-2.json) | Regular | 25.91 → 19.38 | 52.11 → 30.22 |
| [isolated-1](isolated-1.json) | Frosted | 38.80 → 34.01 | 291.87 → 52.99 |
| [isolated-2](isolated-2.json) | Frosted | 29.88 → 22.50 | 47.12 → 43.63 |

In the isolated runs, encoding took less time in 54 of 64 Regular pairs and 51 of 64 Frosted pairs. The first run had worse p95 times for both materials despite lower medians. With only 32 pairs, the second slowest sample determines p95. The large swings warrant a physical GPU replay.

On the retained path, all 24 lenses kept the same buffer and bindings throughout the timed frames. A stationary frame uploaded zero material bytes. Moving the thumb uploaded 112 bytes. The previous path created 24 buffers and 24 bind groups each frame.

Four further frames grow the scene to 34 lenses, reverse their order, shrink to three and change the first lens to inactive. Every frame is compared with a fresh draw. All 320 pairs across both materials and four runs matched byte for byte. The [full-window sweep](regions.json) also matched across 192 general and 207 ordinary and mixed cases, including the intermediate and direct targets.

[Encoding and image comparison summary](summary.json)

Each pair in `paired_encode_us` records fresh then retained encoding in microseconds, alternating which runs first. The timer starts before creating the command encoder and stops after finishing it. It includes material preparation. It excludes submission, GPU completion, input upload, readback and presentation. These are development builds on Mesa llvmpipe in a shared cloud workspace with four software raster threads. Host scheduling and concurrent packaging can affect the timings. Use a physical GPU and a live window to measure frame latency.

## Reproduce

Start with the [Linux prerequisites](../../../docs/integration.md#start-a-standalone-app) and a Vulkan adapter.

```sh
./scripts/prepare-linux
cargo build --locked --manifest-path ports/linux/Cargo.toml --example backdrop_regions
mkdir -p target/materials
probe=ports/linux/target/debug/examples/backdrop_regions
for name in first repeat
do
    "$probe" --materials > "target/materials/$name.json"
done
"$probe" > target/materials/regions.json
python3 scripts/verify-regions.py target/materials --direct --ordinary --finish --sampling --materials
```

For a separate repeat after other work finishes, save two additional `--materials` runs as `isolated-1.json` and `isolated-2.json` in the same directory and rerun the verifier. To check the committed results without a GPU, use this command.

```sh
python3 scripts/verify-regions.py evidence/performance/materials --direct --ordinary --finish --sampling --materials --check-recorded
```
