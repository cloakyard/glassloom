# Software Vulkan sampling precision

On December 28, 2026, the [offscreen WGSL replay](../../../scripts/check_wgsl.py) missed the moving button limit on Debian 13 ARM64 using Mesa 25.0.7-2+deb13u1 llvmpipe and LLVM 19.1.7. The replay compares 48 stripe positions with [recorded Linux windows](../../interaction/button/scroll/reflection/linux) at 2×. It requires a mean absolute RGB error below 1 out of 255 at **every** position. No live input was used.

| Worst error on the 96 pt button | Stock light | Stock dark | Reference light | Reference dark |
| --- | ---: | ---: | ---: | ---: |
| Wayland face | 1.076 | 1.226 | 0.526 | 0.729 |
| Wayland rim | — | — | 0.425 | 0.463 |
| X11 face | — | — | 0.526 | 0.729 |
| X11 rim | — | — | 0.425 | 0.463 |

Both stock runs stopped at the Wayland face assertion. Dashes mark checks they never reached. Both reference runs finished successfully. [Probe output and replay excerpts](results.txt)

## Isolating the sampler

The [probe](probe.py) runs the [Linux copy shader](../../../ports/linux/renderer/copy.wgsl) with linear filtering on a 512 × 1 opaque RGBA8 UNORM strip. Each output pixel samples halfway between adjacent input values one level apart. A 256 × 1 RGBA32F target preserves fractional results. The first four expected red values are 0.5, 0.5, 2.5 and 2.5 on a 0–255 scale.

With `GALLIVM_PERF` unset, the first four samples were 0, 0, 2 and 2. Mean signed error across the 256 pairs was −0.49999237. Disabling Mesa's optimized sampler with `GALLIVM_PERF=no_aos_sampling` recovered the expected fractions with a maximum absolute error of 0.00001514.

Only the [offscreen study image](../../../scripts/vulkan.Dockerfile) sets this variable. The replay uses the same shaders, mip reconstruction, masks, captures and limits in both runs. The stock driver discrepancy remains. This study measures software sampling precision and provides no hardware, live rendering or performance evidence.

## Repeat

Run from the repository root on ARM64. The image selects Vulkan with `WGPU_BACKEND_TYPE=Vulkan`. Check the Mesa version in the probe output because Debian packages can change between builds.

```sh
docker build -t glassloom-vulkan:precision - < scripts/vulkan.Dockerfile
run_study() {
    docker run --rm --network none -v "$PWD:/study:ro" glassloom-vulkan:precision "$@"
}

# Stock Mesa. Each replay below is expected to stop at the face assertion on the recorded driver.
run_study env -u GALLIVM_PERF python evidence/verification/vulkan-sampler/probe.py
run_study env -u GALLIVM_PERF python scripts/check_wgsl.py
run_study env -u GALLIVM_PERF python scripts/check_wgsl.py evidence/macos/dark

# Reference sampler configured by the Dockerfile.
run_study python evidence/verification/vulkan-sampler/probe.py
run_study python scripts/check_wgsl.py
run_study python scripts/check_wgsl.py evidence/macos/dark
```
