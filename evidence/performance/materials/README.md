# Reusing Linux glass materials

[Revision 91ac8d9e](https://github.com/cloakyard/glassloom/commit/91ac8d9e15e9eb8dad5e7469d6a9f6087d0baf28) gives each glass draw its own aligned uniform range. A page holds up to 32 ranges. The [renderer](../../../ports/linux/renderer/liquid_glass.rs) caches the bindings with the target and replaces a binding when its pipeline changes. Before encoding the frame it uploads the span between the first and last changed ranges on each page. The draw still samples the scene at its original position in paint order.

## Results

The [Vulkan replay](../../../ports/linux/examples/backdrop_regions.rs) alternates fresh buffers and bindings with the retained ones. Both use the same filtering depth, target, pipeline and input pixels. Each test shows 24 lenses on a 433 × 197 striped texture. One thumb moves half a pixel every other frame. After four warmup frames, each run measures 32 pairs.

| Material | First median, ms | Repeat median, ms | Pairs with shorter encoding |
| --- | ---: | ---: | ---: |
| Regular | 39.79 → 28.59 | 34.04 → 23.76 | 50/64 |
| Frosted | 37.82 → 31.64 | 35.50 → 26.82 | 43/64 |

On the retained path, all 24 lenses kept the same buffer and bindings throughout the timed frames. A stationary frame uploaded zero material bytes. Moving the thumb uploaded 112 bytes. The previous path created 24 buffers and 24 bind groups each frame.

Four further frames grow the scene to 34 lenses, reverse their order, shrink to three and change the first lens to inactive. Every frame is compared with a fresh draw. All 160 pairs across both materials and runs matched byte for byte. The [full-window sweep](regions.json) also matched across 192 general and 207 ordinary and mixed cases, including the intermediate and direct targets.

[First run](first.json) · [Repeat](repeat.json) · [Summary](summary.json)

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

To check the committed results without a GPU, use this command.

```sh
python3 scripts/verify-regions.py evidence/performance/materials --direct --ordinary --finish --sampling --materials --check-recorded
```
