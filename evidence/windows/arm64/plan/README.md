# Windows glass planning and backdrop transfers

On December 30, 2026 we ran the [D3D11 readback suite](../../../../crates/glassloom/tests/d3d11.rs) on Windows 11 26H2 ARM64 build 26300.10251 in UTM. The renderer now keeps the shared geometry plan across draws. It refreshes the pixels on every pass, even when the geometry stays put. The texture dimensions, mip grid, UV origin and draw order stay the same. Oversized corner radii and sheet edges use conservative sampling bounds.

## What changed on screen

Both [WARP](warp/tests.txt) and the [VirtIO adapter](virtio/tests.txt) passed. The WARP invocation ran 43 tests including the shared planner. The explicit adapter invocation ran six. Each compared 15 scenes against the same schedule copying the entire planned texture and against an independent full-window draw per lens. Reduced transfers were byte-exact against the first reference. Maximum channel error against the second was 1/255.

| Work per path | Previous | Current |
| --- | ---: | ---: |
| Source pixels copied, one render of each of 15 scenes | 12,456,840 | 3,879,044 |
| 1920 × 1080 with eight lenses | 1,658,880 | 337,920 |
| 959 × 719 with four overlapping lenses, forward order | 2,758,084 | 391,680 |

[WARP](warp/snapshots.json) and [VirtIO](virtio/snapshots.json) used the same rectangles. The 68.9% reduction measures requested source pixels. The recorded wall times include full-window upload and readback. Their control copies a full window per lens, so those times cannot isolate the transfer savings.

Each renderer also compared 48 changing frames at even and odd sizes against a separate, fully refreshed texture pool. The frames alternated clipping and opacity, switched mip depth and moved a lens through overlapping paint. Thin lenses exercised an oversized radius and a refracting sheet edge.

The [WARP](warp/sha256.json) and [VirtIO](virtio/sha256.json) digests matched all 40 PNGs per path from the same-day baseline at `da25c30a4`. That baseline and the candidate both differ from the December 28 archive on the six motion sheets per path. Static images still match. Fresh [WARP](warp/results.json) and [VirtIO](virtio/results.json) measurements passed the SwiftUI face, side, rim and motion limits across 2,021 positions each. One baseline VirtIO device creation failed with 0x887A0004. The isolated mip reuse retry passed. Both full candidate runs passed without that failure.

## CPU planning time

Median nanoseconds per call on ARM64, with Rust optimization level 3. Each run alternated which path ran first over twelve pairs of 4,096 calls. Movement alternates between two origins a quarter pixel apart. The planner recomputes single lenses directly. Groups reuse unchanged footprints. The measurements exclude presentation, shading, driver work and the host application's rendering loop.

| Lenses moving | [Fresh → retained](plan.json) | [Repeat](repeat.json) |
| --- | ---: | ---: |
| 0 of 1 | 234.5 → 20 | 230.5 → 20 |
| 1 of 1 | 234 → 20 | 230 → 20 |
| 0 of 8 | 425 → 52 | 425 → 51 |
| 1 of 8 | 432.5 → 168 | 427 → 169 |
| 8 of 8 | 428.5 → 285.5 | 425.5 → 290.5 |
| 0 of 24 | 1,100 → 141.5 | 1,106 → 140 |
| 1 of 24 | 1,116 → 702.5 | 1,099 → 681.5 |
| 24 of 24 | 1,116 → 1,038 | 1,074.5 → 1,016.5 |

[Optimization level 1](opt1.json) improved six of eight workloads. With all eight or all 24 lenses moving, cache maintenance cost more than rebuilding. The fully optimized measurements should not be applied to debug builds or interpreted as a frame-rate comparison with SwiftUI.

## Live windows and recovery

The [live probe](../../../../ports/windows/live-window.md) ran on each driver. All eleven [WARP](warp/desktop.json) and eleven [VirtIO](virtio/desktop.json) images and both frame reports matched the [previous live captures](../README.md#live-windows). The [recovery measurements](recovery.json) cover 300 presentations and 100 resize, restore and restart cycles on each path. All restored frames matched and neither path submitted during the idle checks. [WARP](warp/stress/report.json) stayed at 182 process handles. [VirtIO](virtio/stress/report.json) grew from 192 to 390. This repeats the [previous handle growth](../README.md#repeated-recovery) and remains unresolved. These tests do not measure physical GPU or touch latency.

## Reproduce

Run `python3 evidence/windows/arm64/plan/verify.py` from the repository root with NumPy and Pillow. It checks the saved metrics, digests against the retained images, historical texture schedules and recovery counters. Rebuild for a fresh pixel comparison using the [ARM64 instructions](../README.md#reproduce) with Rust 1.101.0, LLVM-MinGW UCRT 20261215, the locked probe and `CARGO_PROFILE_DEV_OPT_LEVEL=3`. Use level 1 for the lower optimization comparison and live window. Run the WARP and explicit adapter passes separately. Repeat `d3d11.exe --exact compare_plan_costs` with a separate `GLASSLOOM_WARP_OUTPUT` directory to record the second timing series.
