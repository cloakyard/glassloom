# Liquid Glass in GPUI

Historical runs are available [on demand](integration.md#recheck-the-archived-comparisons). Restore the listed inputs before running examples that read from `evidence/`.

A native Rust app can refract **live GPUI content** on macOS. This feasibility probe draws paths, text and narrow survey lines under a stationary glass capsule. The diagonal orange track makes the displacement measurable. The window can switch between the custom Metal material, Apple's SwiftUI glass and an AppKit reference without changing the scene underneath.

![Crops of the same survey chart rendered by GPUI and native SwiftUI](https://raw.githubusercontent.com/cloakyard/glassloom/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/comparison.png)

## Try the probe

On the Mac used for the study, run `./target/debug/glassloom-probe` from the repository root. Select **Glassloom**, **SwiftUI** or **AppKit**. Switch between **Clear** and **Regular**, then use **Shift contours** to move the chart underneath each material. **Zero bend** keeps the GPUI finish and turns off its refraction.

For a fresh build, use Rust with Cargo, Xcode with the macOS 26 or newer SDK, and a logged-in graphical macOS session for the native comparison. The `prepare` script downloads the checksum-pinned GPUI 0.2.2 crate and applies the [Metal renderer patch](../patches/gpui-0.2.2-metal-glass.patch) and its [continuous-strength extension](../patches/gpui-0.2.2-glass-strength.patch). The executable compiles GPUI's Metal shader source at runtime. The native references require macOS 26 or later.

```sh
./scripts/prepare
cargo run --locked
```

### Build the calibration workbench

From the repository root, use the command for the host platform. The [workbench](https://github.com/cloakyard/glassloom/blob/dev/crates/glassloom/examples/calibration.rs) reads the original [macOS captures](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos) from this checkout.

```sh
# macOS
./scripts/prepare
cargo run --locked -p glassloom --example calibration

# Linux
./scripts/prepare-linux
cargo run --locked --manifest-path ports/linux/Cargo.toml --example calibration

# Windows after preparing the desktop renderer
cargo run --locked -p glassloom --features windows-glass --example calibration
```

## Feasibility test

The [Rust scene](../src/main.rs) lays out a 248 × 76 pt capsule. At its paint position the renderer ends the current Metal render pass, copies the app's color target into a reusable private texture, generates mip levels, and resumes drawing with the previous color attachment contents. The fragment shader computes distance to the rounded edge and samples along its inward normal. The displacement decays toward the center. A weighted filter, color treatment and a directional rim complete the material. GPUI paints the foreground label afterwards. Window capture is used only for measurement.

The [SwiftUI reference](../reference/SwiftUIGlass.swift) hosts a real SwiftUI text view with the system glass modifier. The [AppKit reference](../reference/appkit.m) uses an `NSGlassEffectView` with a label in its `contentView`. Both occupy the same window coordinates and see the same GPUI layers. Keeping the window key during capture matters for the system appearance. The stored images include the title bar so that state can be checked.

On December 6, 2026, the probe captured 59 frames in each appearance on an Apple M2 Max (38 GPU cores), macOS 27.2.1 build 26B131, Xcode 27.2 and Rust 1.100.1. The table uses the key window at 2× in Aqua, with increased contrast and reduced transparency off. The tonal steps fixture places dark, neutral, light and colored bands under the same geometry. [Capture conditions](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/conditions.json)

| Comparison with native SwiftUI | Original chart | Shifted chart | Tonal steps |
| --- | ---: | ---: | ---: |
| Clear material, mean RGB error out of 255 | 5.00 | 5.30 | 1.05 |
| Regular material, mean RGB error out of 255 | 6.10 | 5.98 | 4.09 |
| Clear glass, median line-position error | 0.51 pt | 0.96 pt | — |
| Clear glass, outer 2 pt rim RGB error | 16.37 | 15.44 | 7.99 |
| Regular glass, outer 2 pt rim RGB error | 17.61 | 18.45 | 16.85 |

RGB error is the mean absolute difference across the three captured 8-bit channels. The material sample excludes the foreground label and outer 2 pt rim. The geometry measure compares the orange line's horizontal center on 22 rows, 2–12 pt inside the top and bottom edges. It measures a single feature in a single shape. Native regular glass retains a sharp refracted contribution over a wide frosted contribution. Blurring the whole capsule originally produced a 39.3/255 interior error on the original chart. The two-layer treatment brings that to 6.1. The largest remaining error in this comparison is the Regular rim on the shifted chart.

With equal frost and tint, enabling refraction changed 55.2% of the sampled rim pixels by more than eight channel levels and 0.00% of exterior pixels at that threshold. Shifting the scene changed 73.8% of the sampled glass interior. The static foreground label retained 96.7% of its sampled dark pixels within eight levels. [Image checks](../scripts/verify.py)

Across three runs per mode, with 20 warm-up buffers discarded and 120 samples per run, the median of the run medians was **0.641 ms bare and 0.762 ms with one clear capsule**. Glass run p95 values ranged from 0.893 to 1.129 ms. The content area was 700 × 364 pt at 2×.

The GPU benchmark alternates the two chart positions on consecutive refreshes. It measures the complete GPUI Metal command buffer with GPU start and end timestamps. It excludes CPU layout, input latency, presentation and Apple's compositor work. The baseline includes the patched renderer's readable drawable setting. The full-drawable copy per element makes multi-control scaling an open question. [Recorded timings](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/gpu-timings.txt)

### Clear rim calibration

Over dark gray (`#303030`), GPUI used to clip both rows at the top center of the capsule to white. SwiftUI’s red channel measured 208 and 152 there. The revised shader measures 202 and 153. It adjusts neutral colors, draws a narrow reflection that preserves the underlying hue, then softens the halo and moves the highlight inward around the shoulders. Refraction geometry stays the same.

We tuned the response on the original chart, a grayscale ramp and three gray plates. We reserved the shifted chart, teal and tonal steps for validation. The table reports mean absolute RGB error out of 255 over the outer two points. The two appearances agree to the precision shown.

| Backdrop | Previous GPUI | Current GPUI |
| --- | ---: | ---: |
| Shifted chart, held out | 22.17 | 15.44 |
| Teal, held out | 17.61 | 6.56 |
| Tonal steps, held out | 31.10 | 7.99 |
| Original chart | 22.44 | 16.37 |
| Grayscale ramp | 21.80 | 4.99 |
| Dark gray | 50.11 | 7.89 |
| Mid gray | 8.41 | 4.75 |
| Light gray | 6.77 | 1.30 |

Each revision ran through 59 frames in Aqua and 59 in Dark Aqua. The native references differed by at most two levels per channel between runs. The rim and interior improved on all eight backgrounds in both appearances. All 30 GPUI control crops spanning Regular through Frosted stayed pixel-identical. The tables elsewhere on this page use fresh native references for those materials.

The adjustment applies to active standard-contrast surfaces and fades out at Regular. Buttons, groups, minifying controls and inactive windows keep their separate treatments. The replay covers still capsules. The Windows shader ran offscreen on the Mac. A live Direct3D comparison and moving backdrops remain open.

To repeat the experiment, follow the [two-revision capture instructions](integration.md#check-clear-reflections). To regrade the [paired crops](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/clear-rim) offline, run `python3 scripts/verify-clear-rim.py evidence/macos/clear-rim --check-recorded`. [Results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/clear-rim/results.json) · [Metal change](../patches/gpui-0.2.2-glass-clear-rim.patch) · [Grader](../scripts/verify-clear-rim.py)

### Clear capsule refraction

On `dev`, the edge of a Clear capsule samples slightly farther into the backdrop. The correction tapers toward the face and fades out at Regular. The highlight starts to turn inward just before the rounded end. Both adjustments reuse the existing backdrop samples.

The table compares the outer 2 pt of a 248 × 76 pt capsule against SwiftUI at standard contrast. Values are mean absolute RGB differences out of 255. [WebGPU before](https://github.com/cloakyard/glassloom/blob/dfd3c06e0157a2d38e1d1d2600ef5fb1098d169d/evidence/web/glass/results.json), [WebGPU after](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/glass/results.json) and [WebGL 2 after](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/webgl/results.json) use Chromium with SwiftShader at 2×. Both renderers and appearances agree to the precision shown.

| Backdrop | Before | After |
| --- | ---: | ---: |
| Original chart | 16.202 | 5.889 |
| Shifted chart, held out | 15.334 | 6.298 |
| Tonal steps, held out | 8.000 | 2.988 |

The grader also checks the position of the orange stripe across 22 rows, 2–12 pt inside the top and bottom edges. On the shifted chart the median absolute displacement fell from 0.974 to 0.037 pt. Each chart must stay below 0.25 pt. These checks cover still images.

Very light backgrounds remain a tradeoff. Against the [light gray SwiftUI capture](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/clear-rim/light/e0e0e0-swiftui.png), WebGPU's mean rim error rose from 1.304 to 1.356. The largest error at the shoulders fell from 31 to 20. The straight edge stayed unchanged.

Run `python3 scripts/check_wgsl.py --clear-capsules` to compare the full and streamlined Linux shaders with SwiftUI. Add `--hlsl` to replay the translated Windows shader on the same adapter. Pass `reference/fixtures/macos/dark` for dark appearance.

### Regular capsule shoulders

On `dev`, the bright line on a horizontal Regular capsule turns inward where the straight edge meets each rounded end. The inset grows smoothly between 40 and 76 pt in height if the straight edge is long enough. Shorter capsules keep the line near the edge, with a softer highlight in dark mode. Along the outer 2 pt, the blur samples color closer to the edge while fine detail follows the refracted ray. They meet again at the interior. This uses the same nine blur samples and leaves Clear and Frosted unchanged.

These are mean absolute RGB differences from SwiftUI out of 255 in the outer 2 pt of a 248 × 76 pt capsule. Chromium used SwiftShader at 2× and standard contrast. [WebGPU before](https://github.com/cloakyard/glassloom/blob/f73425810385d3e14c0c648ad4855b83e061f2f9/evidence/web/glass/results.json) · [WebGPU after](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/glass/results.json) · [WebGL 2](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/webgl/results.json)

| Backdrop | Light before | Light after | Dark before | Dark after |
| --- | ---: | ---: | ---: | ---: |
| Original chart | 9.265 | 7.983 | 8.687 | 6.812 |
| Shifted chart | 9.620 | 8.633 | 9.735 | 7.582 |
| Tonal steps | 6.933 | 6.041 | 7.792 | 6.625 |

The latest adjustment retains more local color on the light rim and softens the dark highlight as it turns. Within 19 pt horizontally of each join, error fell on all six scenes per renderer. On the shifted chart, WebGPU shoulder error fell from 12.298 to 11.619 in light mode and 9.041 to 8.874 in dark mode. All three backdrops informed the adjustment.

Against the [previous build](https://github.com/cloakyard/glassloom/tree/c5f1c437/evidence/web), the full light rim on the original chart rose by 0.001 on WebGPU and 0.004 on WebGL 2. The other five rim scores fell on both. All Regular interiors and every Clear and Increase Contrast crop matched the earlier pixels exactly. The new captures used Chromium 161 on Debian 13. The [shared check](../scripts/fixture.py) requires light Regular shoulder error below 12.2/255 on both contour charts.

For 112 × 40 pt capsules, the replay reconstructs the bare bands from exposed rows and columns of the [SwiftUI scroll recordings](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/regular-rim/mac). Across 16 positions, mean rim error on software Vulkan fell from 12.59 to 11.25 at 1× and 12.98 to 11.31 at 2×. The 1× reference averages each block of four native pixels. The [per-position limits](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/regular-rim/replay-rim.json) store the two scores in that order, with a tolerance below one RGB level. These comparisons measure still frames at registered offsets. Live scrolling on hardware remains open.

The [128 × 64 pt capsule](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/shapes/light/swiftui/wide.png) has a shorter straight edge. On a flat teal background at 1×, software Vulkan rim error fell from 11.04 to 8.66 in light mode and 7.68 to 7.07 in dark mode. The grader checks the circular capsule against its own SwiftUI tile and separately compares its silhouette with the default shape.

The shifted chart also runs at 1×, 1.25× and 1.5× against a resampled 2× SwiftUI crop. At 1.25× the capsule is 95 pixels tall and its bottom edge crosses pixel centers. Metal clipped the last row before the shader could apply partial coverage. Rounding the draw bounds outward while keeping the lens and clip fixed reduced light rim error from [14.191](https://github.com/cloakyard/glassloom/actions/runs/50578954386/job/156067558942) to [10.283](https://github.com/cloakyard/glassloom/actions/runs/50579481694/job/156069202579).

Run `python3 scripts/check_wgsl.py --regular-capsules` for all three sizes. Add `reference/fixtures/macos/dark` for dark appearance or `--hlsl` for the Windows shader on the same adapter. The [Metal replay](../scripts/metal-replay.py) runs the same checks on macOS.

### Clear and Regular with Increase Contrast

On `dev`, wide horizontal capsules with circular ends move the highlight and edge coverage together through each turn. Clear preserves more color in the face and bends the edge ray farther. Regular uses a softer highlight in dark mode. The correction fades out on short straight edges and small controls. It adds no texture samples.

Chromium rendered a 248 × 76 pt capsule at 2× on SwiftShader. The table shows mean absolute RGB error against SwiftUI in the outer 2 pt, out of 255. [WebGPU before](https://github.com/cloakyard/glassloom/blob/1ddfd54e0e8a5dddc70d0d320c89fab660435a04/evidence/web/glass/results.json) · [WebGPU after](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/glass/results.json) · [WebGL 2](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/webgl/results.json)

| Backdrop | Clear, either appearance | Regular, light | Regular, dark |
| --- | ---: | ---: | ---: |
| Original chart | 10.315 → 2.868 | 10.288 → 4.938 | 6.354 → 5.557 |
| Shifted chart | 9.935 → 3.160 | 10.225 → 5.102 | 6.909 → 5.999 |
| Tonal steps | 8.194 → 2.232 | 9.617 → 4.327 | 6.148 → 4.739 |

All 12 rims improved on each renderer. On the shifted chart, Clear’s median stripe displacement fell from 0.992 to 0.229 pt. On WebGPU the largest Clear interior error fell from 3.634 to 1.645/255. Dark Regular’s interior error rose by at most 0.004/255. The [live Linux study](#linux-desktop-contrast) also checks focus changes and both corner shapes.

Run `python3 scripts/check_wgsl.py reference/fixtures/macos/contrast/increased/light --clear-capsules`. Substitute `dark` for `light` or `--regular-capsules` for `--clear-capsules`. Add `--hlsl` for the translated Windows shader. These checks use recorded SwiftUI frames. The [Metal replay](https://github.com/cloakyard/glassloom/actions/runs/50572549353) measured 3.161/255 on the shifted Clear rim and 0.229 pt median displacement. Live motion on physical GPUs remains open.

### Cross-platform capsule audit

How close is Regular glass to SwiftUI? The table compares the same shifted chart under a 248 × 76 pt capsule. Each number is the mean absolute RGB error out of 255 in that region. The [SwiftUI reference](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/conditions.json) used a key window at rest, macOS 27.2.1, 2×, standard contrast and no pointer or touch input.

Each pair lists **light / dark**. Shoulders are the parts of the rim where the straight edges meet the rounded ends.

| Replay | Interior | Rim | Shoulders |
| --- | ---: | ---: | ---: |
| [Metal on macOS 26.7.3](https://github.com/cloakyard/glassloom/actions/runs/50986354565/job/157406167235), Apple Paravirtual | 5.397 / 5.351 | 8.624 / 7.595 | 11.604 / 8.881 |
| Linux WGSL on llvmpipe | 5.658 / 5.436 | 8.688 / 7.739 | 11.859 / 8.726 |
| [Windows D3D11 on WARP](https://github.com/cloakyard/glassloom/actions/runs/50986354522/job/157406167599) | 5.311 / 5.371 | 8.556 / 7.626 | 11.259 / 8.532 |
| Windows HLSL translated to Vulkan on llvmpipe | 5.658 / 5.436 | 8.688 / 7.739 | 11.859 / 8.726 |
| [WebGPU](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/glass/results.json) on SwiftShader | 5.392 / 5.352 | 8.633 / 7.582 | 11.619 / 8.874 |
| [WebGL 2](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/webgl/results.json) on SwiftShader | 5.388 / 5.344 | 8.632 / 7.581 | 11.616 / 8.869 |

The light rim scores span 0.132/255. Every renderer still differs most from SwiftUI at the light shoulder. The software runs used Windows Server 2022 with WARP or Debian 13 with llvmpipe (LLVM 19.1.7) or Chromium 161 on SwiftShader. Physical GPUs and moving content on iOS 27 and iPadOS 27 still need matched captures.

**Agreement with WebGPU.** The [shared replay](../scripts/glass_replay.py) locates the lens in SwiftUI before comparing each desktop draw with the same 24 reviewed WebGPU crops. It covers Clear and Regular, both appearances, both contrast settings and three charts. The largest interior difference was 0.117/255 for Metal, 1.875 for D3D11 WARP and 2.188 for both Linux shader variants and the HLSL translation on Vulkan. Each comparison also has to pass the separate SwiftUI limits.

The [browser archive](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/glass/results.json) flags a 7.601/255 difference from an older Metal capture on dark Regular tonal steps with Increase Contrast. The current Metal draw differs from WebGPU by 0.008/255 in that region. Against SwiftUI, WebGPU scores 0.989 and Metal 0.992.

On Linux run `python3 scripts/check_wgsl.py --web-capsules` and repeat with `--hlsl` for the translated shader. Use the [Windows instructions](integration.md#reproduce-the-windows-renderer-tests) for native D3D11. To capture the browser side, run `python3 scripts/verify-web-glass.py --capture` with and without `--webgl`.

### Repeat the comparison

```sh
./scripts/compare-native
python3 scripts/measure.py target/debug/glassloom-probe
```

The comparison script builds the app, captures both SwiftUI styles and writes labeled crops to a fresh directory under `target/`. It checks geometry, material color and the outer rim separately. Standard-Aqua regression budgets appear in the verifier. To use the prebuilt executable, pass `./target/debug/glassloom-probe` as the script's argument. The image checks require NumPy and Pillow 10.1 or newer in the chosen Python interpreter (set `PYTHON` if needed). The timing script uses the Python standard library. To inspect the checked-in run, pass `evidence/macos` to the image checker. The material and the backdrop change independently in the captures. An identical zero-displacement pass isolates refraction from blur, tint and the label. The shifted chart supplies a second position for each comparison. [Reference captures](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos)

## Metal frame times

The [release probe](../src/frame_study.rs) moved one photograph a point per update under 1, 8 or 24 stationary 48 pt buttons. Opaque faces kept the same foreground controls. Individual Regular surfaces each sampled a backdrop. Shared rows used one horizontal group per eight buttons with 8 pt gaps and 32 pt spacing. Sharing changes the joins and the cost of sampling. It is appropriate when the buttons form a single toolbar.

### December 31 presentation verification

On macOS 27.3.1 (26C91), M2 Max, the built-in 3456 × 2234 display at 2×, both VMs stopped, we replayed 32 standard triple-buffered windows with scripted photo updates. The 3840 × 2160 drawable extends past the physical display. Test 1, 8 and 24 controls at both sizes with the release build.

```sh
out=$(mktemp -d target/presentation.XXXXXX)
cargo build --locked --release -p glassloom-probe --features presentation-trace --target-dir "$out/rust"
python3 scripts/frame_study.py "$out/frames" --capture "$out/rust/release/glassloom-probe" --require-budget
python3 scripts/metal_deadlines.py matrix "$out/frames" --windows
```

The budget check failed in all 32 windows. After 24 warm-up updates per window, all 3,840 measured positions were presented with zero missing callbacks and zero idle submissions. Eight warm-up positions did not reach the display.

| Requested rate | Window p95 to screen | Highest window GPU p95 | Updates where the wait after GPU completion alone exceeded the budget |
| --- | ---: | ---: | ---: |
| 60 Hz | 20.189–29.093 ms | 1.620 ms | 1,850 of 1,920 |
| 120 Hz | 27.538–48.082 ms | 1.772 ms | 1,920 of 1,920 |

None of the 3,840 GPU executions took a full interval. Even with execution time subtracted, every update exceeded its budget. Investigate scheduling and display delivery before changing the shader to address this delay.

### December 29 focus and presentation

The [focus comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/focus/README.md) separates the cost of processing app updates from the time it takes to present a frame. With 1,000 live handles and 16 deferred callbacks, a release build spent 10.07 µs per update before the change and 0.32 µs after it. Releasing 24 handles together was slightly slower in small apps.

The paired 24-button studies reversed launch order and kept the same backdrop work per draw. At 4K and a requested 120 Hz, the new build's median window p95 was 38.978 ms. The median wait between GPU completion and presentation was 29.660 ms. The faster CPU path did not resolve the delay. The [two capture sets](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/focus/README.md#presentation-with-24-buttons) also show why a single launch in each order can give opposite conclusions.

### December 27 performance audit

The [32 standard runs](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/27.3.1/results.json) used an Apple M2 Max on macOS 27.3.1 build 26C91, Metal driver 363.5.5, synchronized triple buffering and the built-in 3456 × 2234 display at 2×. The entire 4K drawable rendered, with its sides extending beyond the display. Each run discarded 24 warm-up updates, measured 120 and checked the last second of a 1.5 s pause. The scripted photo updates exclude physical input latency.

| 24 buttons | Requested | Independent GPU p95 | Shared GPU p95 | Independent time to screen p95 | Shared time to screen p95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1080p | 60 Hz | 1.822 ms | 1.554 ms | 29.097 ms | 29.121 ms |
| 1080p | 120 Hz | 2.243 ms | 1.594 ms | 40.328 ms | 47.421 ms |
| 4K | 60 Hz | 2.285 ms | 1.939 ms | 29.099 ms | 29.104 ms |
| 4K | 120 Hz | 2.668 ms | 2.151 ms | 40.366 ms | 37.440 ms |

All 3,840 distinct updates reached the display across 3,927 submissions. No callback was missing and no idle work was submitted. All 32 cases exceeded the one-refresh p95 target, including opaque controls. At 60 Hz the p95 range was 27.477–39.798 ms against 16.67 ms. At 120 Hz it was 37.440–48.786 ms against 8.33 ms. There were 189 and 48 estimated missed intervals respectively. These estimates count late gaps on a variable-refresh display, even when a later update catches up.

For the [independent 4K run at 120 Hz](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/27.3.1/3840-24-independent-120.json), the median drawable wait was 6.932 ms and median GPU execution took 2.360 ms. Another 28.601 ms elapsed between GPU completion and the first reported presentation. The same last interval was 29.170 ms for shared rows and 30.131 ms for opaque buttons. These medians come from the first presented drawable of each update. The longest stage was after GPU execution in all three cases. Each configuration ran once, so small differences between layouts need repeat trials.

#### Core Animation display-link comparison

In [48 matched runs](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/display-links/README.md) the current GPUI clock delivered all 1,920 measured updates. The median of window p95s was 35.559 ms at 60 Hz and 38.895 ms at 120 Hz. The corresponding waits from GPU completion to display were 28.205 and 30.184 ms. The experimental driver used the exact drawable supplied by Core Animation for every measured submission. Neither latency preference shortened p95 time to screen in any matched case. It produced more regular gaps at 60 Hz, at the cost of more time in the queue. Keep the current clock and check the wait between GPU completion and presentation under interactive load.

[Reusing the display link during AppKit transactions](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/layer-reuse/README.md) avoided 144 replacements per window. None of the 480 measured transaction draws in that configuration reported positive presentation times. At 60 Hz, the existing restart policy also lost 22 scenes in each order. At 120 Hz it delivered every measured scene. An accepted redraw hint does not prove that the new image appeared. Keep the stop and restart in applications.

A [separate queued presentation trial](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/layer-reuse/queued/README.md) allowed each of the 480 measured wheel updates to reach the display without restarting a link. The catch was cadence. The two 120 Hz trials produced updates at 59.5 and 60 Hz. Both had a p95 just above 57 ms from local wheel enqueue to first display. This experiment avoided transaction presentation while changing scheduling, so its timing cannot be attributed to reuse alone.

#### Waiting for presentation confirmation

Keep presentation confirmation opt-in. It reduced p95 time to screen in **14 of 32 cases in both launch orders**. Its p95 drawable wait fell in both orders for 20 cases. The table gives the median of the 16 case-level p95 delays at each rate, always comparing standard with confirmed.

| Suite order | Rate | Standard | Confirmed |
| --- | ---: | ---: | ---: |
| [Standard first](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/27.3.1-confirmed/comparison.json) | 60 Hz | 32.447 ms | 27.718 ms |
| Standard first | 120 Hz | 40.616 ms | 29.077 ms |
| [Confirmed first](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/27.3.1-reverse/confirmed/comparison.json) | 60 Hz | 29.104 ms | 27.642 ms |
| Confirmed first | 120 Hz | 46.417 ms | 40.527 ms |

With standard first, confirmation reduced p95 latency in 22 cases, increased it in nine and left one unchanged. In the opposite order, [standard](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/27.3.1-reverse/standard/results.json) had 240 estimated missed intervals at 60 Hz and 54 at 120 Hz. [Confirmed](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/27.3.1-reverse/confirmed/results.json) had 229 and 77 respectively. The full suites ran separately. Background activity and display timing may differ across runs.

All 15,360 measured updates across both orders reached the screen, with no missing callbacks or idle submissions. All 128 runs exceeded the one-refresh p95 target.

#### Wheel motion under sustained input

A [24-run AppKit study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/wheel/README.md) tested whether waiting one animation tick before redrawing an unconfirmed scene could save work. With a 60 Hz stream the candidate reduced repeated submissions from 732 to 15 across six matched pairs, but introduced 60 late gaps in 714 intervals between distinct images. Five pairs went from 16.67 ms to 25 ms at p95. At 120 Hz both builds repeated 19 times. We kept the current scheduler.

All 2,880 measured updates arrived in order. Timing started before creating each synthetic event and ended at its first presentation. The median of the six per-run p95 delays remained around 37.4 ms in each group. The test excludes physical input latency. A steady average rate can hide uneven motion.

#### Resizing the window by one point

At 1918 × 1078, the blur needs a full-size texture to keep its samples aligned. The first optimization still copied that whole texture. Treating every copied pixel as a possible read serialized 24 independent Regular lenses. The [planner](../patches/glass_region.rs) now bounds inward rays using the actual texel pitch after each mip dimension rounds down. It still checks earlier writes against reads in both directions. Neighboring and overlapping lenses keep their paint order.

The [paired study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/resize/results.json) used the same frame probe and an unchanged 1920 × 1080 control. The baseline was `f4aaa235f` with the intermediate width support from `e11186388`. The comparison also included the deferred path allocation change and the new planner. Both used standard pacing. At the smaller size each submission copied **16,540,832 pixels in eight passes**, down from 49,622,496 in 24. The 1080p control stayed at 1,658,880 pixels in eight passes.

| Requested and launch order | GPU p95 before → after | Time to screen p95 before → after |
| --- | ---: | ---: |
| 60 Hz, original first | 5.717 → 2.486 ms | 29.139 → 27.495 ms |
| 60 Hz, revised first | 5.364 → 2.459 ms | 39.692 → 40.312 ms |
| 120 Hz, original first | 5.713 → 2.577 ms | 40.317 → 40.488 ms |
| 120 Hz, revised first | 5.732 → 2.558 ms | 40.405 → 40.464 ms |

The GPU savings repeated in both orders. Presentation delay showed no consistent improvement. At 1080p the four GPU p95 values increased by 0.005–0.108 ms, with unchanged copy counts. All 1,920 paired updates were presented, with zero idle submissions. The [12 offscreen checks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/resize/replay.json) matched ordered full copies exactly in RGB, including reversed layers, a crossing lens, clipped grids and moving stripes. The common planner also serves D3D11. This run only exercised Metal.

#### Moving circles over a moving backdrop

In [16 Metal runs](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/travel/README.md) on an M2 Max, 24 independent Regular circles moved one device pixel per step over a photo moving two pixels the other way. The planner bounds reads at each circle’s sampled mip depth and checks whether a later circle needs pixels written by an earlier one. This cut backdrop copies from 694 to 449 across 120 changes. All [156 ordered offscreen comparisons](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/travel/offscreen/circles.json) matched byte for byte at identical texture coordinates.

| Drawable | Median GPU total over 120 steps | Median enqueue-to-screen p95 |
| --- | ---: | ---: |
| 1920 × 1080 | 151.23 → 111.69 ms | 36.61 → 38.79 ms |
| 3840 × 2160 | 176.66 → 135.82 ms | 33.03 → 29.09 ms |

Each median covers four launches per build and size, with both launch orders at 60 and 120 Hz. GPU time counts only the first displayed drawable for each update. All 1,920 measured updates appeared in order. The 1080p delay regressed in both 120 Hz orders and the 4K direction varied by order. Estimated missed refresh slots increased from 81 to 96 across the two sizes. No launch met the end-to-end target. The 4K drawable extended beyond the built-in display.

#### Planning small movements

[The new CPU comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/plan/motion/README.md) separates the cost of deciding which pixels to copy from the cost of rendering them. With 24 lenses moving by a quarter pixel, the previous cache took longer than building the graph afresh. Comparing the resolved geometry first saved 21.2% and 22.6% against fresh planning on M2 Max. With whole-pixel movement the revised cache was within 3% of fresh planning. The renderer continues to sample the moving photo on every frame.

Across [32 Metal windows](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/plan/motion/README.md#metal-validation), the 120 Hz median enqueue-to-presentation p95 rose from 40.49 to 44.96 ms and then fell from 44.14 to 42.40 ms on a repeat. The delay after GPU completion alone exceeded a refresh period. All 3,840 measured updates appeared in order. The input was scripted AppKit wheel events on macOS 27.3.1. The 4K drawable extended past the panel.

In a separate [launch-spacing study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/launch-spacing/README.md), delaying the next process by 1.5 seconds left median time to the first visible change nearly unchanged at 24.74 ms versus 24.69 ms. One immediate relaunch skipped the first position and displayed the second. This small sample leaves the cause unresolved.

#### Presentation after a pause

In [32 fixed-depth windows](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/queue-timing/README.md), GPU execution p95 stayed below 2 ms at the median. At 120 Hz the median p95 from GPU completion to presentation was 28.73 ms with three drawables and 22.71 ms with two. The first movement after a pause appeared in all 16 three-drawable windows. Two drawables missed one movement even though the GPU completed it before the next input. [Inspect the skipped position](agent-inspection.md#trace-a-metal-presentation) to see the separate submission and callback clocks.

#### Sharing a snapshot across independent circles

The [updated Metal planner](../patches/glass_region.rs) uses the radius of the refracted image when it checks for dependencies between Regular circular lenses. In the stationary study it checked both directions of overlap and preserved paint order for dependent draws. It can join adjacent independent rows without increasing the union’s texture or transfer cost. Separate transfer bounds also trim unused pixels on aligned mip grids.

In [32 paired launches](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/circles/README.md) on the M2 Max, a grid of 24 circles went from eight copies to one at 1080p and 4K. The median of four run-level GPU p95 measurements fell from 1.808 to 0.647 ms at 1080p and from 2.125 to 1.328 ms at 4K. Shared rows kept three passes. Their 4K GPU median rose from 1.905 to 1.949 ms. None of the windows met the end-to-end latency target.

#### Copying only the pixels a lens can read

On macOS 27.3.1 (26C91), an M2 Max [offscreen replay](integration.md#measure-metal-backdrop-transfers) checked uniform Regular circles. The planner bounds both refraction and the outward reflection without changing texture coordinates, mip levels or paint order. Mixed diameters, shadows, contrast, inactive states and intermediate strengths retain their original bounds.

At 2×, three rows of eight circles at 1920 × 1080 copied 1,165,824 pixels instead of 1,492,992 in the same three passes. The [group comparison](../scripts/metal_clear_groups.py) records this as `regular-1080p` in `clear-groups.json`. All 323 group cases matched a fresh sequential render, including runs with a saturated color left in the previous texture. The wider replay passed 41 margin checks, 156 circle cases and 192 paired draws.

A second comparison alternated conservative and planned copies of the rocket photograph. We held the rows still or moved their centers horizontally by up to 144 pixels on a 48-frame sine wave. All 600 pairs matched pixel for pixel. The smaller transfer won 339 pairs. GPU command buffer timings varied across repeats.

| 24 circles | Pairs | Fewer copied pixels | GPU p95 before | GPU p95 after |
| --- | ---: | ---: | ---: | ---: |
| 1080p fixed | 240 | 21.9% | 1.195 ms | 1.380 ms |
| 1080p moving | 240 | 20.2% | 1.219 ms | 1.176 ms |
| 4K moving | 120 | 25.9% | 1.051 ms | 0.947 ms |

These results establish reduced transfer volume. The fixed case regressed at p95, and none of these offscreen timings measure input to display.

In the earlier study of unaligned axes on the same M2 Max, the biggest saving came one window point below 4K. For 24 independent controls, the [Metal renderer](../patches/gpui-0.2.2-metal-blit.patch) now copies **1.14 million pixels per draw**, down from 66.26 million. Median offscreen GPU time fell from **4.10 to 2.04 ms**. At exactly 4K the crops already fit and transfer sizes stayed unchanged in that study.

The texture keeps its original size and origin. The [planner](../patches/glass_region.rs) bounds the transfer on each unaligned axis using the displacement of the glass, the blur filter and the rounded texel spacing at the deepest level. It takes the union for every lens in the same pass. Narrow axes with fewer than 16 texels at that level and transposed button probes retain their previous coverage. Texture allocations, mip generation, pass order, glass shaders and presentation policy are unchanged. D3D11 still copies the full planned texture.

| Drawable | Layout | Base pixels copied per draw | Median GPU time | Pairs faster |
| --- | --- | ---: | ---: | ---: |
| 1920 × 1080 | Independent | 1,658,880 → 884,736 | 1.530 → 1.518 ms | 15/24 |
| 1920 × 1080 | Shared rows | 3,939,840 → 1,575,936 | 0.910 → 0.843 ms | 23/24 |
| 1918 × 1078 | Independent | 16,540,832 → 1,105,920 | 2.218 → 1.715 ms | 19/24 |
| 1918 × 1078 | Shared rows | 6,202,812 → 1,575,936 | 1.042 → 0.879 ms | 24/24 |
| 3840 × 2160 | Independent | 811,008 → 811,008 | 1.307 → 1.310 ms | 12/24 |
| 3840 × 2160 | Shared rows | 1,400,832 → 1,400,832 | 0.851 → 0.845 ms | 13/24 |
| 3838 × 2158 | Independent | 66,259,232 → 1,136,640 | 4.103 → 2.040 ms | 24/24 |
| 3838 × 2158 | Shared rows | 24,847,212 → 1,614,848 | 1.865 → 1.108 ms | 24/24 |

The [paired GPU samples](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/transfers/transfers.json) cover 12 photo positions in both execution orders after warm-up on macOS 27.3.1. Each draw used 24 stationary 48 pt controls at 2×, in eight independent passes or three shared rows. Both paths used the same Metal pipeline and differed only in the source rectangle and its destination within the texture. Each of the 192 measured pairs matched exactly in RGB. The [order breakdown](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/transfers/results.json) shows a lower median in both orders for the two smaller window sizes. At exact 1080p the independent result changed direction between orders.

A [fresh build](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/transfers/repeat/results.json) repeated all 192 pairs with the shared animation queue patch present. Every pair matched in RGB again. At 3838 × 2158 the independent median fell from 4.10 to 2.11 ms and the shared median from 1.88 to 1.11 ms. At 1918 × 1078 the independent median fell from 2.24 to 1.79 ms. At exact 4K each layout was faster in only 11 of 24 pairs.

The [first 29 margin checks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/transfers/margins.json) primed the cached texture with saturated magenta to expose any outdated samples. All matched a fully refreshed texture. Four controls kept the old transfer size. The [expanded replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/transfers/repeat/margins.json) reproduced those checks and added two lenses sharing one pass at different blur levels. Both draw orders copied 125,440 of 520,768 pixels and matched exactly. These tests cover reflection, overlap, shadows, clipped edges, fractional blur and 1× through 3× scales. The full Metal motion replay also reproduced all 36 PNG and WebP files from the earlier M2 Max run byte for byte.

The offscreen durations cover GPU command execution. In a new [64-run foreground study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/transfers/live/README.md), the trimmed copies lowered GPU p95 in both launch orders for 10 of 16 workloads. Update-to-screen p95 improved in both orders for three, got worse for one and changed direction with launch order for 12. The table reports the midpoint of the two per-run p95 values for each build.

| 3838 × 2158 drawable | Requested | GPU p95 before → after | Update to screen p95 before → after |
| --- | ---: | ---: | ---: |
| Independent | 60 Hz | 4.79 → 2.79 ms | 32.45 → 34.20 ms |
| Independent | 120 Hz | 5.20 → 3.16 ms | 38.87 → 40.33 ms |
| Shared | 60 Hz | 2.96 → 1.79 ms | 32.32 → 29.11 ms |
| Shared | 120 Hz | 3.11 → 2.32 ms | 40.52 → 37.21 ms |

All 7,680 updates reached the display. No idle submissions or missing callbacks were recorded. At 60 Hz the estimated missed refresh slots rose from 133 to 165. At 120 Hz both builds recorded zero. **All 64 runs exceeded the p95 latency budget.** The new copy path's p95 ranged from 28.62 to 40.09 ms at 60 Hz and from 37.01 to 40.57 ms at 120 Hz. For the revised copy path, the median wait between GPU completion and presentation reached 22.78 ms at 60 Hz and 29.25 ms at 120 Hz across the 16 run medians per rate. Compare submission timing and queue depth on a quiet machine. These two revisions isolate the copy change and predate the direct Metal instance uploads.

#### Allocation and interaction checks

- **Metal instance uploads.** [Seven scenes on an M2 Max](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/uploads/README.md) matched inline draws exactly. A 32-control pass avoids copying 7,168 bytes to a temporary vector. The same 7,168 bytes still reach the instance buffer. The full replay’s 36 PNG and WebP outputs also matched the preceding build byte for byte.
- **Browser uniforms.** In [12 scripted frames](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/material-writes.json), 26 buffer writes fell from 2,912 to 1,688 bytes. Four lenses moving horizontally need 16 bytes. A diagonal move needs 32. Full uploads reproduced the same pixels on Chromium and WebKit with both APIs and Firefox with WebGL 2.
- **Indicator paths.** With a stable layout, [120 ticks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/indicator-paths/results.json) of a waiting spinner used 16 path builds and 1,530 allocations, down from 960 and 34,560. A stationary half gauge went from 120 builds to two. The retained path data costs 13,664 bytes for the spinner and 9,424 bytes for the gauge. The recording host measured path work and paint commands, excluding the GPU and GPUI’s state map.
- **Release timing.** Buttons and tab layers now store the calculated time of the landing. [Five contact studies](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/tabs/release-replay.json) produced the same optical bounds at 1,944 samples. The [shared solver](../crates/glassloom/src/spring.rs) keeps the current position and speed available for a re-grip even when no paint fell on the turn.

- [Metal path textures](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/path-textures/README.md) now wait until a path first draws. A path-free 4K window avoided 161.875 MiB of allocated texture storage. The first path needed both private targets in that build. A same-size update reused them. The [new allocation study](#vector-path-encoding-on-metal) checks tile storage on supported Apple GPUs.
- [Animation requests](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/animation-requests/results.json) from the same view now share one notification when they are adjacent in GPUI 0.2.2. An explicit callback or another view preserves the ordering boundary. Four entries fit in the window queue, adding 48 bytes per window in the arm64 harness. With eight same-view requests in each of 120 batches, enqueue allocations dropped from 1,200 to zero and calls to notify the view fell from 960 to 120. At 32 requests per batch the previous queue made 4,320 allocations. The [replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/animation-requests/measure.py) also checks two windows, callbacks that request another frame, mixed queues and spillover. It counts queue operations only. The separate Linux AccessKit build is unchanged.
- [Held buttons](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/button-lift/results.json) now stop requesting a paint once every future held position rounds to full lift. Release and re-grip use the unrounded position and velocity. Replaying 432 recorded simulator contacts at fixed ticks cut held requests from 2,722 to 2,696 at 60 Hz and from 5,326 to 5,268 at 120 Hz. All savings came from longer holds. The 104,256 sampled ticks, 1,152 event states and release counts matched. Seven separate stress cases cut held requests from 227 to 189 and 451 to 370 respectively. These counts measure controller requests. Other animations can still draw the window. Run `python3 evidence/performance/button-lift/measure.py` in a checkout with both revisions.
- [Tab scheduling](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/tab-lens/results.json) after a held release on the selected tab fell from 41 requests to 9 at 60 Hz and from 81 to 17 at 120 Hz. The deterministic controller replay matched 9,412 geometry samples. The [AppKit check](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/tab-lens/landing/results.json) used a synthetic pointer on Library. In both appearances the revised label and face matched the starting pixels at the 300 and 500 ms samples, while the old overlay was still visible. Both matched at 800 ms. This checks the flat tab bar at sampled times. Touch and the dock still need separate visual confirmation.
- In the [WebGL 2 comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/webgl/rail-work.json), 12 direct frames with a changing rail over a panel took 120 draws instead of 156. Copies fell from 108 to 72 and peak uniform storage from 1,024 to 512 bytes. A layer reorder grew the buffer one extra time with unchanged peak capacity. All 144 paired frames matched exactly. These are Chromium SwiftShader work counts.

### Vector path encoding on Metal

On macOS 27.3.1, the [direct upload benchmark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/path-upload/README.md) ran 2.08–3.60× faster across six batches on the M2 Max. Both implementations produced identical bytes. After both renderer changes, 44 light and dark full-window comparisons with the earlier build matched exactly. The [4× multisample attachment](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/transient-paths/README.md) now uses tile memory where supported, reducing the two 4K path textures from 161.875 to 32.375 MiB of dedicated storage. Unsupported GPUs and unsuccessful allocations still use a private attachment.

In the [24-control chart comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/path-scenes/README.md), both changes together reduced the median CPU time to encode the intermediate pass from 0.616 to 0.317 ms at 60 Hz and 0.397 to 0.226 ms at 120 Hz. At 120 Hz the median window p95 for the full GPU command buffer rose from 2.602 to 2.724 ms. Switching storage alone raised that measurement by 0.011 ms, with mixed results across pairs. Direct uploads alone raised it by 0.094 ms. Seven of the eight pairs took longer on the GPU. The upload and storage comparisons ran in separate sessions.

At 120 Hz the revised combined run had a median p95 of 29.19 ms from GPU completion to presentation and 48.58 ms from wheel enqueue to presentation. Each uses the first displayed drawable for an update. The display budget remains open. For Web, the [material benchmark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/web-materials/README.md) covers CPU preparation. For tab movement, the [Rust comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/tab-lens/followers/README.md) replays archived simulator contacts. Neither replay measures input to display.

The [compact vertex layout](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/compact-paths/README.md) uses a 20-byte vertex and one 88-byte style per path. In the next 32 chart windows, 120 Hz CPU encoding fell from 0.219 to 0.110 ms. GPU p95 edged down from 2.686 to 2.678 ms. Enqueue to display rose from 48.60 to 48.73 ms. This isolates geometry on the previous startup policy. The [startup comparison](#reducing-startup-redraws) uses a moving photograph without a chart.

### Reducing startup redraws

In [40 instrumented windows](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/startup/README.md#isolating-startup), the startup comparison kept the same command-buffer presentation path. Confirming a repeated scene before first input cut early photo submissions from 878 to 93 across 16 pairs. At 120 Hz all eight pairs improved on both the enqueue and handler clocks. Two additional diagnostics compared a zero minimum frame duration and disabling synchronization. Neither met the p95 budget. Disabling synchronization also lost 17 of 480 updates.

The [combined build](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/startup/README.md#combined-build) used three synchronized drawables in 32 windows. At 120 Hz the median of eight window p95s from enqueue fell 34.7%, from 44.64 to 29.13 ms. At 60 Hz the median was essentially unchanged at 29.07 ms. Estimated missed slots rose from 66 to 82 at 60 Hz and from two to five at 120 Hz. The 1080p individual forward trial accounts for four of the latter five. Repeat the launch comparison after the one-second keep-alive window and with simultaneous animation. All measured changes arrived after their one-period target.

In [48 fresh button reversals](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/startup/README.md#native-button-comparison), the window stream measured a p95 of 21.09 and 20.92 ms with the input hint, compared with 23.96 and 23.28 ms in SwiftUI. Standard GPUI took 34.26 and 34.08 ms. Metal showed all 1,536 hinted positions. The recording missed three. The two clocks cover different intervals, and only the window stream is available for comparison with SwiftUI.

### Movement after a pause

The [delayed launch study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/cadence/README.md) used the same ordered input hint with a 450 ms or 1.5 s timer. All eight earlier starts displayed step one. Every delayed start skipped at least one position. The first movement took 53.90–66.49 ms from enqueue after the longer wait. A grader limited to the 120 measured positions in each window would report complete delivery for all 24 windows. We now record all 24 warm-up positions separately, including changes that never got a submission and submissions that Metal skipped.

At 60 Hz, 28 of the 32 long intervals with ordinary presentation after a pause immediately preceded or followed a short one. A trial requesting a minimum of 12.5 ms between frames removed short intervals and left two long ones. Median window p95 from enqueue to display increased by 12.56 ms. A second experiment targeting presentation 16.67 ms after scheduling produced 72 long intervals. Both experiments remain outside the product.

### Returning to an idle window

Standard pacing can now confirm an unchanged scene on its second repeat during active input. The first repeat stays untracked so a 60 Hz producer on a 120 Hz display pays no extra callback per change. A dirty draw invalidates any prior receipt. The last refresh stays anchored to the first quiet tick even if the pointer moved over identical pixels for several seconds.

The [five-pause comparison](integration.md#compare-wheel-input-after-pauses) on macOS 27.3.1 (26C91), M2 Max, 2× Aqua, used synthetic AppKit wheel events. We compared the scheduler in `4476b313a` with earlier confirmation, keeping the same transfer planner. Both build orders ran at 60 and 120 Hz with 24 independent controls at 1080p and three shared rows at 4K. Each arm delivered all 960 measured updates and the first position after all 40 pauses. Neither submitted work during the final idle second.

| Across eight windows per build | Previous scheduler | Earlier confirmation |
| --- | ---: | ---: |
| Repeat draws during five pauses per window | 253 | 202 |
| GPU time on those draws | 243.98 ms | 193.48 ms |
| Copies encoded after the final scene appeared | 33 | 24 |
| Total GPU time after warm-up | 1,604.43 ms | 1,536.78 ms |
| Median window p95 from handler to presentation at 60 Hz | 38.65 ms | 38.55 ms |
| Same measurement at 120 Hz | 38.08 ms | 38.37 ms |

The hold totals include the first pause after warm-up step 24. Total GPU time starts at step 25. Every window missed the one-refresh latency target. In the revised build the median window p95 from GPU completion to presentation alone was 27.74 ms at 60 Hz and 28.41 ms at 120 Hz. Median first movement after 1.5 s at 60 Hz took 33.18 ms, up from 29.04 ms. At 120 Hz it took 32.20 ms, down from 32.96 ms. These clocks use Metal callbacks. A filtered display stream can show earlier movement.

[An earlier trial without a late refresh](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/idle/early/README.md) lost the first position after a 1.5 s pause in eight of eight windows. A single extra draw 850 ms after the idle attempt, within the existing one-second interval, restored [all 40 returns](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/idle/README.md#resuming-after-a-pause) in the next comparison. Median time to a visible change after 1.5 seconds measured 29.05 ms, compared with 33.17 ms before the change. Longer waits and other displays remain untested in this comparison.

The [continuous runs](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/idle/README.md#after-the-last-change) recorded 37.0% less total GPU time, including the pause after the last event. Most of the difference was work on a scene already visible. At 120 Hz, median window p95 from enqueue to presentation fell from 41.26 to 37.42 ms. The independent 1080p trials accounted for that improvement. The shared 4K results remained close to 37.4 ms. Neither reached one refresh.

In [48 fresh reversals](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/idle/README.md#button-comparison-with-swiftui), the photo under one button returned correctly in every trial. With the input hint, window recording p95 measured 20.91 and 20.79 ms, compared with 23.76 and 23.69 ms in SwiftUI. Standard GPUI measured 33.22 and 33.03 ms. Only the window recording provides the same clock for SwiftUI and Glassloom. The results concern the movement of a backdrop under glass.

### Earlier macOS 27.2.1 measurements

The [32 traces and report](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/results.json) came from an Apple M2 Max with the AGXMetalG14X driver 362.5.1 on macOS 27.2.1 build 26B131. Each window was active in Aqua at 2× with standard contrast and transparency. The Metal drawables measured 1,920 × 1,080 or 3,840 × 2,160 pixels. The 3,456 × 2,234 built-in display clipped the outer edges of the wider window. The central controls remained visible. A physical 4K display still needs a separate run.

| 24 controls | Requested | Individual GPU p95 | Shared GPU p95 | Individual update to screen p95 | Shared update to screen p95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1080p | 60 Hz | 4.91 ms | 1.06 ms | 35.87 ms | 40.05 ms |
| 1080p | 120 Hz | 4.58 ms | 1.21 ms | 37.03 ms | 48.81 ms |
| 4K | 60 Hz | 8.30 ms | 2.01 ms | 39.00 ms | 29.08 ms |
| 4K | 120 Hz | 6.52 ms | 2.35 ms | 40.44 ms | 40.53 ms |

At 4K and a requested 120 Hz the shared rows used 64% less GPU time at p95. Both versions delivered 120 distinct updates per second. Each took about 40 ms from update to presentation at p95. The opaque control also took 37.41 ms. This separates throughput from latency. Each configuration ran once, so small differences need repeat trials.

### Metal backdrop copies

GPUI used to copy the entire drawable and generate four smaller texture levels before each glass draw. The [region calculation](../patches/glass_region.rs) now starts with the full lens bounds, including any part clipped from the final draw. It adds space for refraction in either direction, filtering, shadow and the outer bilinear samples. It aligns the origin to 16 pixels to preserve all four mip levels. Originally every lens reserved four levels and kept the whole axis when its size was not divisible by 16. This kept all 1,080 rows at 1080p. The [current planner](#sampling-only-the-required-levels) checks the levels a lens can read. The renderer keeps at most four reusable textures with a combined base area no larger than the drawable. In the first version it took a fresh copy before every lens.

The [offscreen comparison](https://github.com/cloakyard/glassloom/actions/runs/49076098544) ran on an Apple Paravirtual device with macOS 26.7.3. The probe drew independent 48 pt controls over a photograph using the same GPUI shader and quad layout in both passes. It changed only the snapshot area and texture origin. The table gives the median GPU command buffer time for six samples per method, alternating order after a warm-up pair. [Raw samples and pixel comparisons](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/metal-motion/regions.json)

| Drawable | Lenses | Full copy | Cropped copy | Fewer source pixels |
| --- | ---: | ---: | ---: | ---: |
| 1920 × 1080 | 1 | 3.00 ms | 1.74 ms | 80.0% |
| 1920 × 1080 | 8 | 7.11 ms | 6.12 ms | 80.0% |
| 1920 × 1080 | 24 | 13.26 ms | 9.86 ms | 80.0% |
| 3840 × 2160 | 1 | 8.19 ms | 2.43 ms | 98.2% |
| 3840 × 2160 | 8 | 16.63 ms | 4.49 ms | 98.2% |
| 3840 × 2160 | 24 | 30.49 ms | 10.53 ms | 98.2% |

With 24 controls at 4K, the base copies fell from 199,065,600 to 3,538,944 pixels per command buffer. The largest channel difference was 1/255 across the six grids and four additional scenes with overlapping groups, shadows, fractional centers, clipped edges, a minifying switch lens and inactive glass. The 959 × 719 fallback kept both axes and matched exactly.

A [second run](https://github.com/cloakyard/glassloom/actions/runs/49077013321) used the same shader and copied the same number of pixels in all ten scenes. With 24 controls the [median GPU times](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/metal-motion/repeat-regions.json) fell from 14.66 to 10.51 ms at 1080p and from 30.83 to 10.32 ms at 4K. The largest difference between full and cropped rendering was again 1/255.

These short virtual GPU measurements exclude CPU readback, window scheduling and presentation. The end-to-end p95 targets still require another [physical display run](integration.md#measure-frame-times).

### Sharing Metal backdrops

The [Metal renderer](../patches/gpui-0.2.2-glass-metal-batches.patch) can draw several independent lenses from one snapshot. In a row of eight 48 pt controls, the gaps are only 8 pt. The next lens can sample a neighbor through its blur, so the renderer keeps their order. The 36 pt gaps between rows allow three controls in the same column to share a copy. For 24 controls that removes 16 copy, mipmap and render passes.

The [planner](../patches/glass_region.rs) works inside runs of at most 32 consecutive glass quads in one GPUI batch. Before bringing a lens forward, it checks whether either lens can read the other’s pixels, including its exterior shadow, or whether both can write to the same pixel. It checks every earlier pending draw, including draws skipped for this pass. It joins two regions only if their bounding rectangle costs no more pixels than copying them separately. A label or other intervening paint ends the run.

The narrower crop uses a property of active Regular capsules. The shader bends rays inward by at most one radius, so their centers stay inside the lens apart from edge coverage. The copy still includes the filter taps and room for bilinear sampling. Buttons with outward reflections, groups, negative bends, inactive surfaces and increased contrast retain the wider bound. For a deep blur at 1080p, the texture retains all 1,080 rows. The [Metal transfer](#copying-only-the-pixels-a-lens-can-read) can now skip rows outside the filter's reach.

On an Apple Paravirtual device running macOS 26.7.3 the [first run](https://github.com/cloakyard/glassloom/actions/runs/49084518103) and [repeat](https://github.com/cloakyard/glassloom/actions/runs/49084837609) compared the prior per-lens crops and the new schedule in the same process. Each pair drew the same controls over the same photo. We excluded a warm-up pair and alternated order for 12 pairs. The table shows median GPU time in milliseconds. [First samples](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/metal-motion/batches/batches.json) · [Repeat samples](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/metal-motion/batches/repeat/batches.json)

| Drawable | Lenses | Copies | Source pixels before → after | First run | Repeat |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1920 × 1080 | 1 | 1 | 414,720 → 207,360 | 1.84 → 1.73 | 1.55 → 1.60 |
| 1920 × 1080 | 8 | 8 | 3,317,760 → 1,658,880 | 2.62 → 2.86 | 4.37 → 4.21 |
| 1920 × 1080 | 24 | 8 | 9,953,280 → 1,658,880 | 6.09 → 3.02 | 9.73 → 3.99 |
| 3840 × 2160 | 1 | 1 | 147,456 → 36,864 | 1.84 → 1.82 | 2.15 → 2.18 |
| 3840 × 2160 | 8 | 8 | 1,179,648 → 294,912 | 2.53 → 2.43 | 4.42 → 4.80 |
| 3840 × 2160 | 24 | 8 | 3,538,944 → 811,008 | 6.82 → 3.05 | 16.30 → 5.59 |

With 24 controls, sharing cut the number of source pixels by 83.3% at 1080p and 77.1% at 4K. Both runs were faster at that count. With one or eight controls, the smaller copy alone gave mixed timing results. The virtual device varied between runs. These samples exclude the CPU, window system and display.

The largest RGB difference against either ordered reference was 1/255. The checks included a toolbar casting a shadow over nine circles on stripes and the reverse order. Each used four copies for ten lenses. Both runs reproduced all 66,785,280 pixels in the 26 earlier button and toolbar motion images. The repeat added 1× coverage at 960 × 540. Its offscreen tests completed before a separate window check encountered the runner’s Reduce Transparency setting.

#### Sampling only the required levels

The [desktop planner](../patches/glass_sampling.rs) and [browser renderer](../ports/web/glass.mjs) bound the deepest texture level each lens can read. A default Clear button at 2× needs only the original pixels. At both strength endpoints the neutral keyline contributes nothing, so the shader skips its filtered sample. Active Regular buttons and joins can reflect an 8 pt neighborhood. Increase Contrast disables those reflections. Inactive glass still reads 4 pt of detail.

For a centered 96 × 50 pt light button at default strength on a 1920 × 1080 drawable at 1×, the [Metal and D3D11 planner](../patches/glass_region.rs) requests 256 × 256 pixels, down from 256 × 1080. The third level divides 1080 evenly. The previous fourth level required every row to preserve texel alignment. At 3840 × 2160 and 2× the same button still needs all four levels. These are copy counts. A deeper cached native texture can still generate extra levels when filtering.

The [browser check](../site/scripts/capture-web-glass.mjs) pairs each lens with a distant Frosted surface to force a full chain, then removes it and checks every byte around the original lens. The eight button, group and window-state cases matched on both WebGPU and WebGL 2.

The [Metal replay](https://github.com/cloakyard/glassloom/actions/runs/50293953269/job/155130840230) places two 48 pt controls over a photograph, one at a fractional center and one at the lower right. The table compares the [previous planner](https://github.com/cloakyard/glassloom/blob/674685726ed38a66cd4f37dd9c6b5829e2cf7c92/patches/glass_region.rs) with the [new planner](../patches/glass_region.rs) on the same [inputs](../scripts/metal-replay.py). The last column compares the new pixels to ordered, full-frame copies.

| Drawable and material | Source pixels before | Source pixels after | Reduction | Largest channel error |
| --- | ---: | ---: | ---: | ---: |
| 1920 × 1080 · Regular 1× | 276,480 | 32,768 | 88.1% | 0/255 |
| 1920 × 1080 · Clear 2× | 829,440 | 294,912 | 64.4% | 1/255 |
| 959 × 719 · Clear 1.5× | 1,379,042 | 204,800 | 85.1% | 1/255 |

The replay’s older `cropped` control predates the Regular inward-ray bound. It reads 552,960 pixels in the first row. The 276,480 baseline above comes from running the previous production planner with that bound enabled. All three cases use two copies. Copy area measures memory traffic at the base level. The [physical Mac timings](#metal-frame-times) compare toolbar layouts in a separate experiment.

In the [Apple Paravirtual device recording](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/metal-motion/batches/shallow/batches.json), median GPU time over six alternating samples went from 2.63 to 2.03 ms for 1080p Clear and from 2.16 to 1.85 ms for fractional Clear. Regular went from 2.86 to 3.03 ms against the older `cropped` control. The short runs vary considerably. Repeat on a physical GPU before drawing a conclusion about speed.

The [Windows test](../crates/glassloom/tests/d3d11.rs) compares fractional and edge-clipped Clear draws with an ordered full copy on WARP. The [WARP recording](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/windows/warp/regions/shallow/snapshots.json) matches both Clear copy areas and both maximum errors. Run `python3 scripts/verify-windows-snapshots.py` to check the two pairs, nine control grids and both paint orders. The [browser renderer](../ports/web/README.md#layer-glass-over-scrolling-content) also avoids generating unused levels and lets independent controls share a snapshot.

#### Filtering depth per pass

Metal and D3D11 now skip generating mipmaps when the [planner](../patches/glass_region.rs) proves that every lens in a pass reads level zero. The two Clear copies at 2× above each measure 384 × 384. Skipping the 192, 96, 48 and 24 px square levels saves 97,920 generated pixels per frame. This is a work count. The timings above predate this change. A mixed pass retains the deepest filter any member needs. A later Frosted pass regenerates its levels even when it reuses the same texture.

On `dev`, a new Metal or D3D11 snapshot starts with the levels required by that pass. For a 384 × 384 Clear copy this reduces the requested texture from 196,416 to 147,456 texels. A cached snapshot grows when a pass needs more levels. Returning to Clear reuses the larger allocation and skips filtering. Driver allocation size and frame time need separate measurements.

The [new Metal run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/metal-motion/batches/mips/batches.json) and [WARP run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/windows/warp/regions/mips/snapshots.json) retained the previous copy areas and maximum and mean errors in all 18 Metal scenes and 15 Windows scenes. Both Clear cases stayed within 1/255 of the full-window reference on both renderers. Alternating Frosted and Clear on a changing image with a fixed 256 × 192 cache entry matched the full-window draws exactly. Run `python3 scripts/verify-windows-snapshots.py` to compare the archived measurements.

For the two 1080p Clear lenses, median GPU time was 1.27 ms with the new planner and 1.65 ms with the replay’s older `cropped` control on the Apple Paravirtual device. The control both copies a larger region and filters it. These six samples per path cannot isolate the effect of skipping mipmaps. The timing excludes presentation.

Linux can stop at an intermediate level and shrink the source copy as well. In [two paired software Vulkan runs](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/mips/README.md), Clear was faster in 123 of 128 pairs. Regular at 1× generated fewer pixels but its timings varied. Regular at 2× still reads every level. All 399 full-window comparisons matched. [WebGPU and WebGL 2](../ports/web/README.md#layer-glass-over-scrolling-content) also avoid filtering unused levels in mixed stacks.

#### Linux material reuse

The Linux renderer keeps uniform buffers and bind groups across frames. Each lens has a distinct aligned range so later paints cannot overwrite an earlier lens before submission. A stationary 24-control scene uploads zero material bytes after warmup. Moving one thumb updates 112 bytes. On `dev`, unchanged lenses also reuse their sampling regions. Resizing recomputes those regions and replaces the texture bindings while retaining the pipelines and uniform buffers. A frame without glass releases the images, bindings and buffers.

In the [paired software Vulkan replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/materials/README.md), all 320 pairs matched byte for byte, including changes in order and scene size. In two runs without concurrent packaging, median command encoding time fell 24–25% for Regular and 12–25% for Frosted. Both improved at p95 in those runs. The first of two runs during packaging showed higher p95 times for both materials. These timings exclude submission, GPU execution and presentation. The physical display checks remain open.

#### Live window verification

In the [follow-up run](https://github.com/cloakyard/glassloom/actions/runs/49085335340), GPUI counted the glass draws, backdrop copies and source pixels encoded for each successful command buffer. The [four window traces](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/metal-motion/batches/live/window.json) used 960 × 540 pixels at 1×, a scrolling photograph and 24 labeled buttons. Each recorded all 120 distinct updates after warming up. No window submitted a frame in the final second at rest.

The virtual Mac had Reduce Transparency on. The opaque, independent and grouped Glassloom surfaces all took the solid path with zero glass draws and zero copies. A fourth window used explicit GPUI lenses behind the same labels. Its [renderer trace](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/metal-motion/batches/live/window-renderer.json) recorded **24 lenses, eight copies and 552,960 source pixels** on every measured submission, matching the offscreen plan. This verifies encoding on a live renderer. The regular component path with transparency enabled still needs a live run.

The [third offscreen comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/metal-motion/batches/live/batches.json) measured 5.14 → 2.45 ms at 1080p and 8.42 → 3.28 ms at 4K for 24 controls. It reproduced the same motion images. The VM returned no positive presentation timestamps. Keep the physical frame-time checks separate. [Reproduction instructions](integration.md#replay-the-metal-shader)

### Timing and missed intervals

The probe requested updates on GPUI display callbacks at 60 and 120 Hz, reversing the material order for the second rate. It discarded 24 warm-up updates and measured 120 per window. A monotonic timestamp immediately before view invalidation starts the sample. The [Metal observer](../reference/FrameTrace.m) matches the actual encoded photograph offset to its update and records the drawable’s first positive presentation timestamp. This includes layout, encoding, GPU execution and presentation delay. It excludes physical input and pixel response. GPU samples use command buffer start and end times, including repeat submissions. The [grader](../scripts/frame_study.py) uses nearest-rank p95.

All 3,840 updates reached presentation across 3,928 measured submissions. The last second of each 1.5 second pause had zero submissions. At 60 Hz the p95 latency range was 27.46–40.53 ms, above the 16.67 ms budget. At 120 Hz it was 37.03–49.01 ms, above 8.33 ms. The measurement milestone is complete. The release performance target remains open.

For each gap between distinct presented updates, the grader divides elapsed time by the requested period, rounds to hundredths of a period and counts whole intervals beyond the first, rounding halves up. At 60 Hz a 25 ms gap counts as one missed interval even if the next update arrives early. The 16 runs at each rate had 190 estimated missed intervals at 60 Hz and 79 at 120 Hz. These are pacing estimates against the requested rate on a variable-refresh display. They do not count physical display blanks or lost updates. [Reproduce the measurement](integration.md#measure-frame-times).

### Presentation confirmation per scene

The [window policy](integration.md#compare-presentation-policies) stores one confirmation per scene in each Metal window. A delayed callback can retire a repeat of its own scene. It cannot acknowledge another window, a replacement surface or a later scene. The [earlier button experiment](#adaptive-redraws) followed input events and included a timeout. Its savings do not establish the savings for this policy.

On the [macOS 26.7.3 virtual runner](https://github.com/cloakyard/glassloom/actions/runs/50357155252/job/155349407601), the renderer fixture used confirmed redraws for 24 explicit lenses at 960 × 540. All 120 measured submissions used eight copies covering 552,960 pixels in total per submission. No frames were submitted in the final idle second. Reduce Transparency was enabled, so ordinary controls used their solid treatment. This check exercises the renderer and the measurement hooks. It cannot establish presentation latency on a physical display.

The grader inspects presentation order across all reported images, including repeated and warm-up images. Both [macOS 27.3.1 policies](#waiting-for-presentation-confirmation) passed the ordering check. Their results report p95 drawable wait across measured submissions. The earlier macOS 27.2.1 traces lack that field. The paired buffering study uses the first delivered image of each update for the stage breakdown.

## Metal buffering

The [0.3 input comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/ordered-depth/README.md) held the ordered wake and display synchronization constant while changing the drawable limit. The shorter queue improved update-to-display p95 in all eight pairs at 120 Hz. Seven pairs also improved when the clock included the wait to handle the event. At 60 Hz the shorter queue doubled the estimated missed slots. Three drawables remain the default. Four alternatives to normal presentation were tested separately. The two transaction variants lost 45 updates between them.

The [paired release study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/buffering/results.json) compared the default three Metal drawables with an explicit limit of two on the same M2 Max. Each of 48 windows drew 24 opaque, individually glazed or grouped buttons at 1080p or 4K. The test requested 60 and 120 Hz with display synchronization enabled. The second pass reversed both the scene order and the buffering order. The 4K drawable extended beyond the 3,456 px display. The study used the lower-level shared surface layout from the original benchmark.

The [grader](../scripts/buffering.py) checks the drawable limit and display synchronization on every submission. It matches each update to its first presentation, splitting that sample at encoding completion, GPU start and GPU completion. Time before encoding completes includes any wait for a free drawable. This experiment does not isolate that wait. The final stage ends at Metal’s presentation timestamp. Percentiles of these stages cannot be added to obtain total latency.

| 4K at 120 Hz requested | Three drawables, p95 | Two drawables, p95 | Three drawables, delivered | Two drawables, delivered |
| --- | ---: | ---: | ---: | ---: |
| Shared rows | 48.25 ms | 39.52 ms | 109.85 Hz | 112.44 Hz |
| Shared rows, reversed | 48.90 ms | 39.80 ms | 112.44 Hz | 111.56 Hz |
| Individual glass | 40.54 ms | 48.02 ms | 118.02 Hz | 69.66 Hz |
| Individual glass, reversed | 40.14 ms | 47.95 ms | 119.00 Hz | 72.86 Hz |
| Opaque | 49.04 ms | 40.62 ms | 106.57 Hz | 109.85 Hz |
| Opaque, reversed | 49.06 ms | 40.55 ms | 105.78 Hz | 107.37 Hz |

A shorter queue helped shared rows in both passes. With 24 independent surfaces it nearly doubled the median time from update to encoding completion, from about 8 to 16 ms. The median of the 12 per-run p95 latencies at 120 Hz fell from 48.87 to 40.19 ms, while estimated missed intervals rose from 107 to 256. At 60 Hz the corresponding latency fell from 38.57 to 32.11 ms and estimated missed intervals rose from 181 to 196.

All 5,760 updates reached presentation. There were no idle submissions in the final one-second windows. No run met its latency budget. These measurements support keeping three drawables as the default and making [double buffering](integration.md#choose-metal-buffering) a per-window option for measured workloads.

## Adjustable glass strength

macOS 27 offers a system-wide clear-to-tinted slider. The public `Glass` interface in the Xcode 27.2 SwiftUI SDK exposes Clear, Regular, Identity, tint and interaction. For a reproducible third landmark, the native reference places a capsule filled with SwiftUI `.thickMaterial` at 70% opacity over Regular glass and behind the text. We call that composition **Frosted**. The app scale maps Clear to 0%, Regular to 50% and Frosted to 100%. Intermediate positions describe the Rust renderer. The [system tint study](#system-tint-and-reduce-transparency) measures a separate curve for Regular glass in each appearance. [Apple’s design overview](https://developer.apple.com/videos/play/wwdc2026/102/) · [SwiftUI reference implementation](../reference/SwiftUIGlass.swift)

The current Aqua run included the original strength sweep among its 59 captures. The app drove its focused slider through all 21 five-percentage-point stops. The original chart supplied the Frosted fit. The tonal steps remained held out. The filter sample spacing grows from 0.45 pt in active Clear to 8 pt in Regular and 30 pt in Frosted. The sharp detail contribution, broad filtered layer, tint and rim interpolate around the measured anchors. The stationary foreground remains a separate GPUI element.

| Direct GPUI Metal vs native SwiftUI composition | Interior MAE / 255 | Outer 2 pt rim MAE / 255 |
| --- | ---: | ---: |
| Frosted, chart | 3.61 | 11.26 |
| Frosted, tonal steps | 3.75 | 11.25 |

Across adjacent 5% positions the material changed by 2.77–8.52/255. The exterior and foreground checks passed at every stop. A lossless WebP atlas stores the original material crop from each GPUI capture for the showcase and portable verifier. To regenerate it, run `python3 scripts/pack_strength.py CAPTURE_DIR DESTINATION` after the native suite. [Strength captures and conditions](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/strength) · [Capture packer](../scripts/pack_strength.py)

## System tint and Reduce Transparency

We moved the macOS 27.2.1 (26B131) Appearance slider through five positions. At each position we read back the value before and after recording SwiftUI Clear, Regular and our Frosted composition. The 202 captures include a 21-step GPUI sweep, bare backdrops, reduced-transparency comparisons and two idle-window transitions. Each specimen used an active 2× window on M2 Max with standard contrast and motion. The [settings record](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/preferences/settings.json) confirms restoration. [Results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/preferences/results.json) · [Verifier](../scripts/verify-preferences.py)

We compared the capsule interior, excluding the label and the outer 2 pt. For each tint we selected the closest GPUI strength on the color chart, with the untinted stop fixed to the existing Regular preset. The light chart alone favored 45% at zero. The figures below use the same curve on a second backdrop of neutral steps, without fitting to those steps.

| System tint | Aqua strength | Dark Aqua strength | Aqua steps error / 255 | Dark steps error / 255 |
| --- | ---: | ---: | ---: | ---: |
| 0% | 50% | 50% | 4.09 | 3.59 |
| 25% | 60% | 55% | 3.28 | 4.00 |
| 50% | 75% | 55% | 3.41 | 3.94 |
| 75% | 95% | 85% | 6.78 | 4.47 |
| 100% | 100% | 100% | 6.06 | 5.62 |

Across the five stops, mean absolute RGB error on the steps fell from 17.23 to 4.72 in Aqua and 17.02 to 4.32 in Dark Aqua compared with leaving Regular at 50%. The [Rust helper](integration.md#give-users-an-appearance-setting) interpolates between the measured stops. The slider value comes from the app. We measured endpoints and quarter stops only. This mapping applies to active Regular glass. Clear and the Frosted composition respond differently, and the strongest system tint reaches the end of the GPUI range. The report separates rim error from the interior score.

With tint back at zero, we enabled Reduce Transparency and verified the SwiftUI environment and AppKit preference in the captures. SwiftUI kept some color from the backdrop. GPUI skips sampling and holds a neutral solid across all three presets, using the reduced Regular neutral steps to choose RGB 248 in Aqua and 52 in Dark Aqua. This keeps the foreground polarity predictable. Reduced Regular errors on the color chart were 13.49 and 10.50. The largest mismatch was reduced Clear in Aqua, where SwiftUI drew a dark face and GPUI kept the light fill (176.25/255). Control-specific colors and text contrast still need separate checks.

In each appearance we then toggled the preference on and off while an existing GPUI window was idle. The probe waited for the OS and read the cached window flag without asking the view to redraw. Both the interior and rim returned to their original pixels. These comparisons cover the Mac surface and its live preference path. They do not establish cross-platform control parity.

### Opaque surfaces and labels

The [paired foreground example](integration.md#put-glass-behind-content) opts into a separate opaque tone for each material. On the same macOS build and 2× display, we compared the new GPUI app-local opaque option with the earlier [SwiftUI Reduce Transparency captures](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/preferences/reduced). The desktop preference stayed off for the new recordings. The [grader](../scripts/verify-paired-opaque.py) checks active windows, the appearance, the two different preference states and identical bare chart pixels around the capsule. The window chrome and footer can change with the OS preference.

The color chart supplied the median channel values for Clear and composed Frosted. We kept the existing Regular midpoint. The resulting neutral fills are 79, 248 and 243 in Aqua and 14, 52 and 52 in Dark Aqua. The horizontal highlights on the chart fade sooner on Clear. A 0.8 pt top and bottom border follows the rounded ends. In light mode it grows to 1.4 pt at Regular and stays there through Frosted. The surface uses a single opaque quad and never samples the background.

The table shows mean absolute RGB differences out of 255 on the separate neutral steps. Interior measurements exclude the text and the outer 2 pt. The rim improved on both backdrops for all three presets in both appearances. SwiftUI still retains some background color, so the solid face cannot match every pixel. [All measurements and contrast ratios](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/preferences/paired/results.json)

| Appearance | Material | Interior, original → paired | Rim, original → paired |
| --- | --- | ---: | ---: |
| Light | Clear | 170.42 → 4.89 | 124.20 → 19.67 |
| Light | Regular | 4.37 → 4.37 | 11.09 → 8.32 |
| Light | Frosted | 5.22 → 1.62 | 9.13 → 6.78 |
| Dark | Clear | 38.75 → 4.14 | 29.95 → 13.94 |
| Dark | Regular | 3.09 → 3.09 | 24.37 → 10.72 |
| Dark | Frosted | 1.67 → 1.67 | 22.08 → 9.08 |

In [Aqua Clear](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/preferences/reduced/light/steps-swiftui-000.png), SwiftUI kept black letters over the dark fill. [Glassloom uses white](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/preferences/paired/light/steps-opaque-000.png) to improve legibility. The helper chooses whichever of black and white has greater contrast against the resolved neutral fill. We measured solid glyph cores and the surrounding fill across 21 stops per backdrop. The minimum was 4.88:1 in Aqua and 12.45:1 in Dark Aqua. Antialiased edges, translucent labels and individual controls need separate checks.

Each of the four sequences included a bare backdrop, unpaired live Clear, paired live Clear, 21 opaque frames and restored live Clear. The three live frames matched pixel for pixel within each sequence. Repeating the complete 100-frame run produced an identical measurements report. The [Rust tests](../crates/glassloom/src/lib.rs) compare the system and explicit opacity branches at 1,001 strengths per appearance. A fresh desktop-wide transition with the paired label remains open.

## What the implementations teach us

| Component | Behavior to reproduce | Implication for GPUI |
| --- | --- | --- |
| Glass surface and button | Glisse derives lens geometry from the outline. A WebGL path samples media textures with edge displacement, dispersion, frost and directional highlights. Other backdrops use drawn or SVG displacement paths, with CSS finishing. Its button separately tracks native button state and press motion. | Implement a material at a paint boundary. Keep the GPUI action, focus, hitbox, label and disabled state independent of the shader. |
| Switch and slider | A resting thumb lifts into a lens on press. Position, track color and lift can evolve separately. Glisse's slider uses a real range input, and its switch handles capture loss and cancellation. | The thumb must sample the moving fill at the same frame. Share a state machine between pointer and keyboard input. Expose range, value or checked state to assistive technology. |
| Segmented control and toolbar | A selection lens moves across labels. Toolbar groups share one piece of glass and retain separate button targets and directional keyboard navigation. | Explicitly choose which labels the lens refracts. Paint the foreground labels afterwards when they should stay sharp. Support one shared backdrop for a group. |
| Sheets and menus | The glass surface is only one part. Presentation adds focus transfer, dismissal, layering and scroll behavior. Apple's controls can change apparent thickness and shadow as a menu opens. | The [desktop menu](#desktop-glass-menu) keeps focus on its trigger. The [confirmation sheet](#desktop-confirmation-sheet) transfers focus to Cancel and restores it on dismissal. |

Glisse describes empirical fits to iOS in its source. Those fits are a useful starting point for optics and interaction. The macOS visual target for this probe is the system rendering captured on the test machine. [Glisse optics](https://github.com/0kzh/glisse/blob/91ea5e93786588b57c952ba28add1a4192caecc0/src/internal/optics.ts) · [Refraction paths](https://github.com/0kzh/glisse/blob/91ea5e93786588b57c952ba28add1a4192caecc0/src/internal/refraction.ts) · [Switch](https://github.com/0kzh/glisse/blob/91ea5e93786588b57c952ba28add1a4192caecc0/src/switch.tsx) · [Slider](https://github.com/0kzh/glisse/blob/91ea5e93786588b57c952ba28add1a4192caecc0/src/slider.tsx) · [Toolbar](https://github.com/0kzh/glisse/blob/91ea5e93786588b57c952ba28add1a4192caecc0/src/toolbar.tsx) · [Sheet](https://github.com/0kzh/glisse/blob/91ea5e93786588b57c952ba28add1a4192caecc0/src/sheet.tsx)

Apple's public contract includes clear and regular treatments, tint, interactive response and group behavior. SwiftUI applies the treatment after sizing the content. A `GlassEffectContainer` lets nearby shapes share an effect and merge as their spacing changes. AppKit's container also shares the sampling region and adaptive appearance. Standard buttons can use the platform's glass button style. The exact shaders and adaptation curves are implementation details. [SwiftUI custom glass](https://developer.apple.com/documentation/SwiftUI/Applying-Liquid-Glass-to-custom-views) · [Build an AppKit app with the new design](https://developer.apple.com/videos/play/wwdc2025/310/) · [Meet Liquid Glass](https://developer.apple.com/videos/play/wwdc2025/219/)

## Standalone GPUI 0.3

On December 10, 2026, a clean macOS arm64 consumer compiled `Window::paint_quad` with the published `gpui = "=0.3.0"` and Rust 1.100.1. Referencing `Window::try_paint_glass_layout_with_rim`, the surface entry point tested at the time, produced E0599. Zed now maintains the framework in its standalone repository. [GPUI upstream](https://github.com/zed-industries/gpui) · [Source at v0.3.0](https://github.com/zed-industries/gpui/tree/v0.3.0) · [Probe results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/installation/upstream-0.3.0/results.json)

On Linux, run [`scripts/check-gpui`](../scripts/check-gpui) with stable Rust, Python 3.12 or newer, Git, curl and Vulkan. The [workflow](../.github/workflows/upstream-gpui.yml) lists the Ubuntu dependencies. The check selects the highest non-yanked stable GPUI version, verifies the crate checksum and patches its recorded source revision in a temporary workspace. Use `--version 0.3.0` to replay a release or `--prepare /tmp/gpui-review` to inspect the patched sources without building. The destination must be new.

The [scene patch](../patches/upstream/scene.patch) splits layers at each backdrop read. The [wgpu renderer](../patches/upstream/wgpu.patch) limits its opaque prepass to the quads before the next read. On December 24, 2026, Rust 1.101.0 and GPUI 0.3.0 passed all 54 renderer tests on Linux with SwiftShader. In the [pixel test](../patches/upstream/glass_test.rs), stripes moved nine pixels and returned. An opaque sibling touching or crossing the lens left every exposed pixel within three channel levels of its reference. Set `GLASSLOOM_CAPTURE_DIR` to keep the six PNGs.

On December 30, 2026, the [test-only Metal backend](../patches/upstream/metal-test.patch) passed all 50 standalone wgpu tests on an Apple M2 Max with macOS 27.3.1, Xcode 27.3 and Rust 1.101.0. Previously the Mac run passed 49 tests without drawing the glass scene. The additional test asserts Metal adapter selection and renders the same 160 × 96 px scene used for Linux. Two runs produced identical files. This is an offscreen renderer check with programmatic scene changes. It leaves the native Apple window renderer, input, presentation timing and SwiftUI appearance comparisons open.

| Stripe offset | Glass alone | Sibling touches the rim | Sibling covers half |
| --- | --- | --- | --- |
| 0 px | [Initial](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/installation/upstream-0.3.0/metal/glass-0.png) | [Touch](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/installation/upstream-0.3.0/metal/glass-0-sibling-144.png) | [Overlap](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/installation/upstream-0.3.0/metal/glass-0-sibling-80.png) |
| 9 px | [Moved](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/installation/upstream-0.3.0/metal/glass-9.png) | [Touch](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/installation/upstream-0.3.0/metal/glass-9-sibling-144.png) | [Overlap](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/installation/upstream-0.3.0/metal/glass-9-sibling-80.png) |

The pixel at (64, 48) changed from RGB (255, 89, 174) to (255, 85, 107). After adding the green foreground rectangle, every exposed pixel matched the corresponding glass-only image. To repeat on a Metal Mac, run this from the checkout. Omit `--version` to test the latest stable release.

```sh
GLASSLOOM_CAPTURE_DIR="$PWD/target/upstream-frames" python3 scripts/check-gpui --renderer-only --version 0.3.0
```

The [standalone native Metal encoder](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/installation/upstream-0.3.0/native-metal.md) passed 23 tests under Metal API Validation. In the same six scenes it matched all 92,160 pixels from wgpu. A separate test exercised nested clipping, partial opacity, resizing and restoration. The Mac window backend compiled. Run `MTL_DEBUG_LAYER=1 python3 scripts/check-gpui --native-metal --version 0.3.0` for the offscreen comparison. The port currently copies the entire drawable per lens, so live performance needs separate measurement.

The full Linux check also runs the Glassloom library tests and type-checks every example listed in the [Linux manifest](../ports/linux/Cargo.toml). All 52 examples compiled with GPUI 0.3.0. Under Xvfb and SwiftShader, simulated mouse input activated the button once after leaving and re-entering, switched the toggle on, dragged the slider to 80% and selected Far in the picker. The slider also responded to the Right arrow key.

To try a control on a Linux desktop, keep this checkout in place and run the following commands. Substitute `button`, `switch` or `picker` for `slider` to compare interactions.

```sh
scripts/check-gpui --prepare /tmp/gpui-review
cargo +stable run --manifest-path /tmp/gpui-review/glassloom-check/Cargo.toml --example slider
```

Both Linux ports listen for desktop appearance, contrast and reduced motion independently. Turning off a host request keeps the user’s accessibility preference in force. The [desktop replay](../ports/linux/preferences-startup.py) delays the GNOME animation setting, checks the first switch frame and changes contrast and motion while the request is pending.

Run `scripts/check-gpui --desktop` with Xvfb, xauth, headless Sway, D-Bus and Python GObject bindings. Set `GLASSLOOM_GI_PYTHON` if the bindings are outside the system Python. The check replays simulated contacts, mouse and keyboard input through controls, menus, navigation, nested scrolling, tables, playback settings, row actions and text selection. It compares [X11](../scripts/compare-touch-x11) and [Wayland](../scripts/compare-touch-wayland) at 1× and 2× and checks X11 at 1.25× and 1.5× against the recorded outcomes.

For mixed-direction text, each backend checks the physical AT-SPI character bounds against keyboard caret positions at each scale. The comparison across backends uses logical stops, line breaks, ligatures, selections and password masking. This allows fractional scaling to round screen coordinates differently.

The desktop check also exercises Wayland composition at 1× and 2× with a simulated input method. Install the [workflow dependencies](../.github/workflows/upstream-gpui.yml), including grim, the GTK settings portal and AT-SPI. Set `PYTHON` to an interpreter with NumPy and Pillow for pixel comparisons. To inspect a failure, use the build command below and run `scripts/compare-edit-composition-linux --wayland-only /tmp/gpui-review/target/debug/examples`. This keeps the recordings and skips the separate Fcitx sessions.

The standalone X11 port now shares the [input method handshake](../patches/zed-linux-xim.patch) and [candidate positioning](../patches/zed-linux-xim-position.patch) with the pinned adapter. Before the fix, early focus requested a context before XIM opened and Pinyin composition stalled. After the fix, the candidate panel stayed within one point of the marked text across four display scales during toolbar resizing. To repeat the 15-state check at each scale, use the prepared checkout above and install the [Fcitx and XIM dependencies](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/search/README.md#reproduce).

```sh
cargo +stable build --manifest-path /tmp/gpui-review/glassloom-check/Cargo.toml \
  --example adaptive_toolbar --target-dir /tmp/gpui-review/target
scripts/compare-adaptive-toolbar-linux --xim /tmp/gpui-review/target/debug/examples
```

On Wayland, attaching a pointer used to recreate the focused text input. Sway never sent a second focus event, so the next conversion stalled. The standalone adapter now [keeps the keyboard connection](../patches/zed-linux-wayland-keyboard.patch) and [rounds the marked line’s bottom edge](../patches/zed-linux-wayland-anchor.patch) with the same patches as the pinned port.

For the [mixed-text replay](../scripts/compare-edit-composition-linux), install the [Wayland input tools](integration.md#handle-field-input) and use the same checkout. This exercises selection replacement, hidden cursors, wrapping, cancellation, Undo and moving an active conversion between displays.

```sh
cargo +stable build --manifest-path /tmp/gpui-review/glassloom-check/Cargo.toml \
  --example touch_edit --example fixture_pointer --example fixture_ime --target-dir /tmp/gpui-review/target
scripts/compare-edit-composition-linux /tmp/gpui-review/target/debug/examples
```

Physical input under Wayland and X11, live Metal window presentation, D3D11 rendering and package checks remain open. Release builds keep the reviewed GPUI 0.2.2 desktop archive and Linux revision. The [Windows render loop](https://github.com/zed-industries/gpui/blob/v0.3.0/crates/gpui_renderer_d3d11/src/directx_renderer.rs#L417-L476) needs the same opaque prepass check before enabling glass.

<a id="where-this-fits-in-zeds-current-gpui"></a>

## Renderer architecture at Zed revision 36c5ebed

The probe uses a published release so its small patch can be reproduced. The architecture study used Zed commit `36c5ebed`. In that tree, elements request layout, prepaint for geometry and input, then issue paint commands. The scene batches known primitive types. A `canvas` can issue these commands, but the public paint API lacks a general sampler for prior scene pixels. `render_to_image` is a test facility returning CPU pixels. Window-level blur and Windows Mica are separate compositor capabilities. [GPUI](https://gpui.rs/) · [Element lifecycle](https://github.com/zed-industries/zed/blob/36c5ebed81ffafb8593696b29364ec3daaf1ade5/crates/gpui/src/element.rs) · [Window paint API](https://github.com/zed-industries/zed/blob/36c5ebed81ffafb8593696b29364ec3daaf1ade5/crates/gpui/src/window.rs) · [Scene batches](https://github.com/zed-industries/zed/blob/36c5ebed81ffafb8593696b29364ec3daaf1ade5/crates/gpui/src/scene.rs)

| Target | Integration point on the inspected revision | Evidence and remaining test |
| --- | --- | --- |
| macOS | Metal in `gpui_apple`. The inspected `NativeView` composites an opaque native view underneath GPUI and opens a hole for it. A transparent glass view there cannot be assumed to see foreground Metal content. | Actual custom GPUI render and native SwiftUI/AppKit overlays tested on the published GPUI release. The reference overlay sits above its host. Port the material to the standalone Metal renderer and preserve ordering around its opaque-quad prepass. |
| Windows | The pinned GPUI Direct3D 11 renderer now contains an [ordered glass pass](#windows-d3d11) behind a Cargo feature. | Verify physical GPU output, fractional scaling and device recovery. |
| Linux | Wayland and X11 use `gpui_wgpu` on this revision. Sample a texture with the required render/copy/binding usages after closing the preceding pass. Use an intermediate if the presentation surface lacks the needed usages. | The WGSL kernel passed all six offscreen fixtures on Linux software Vulkan. Still run the integrated app on Linux Vulkan under Wayland and X11, including fractional scaling. Desktop blur availability depends on the compositor. |

[Metal renderer at the inspected revision](https://github.com/zed-industries/zed/blob/36c5ebed81ffafb8593696b29364ec3daaf1ade5/crates/gpui_apple/src/metal_renderer.rs) · [Native view composition](https://github.com/zed-industries/zed/blob/36c5ebed81ffafb8593696b29364ec3daaf1ade5/crates/gpui/src/window/native_view.rs) · [D3D11 renderer](https://github.com/zed-industries/zed/blob/36c5ebed81ffafb8593696b29364ec3daaf1ade5/crates/gpui_windows/src/directx_renderer.rs) · [Windows shader targets](https://github.com/zed-industries/zed/blob/36c5ebed81ffafb8593696b29364ec3daaf1ade5/crates/gpui_windows/build.rs) · [wgpu renderer](https://github.com/zed-industries/zed/blob/36c5ebed81ffafb8593696b29364ec3daaf1ade5/crates/gpui_wgpu/src/wgpu_renderer.rs) · [Wayland blur negotiation](https://github.com/zed-industries/zed/blob/36c5ebed81ffafb8593696b29364ec3daaf1ade5/crates/gpui_linux/src/linux/wayland/window.rs)

The portable WGSL material ran offscreen through wgpu on the M2 Max Metal adapter. The test uploads each bare chart and a four-level downsample chain, then compares both material styles against the existing GPUI and native SwiftUI captures. The material MAE against GPUI Metal ranged from 0.14 to 2.52 out of 255 across all six cases. The median clear-glass line difference was 0.00 pt at both chart positions. The original chart measured 4.92/255 against SwiftUI clear and 6.07/255 against SwiftUI regular. These are recorded pixels on the Mac. Linux window integration requires a separate test. [WGSL source](../shaders/glass.wgsl) · [Offscreen test](../scripts/check_wgsl.py) · [Adapter results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/wgsl-results.txt)

Run `python3 scripts/check_wgsl.py` with `wgpu==0.33.0`, NumPy and Pillow. Naga CLI 25.0.0 also validated the shader and emitted SPIR-V and shader-model-5 HLSL source. That HLSL target is newer than Zed's Windows target. The Windows pass adapts those bindings to the older compiler. Hardware results remain open on both desktop ports.

### Windows D3D11

The [GPUI patch](../patches/gpui-0.2.2-glass-d3d11.patch) adds an opt-in Direct3D 11 pass to the pinned 0.2.2 renderer. The [Windows integration guide](integration.md#try-windows-d3d11) covers the feature and the native test. The standalone installer still targets macOS and Linux.

The [quad handler](../ports/windows/renderer/liquid_glass.rs) uses the [same planner as Metal](../patches/glass_region.rs) for up to 32 consecutive glass quads. Ordinary paint ends a run. The [D3D11 pass](../ports/windows/renderer/glass_d3d11.rs) unbinds the render target, copies its current pixels into the base level of an independent texture and builds up to four smaller levels before rebinding the destination. This follows Microsoft's [subresource copy](https://learn.microsoft.com/en-us/windows/win32/api/d3d11/nf-d3d11-id3d11devicecontext-copysubresourceregion) and [mipmap generation](https://learn.microsoft.com/en-us/windows/win32/api/d3d11/nf-d3d11-id3d11devicecontext-generatemips) requirements. A clipped viewport bounds writes while the shader can sample across the clip. The blend factor carries element opacity. Each successive lens sees earlier paint, including earlier lenses. GPUI reuses up to four texture sizes whose combined base area fits in one window. Every pass takes a fresh copy. A resize or device change discards the cache. If allocating a texture fails, only the affected lenses take the solid path.

Ordinary Windows quads and their structured buffer share a 64-byte parameter prefix and a 224-byte stride. Rust checks both at compile time. glslang reflected the same offsets for the GPUI quad shader. The glass pass binds the backdrop at `t0`, a clamped trilinear sampler at `s1` and a 128-byte constant buffer at `b2`. The first 112 bytes hold the material including [reflection and color tuning](integration.md#tune-the-reflection-and-color). The final 16 bytes hold the padded copy origin. The renderer translates both the lens center and pixel position into the texture’s coordinate system and keeps the viewport in window coordinates. Failed initialization logs the error and paints a solid fill until the target is recreated.

The [generator](../scripts/windows-shader.py) uses Naga to translate [the shared material](../shaders/glass.wgsl) into [HLSL](../ports/windows/renderer/glass.hlsl). It replaces descriptor heaps with fixed slots and expands the nine blur samples before translation. The original nested loop translation compiled but rendered solid magenta in the offscreen replay. The switch stripe test caught that failure. The D3D11 path requests `vs_4_1` and `ps_4_1` from D3DCompile. The [Windows workflow](../.github/workflows/windows-glass.yml) checks the generated file against WGSL and runs WARP readbacks for standard, high-contrast and inactive high-contrast glass.

The two pinned GPUI versions install the same [lens and finish types](../patches/glass.rs). Glassloom resolves the profile once per lens. GPUI converts its lengths from points to device pixels and passes the four dimensionless multipliers through unchanged. The desktop quad packs the appearance and layout flags into smaller integers so the finish fits in the original prefix. Metal reads it at byte 48. WGSL and D3D11 use floats 21 through 24, counting from zero, and three padding floats. The [lifted Linux shader](../ports/linux/renderer/lifted.wgsl) reuses the full shader’s reflection functions.

The [offscreen checks](../scripts/check_wgsl.py) vary each multiplier on a flat colored background, compare the fast thumb path to the full shader and check the stored Increase Contrast tonal captures. The [Linux workbench results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/README.md#reflection-and-color) cover actual profile edits and neutral rendering. These tests do not measure a new native Metal build.

#### Windows backdrop copies

The [Windows Server 2022 run](https://github.com/cloakyard/glassloom/actions/runs/49087514440) compared one full-window snapshot per lens to the development renderer on D3D11 WARP. The [test](../crates/glassloom/tests/d3d11.rs) placed 48 pt circles over colored ramps and stripes. In all nine layouts, WARP and [Metal](#sharing-metal-backdrops) chose the same copy counts and areas. With 24 controls, the three controls in each column shared a copy. Adjacent columns still drew in order.

| Drawable | Controls | Copies | Full pixels | Copied pixels | Full median | Planned median |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 960 × 540 | 1 | 1 | 518,400 | 69,120 | 9.69 ms | 3.56 ms |
| 960 × 540 | 8 | 8 | 4,147,200 | 552,960 | 9.78 ms | 4.12 ms |
| 960 × 540 | 24 | 8 | 12,441,600 | 552,960 | 26.99 ms | 10.51 ms |
| 1920 × 1080 | 1 | 1 | 2,073,600 | 207,360 | 7.04 ms | 4.46 ms |
| 1920 × 1080 | 8 | 8 | 16,588,800 | 1,658,880 | 33.17 ms | 15.36 ms |
| 1920 × 1080 | 24 | 8 | 49,766,400 | 1,658,880 | 89.98 ms | 29.01 ms |
| 3840 × 2160 | 1 | 1 | 8,294,400 | 36,864 | 20.20 ms | 10.34 ms |
| 3840 × 2160 | 8 | 8 | 66,355,200 | 294,912 | 98.93 ms | 17.67 ms |
| 3840 × 2160 | 24 | 8 | 199,065,600 | 811,008 | 278.81 ms | 28.02 ms |

A [second Windows run](https://github.com/cloakyard/glassloom/actions/runs/49088817304) after extracting the [shared sampling rules](../patches/glass_sampling.rs) reproduced every copy count, pixel area and error, and all 24 optical images. The [repeat](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/windows/warp/regions/repeat/snapshots.json) took 113.36 → 44.09 ms with 24 controls at 1080p and 389.12 → 54.93 ms at 4K. Host load varies between runs, so only compare the two paths within a run.

The [measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/windows/warp/regions/snapshots.json) include upload, mip generation, drawing and CPU readback. They exclude planning and presentation. After warming both paths, the test alternated which ran first in six pairs. Each repeat reproduced its own pixels exactly. These are software rendering times on a [hosted runner](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/windows/warp/regions/environment.json). Hardware frame latency remains open.

The largest RGB change from the full-window reference was 1/255. Mean absolute error per channel, normalized by the number of changed pixels in the reference, stayed below 0.00056/255. Alpha matched exactly. At 1.5× a separate stack included a clipped half-opacity circle, group shadow, reflective button and minifying switch thumb. Both paint orders required four copies. The 960 × 720 target used 299,008 of 2,764,800 source pixels. At 959 × 719 neither dimension permits cropping while keeping mip samples aligned. Both full-window comparisons matched exactly.

All 18 chart readbacks and six moving button strips matched the previous Windows pixels. The [test log](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/windows/warp/regions/warp.txt) covers both the optical tests and the shared planner. Run `python3 scripts/verify-windows-snapshots.py` to compare the saved schedules and recalculate medians.

#### What ran on the Mac

The GNU Windows target passed Cargo checks for the library, public API fixture, surface example and [WARP test](../crates/glassloom/tests/d3d11.rs), with glass both enabled and disabled. A clean preparation and an upgrade produced identical renderer sources. On Windows Server 2022 build 20348, the Windows shader compiler built both shader-model-4.1 stages. The WARP test read the results of two stacked draws and checked scissored output, half opacity and three target allocations.

For the optical comparison, glslang 16.7.0 compiled the HLSL stages to SPIR-V. WebGPU ran them on Apple M2 Max Metal. Both appearances passed 12 ordered frames at 1× and 1.5×, with worst mean errors of 0.03 and 0.06 out of 255 against the offscreen reference. HLSL and WGSL reported the same scores at the printed precision. A second HLSL run reproduced the exported crops byte for byte.

The table compares the Metal-hosted HLSL replay at 2× with SwiftUI. Each entry is the mean absolute RGB channel difference out of 255. The interior excludes the foreground label and the outer two points. Frosted uses the thick-material composition over Regular. Regular now has the largest rim error on these steps.

| Treatment | Light interior | Light rim | Dark interior | Dark rim |
| --- | ---: | ---: | ---: | ---: |
| Clear | 0.93 | 8.00 | 0.93 | 8.00 |
| Regular | 4.10 | 11.56 | 3.78 | 11.79 |
| Frosted | 3.86 | 11.23 | 3.25 | 8.33 |

[Light results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/windows/offscreen/light/results.txt) · [Dark results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/windows/offscreen/dark/results.txt) · [Crops and scores](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/windows/offscreen)

After editing `shaders/glass.wgsl`, run `python3 scripts/shaders.py` to regenerate the D3D11 and WebGL 2 shaders together. The [generator](../scripts/shaders.py) also supplies the compiler version to CI. Install it with `cargo install naga-cli --locked --version "$(python3 scripts/shaders.py --naga-version)"`.

For an offscreen comparison, install glslang and the Python dependencies from the WGSL comparison. The last command regrades the archived pairs without a GPU.

```sh
python3 scripts/shaders.py --check
python3 scripts/check_wgsl.py --hlsl evidence/macos --export-steps target/windows-study/light
python3 scripts/check_wgsl.py --hlsl reference/fixtures/macos/dark --export-steps target/windows-study/dark
python3 scripts/verify-windows.py target/windows-study
python3 scripts/verify-windows.py evidence/windows/offscreen --check-recorded
```

#### Native Windows readback

The [Windows runner](https://github.com/cloakyard/glassloom/actions/runs/48271945710) uploaded the original light and dark backdrops to a BGRA8 D3D11 target. WARP sampled the production pass’s mipmaps and returned the following differences from the original SwiftUI captures. The mask, geometry and scale match the Metal-hosted test above. The smallest interior error was Clear in both appearances. Regular had the largest dark rim difference. [Readback archive](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/windows/warp)

| Treatment | Light interior | Light rim | Dark interior | Dark rim |
| --- | ---: | ---: | ---: | ---: |
| Clear | 0.93 | 8.00 | 0.93 | 8.00 |
| Regular | 3.85 | 11.67 | 3.92 | 11.83 |
| Frosted | 3.83 | 11.24 | 3.14 | 8.38 |

A [second Windows run](https://github.com/cloakyard/glassloom/actions/runs/48272422491) reproduced all six PNGs byte for byte. It also opened the GPUI surface example at 96 DPI, enlarged the 370 × 180 client area to 450 × 220 and restored it. The Clear capsule kept the warm stripe visible. Its opaque counterpart returned RGB (229, 233, 235) on both sides of the stripe. The builds differed at 15,481 pixels within the capsule bounds. In each build the pixels there stayed identical through both resizes. GPUI reported Microsoft Basic Render Driver 10.0.20348.5756 on Hyper-V. Physical GPU timing, fractional display scaling and device recovery remain open. [Captured windows, adapter and pixel measurements](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/windows/surface)

The [updated WARP run](https://github.com/cloakyard/glassloom/actions/runs/49068128200) reproduced the same six standard-contrast PNGs byte for byte and added twelve high-contrast readbacks at 2×. Active frames use the held-out steps. Inactive frames use the color chart, which also informed the fit. These are software D3D11 measurements. The [recorded scores](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/windows/warp/summary.json) can be checked with `python3 scripts/verify-windows.py evidence/windows/warp --warp --contrast --check-recorded`.

| High-contrast surface | Light interior | Light rim | Dark interior | Dark rim |
| --- | ---: | ---: | ---: | ---: |
| Active Clear | 3.55 | 8.19 | 3.55 | 8.19 |
| Active Regular | 2.92 | 9.60 | 1.07 | 6.09 |
| Active Frosted | 2.60 | 8.56 | 1.20 | 5.57 |
| Inactive Clear | 1.58 | 3.52 | 1.75 | 2.86 |
| Inactive Regular | 1.36 | 7.49 | 0.81 | 2.59 |
| Inactive Frosted | 0.83 | 5.62 | 0.64 | 2.30 |

### Linux software Vulkan

The same WGSL passed both materials on all three recorded backdrops in an ARM64 Debian container using Mesa llvmpipe through Vulkan. Against SwiftUI, the clear and regular interiors of the original chart scored 5.09 and 5.97 per 255. The largest difference against live GPUI Metal across the six cases was 2.57/255. Median clear transect error against Metal was 0.00 pt in both positions. These tests exercise shader execution using the captured Mac backdrop as input. Rendering a Linux window, sampling Linux GPUI layers and measuring hardware performance are separate milestones. [Linux output and environment](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/wgsl-results.txt)

From the repository root, reproduce the software-rendered run with Docker.

```sh
docker build -t glassloom-vulkan - < scripts/vulkan.Dockerfile
docker run --rm --network none \
  -v "$PWD/scripts:/study/scripts:ro" -v "$PWD/shaders:/study/shaders:ro" \
  -v "$PWD/reference/groups:/study/reference/groups:ro" \
  -v "$PWD/evidence:/study/evidence:ro" glassloom-vulkan
```

### Ordered GPU backdrop feasibility

The portable test also draws a moving color stripe into a GPU render target, ends that pass, copies a snapshot and builds four mip levels on the GPU. The glass pass loads the existing target and clips through the lens. A later opaque rectangle crosses its center. The test checks the unchanged pixels outside the clip, exact foreground color, and the visible lens against an independent upload of the expected backdrop. Five strengths ran at each of 1× and 1.5×. Worst mean error was 0.03/255 on M2 Max Metal and 0.06/255 on Linux software Vulkan. Integration with the GPUI window renderer, shared group capture and device recovery remain open. [Ordering fixture](../scripts/ordered_scene.py) · [Linux results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/wgsl-results.txt)

### Live Linux GPUI windows

The pinned Zed workspace now accepts an ordered backdrop primitive. A frame with glass uses the window texture when readable, with a reusable color texture as a fallback. At each lens the renderer finishes all earlier paints, copies the part of the color texture that the lens can sample, generates the corresponding mip regions on the GPU and draws through the current content mask. Later elements then draw into the same color target. Restricting the opaque-quad depth prepass to each interval keeps a later opaque sibling out of the sampled backdrop. A frame without glass draws directly to the presentation view.

The test uses the Rust chart shared with the macOS probe. Each compositor runs one interactive window through a moving chart, a held-out tonal pattern, strength changes, a half-clipped lens, a solid foreground stripe, two overlapping lenses and a round-trip resize. It also draws the same 20 pt foreground label and the depth annotation beneath the glass for comparisons with SwiftUI. The foreground uses Nimbus Sans on Linux and the system font on macOS.

At 1× and 2×, the X11 and Wayland captures matched over the entire client area for each of the 18 states. Clear depends on activation. During bring-up, removing the only virtual keyboard between keypresses made Clear appear more diffuse on Wayland. Keeping the seat's keyboard attached reproduced the active SwiftUI capture conditions and resolved the discrepancy without changing the material.

The comparison aligns the capsule centers, excludes the central text region from the material score and reports the outer two logical pixels separately. At 1× it downsamples the recorded 2× SwiftUI fixture. Frosted uses the project's SwiftUI thick-material composition over Regular. The headless display servers presented real windows through Mesa llvmpipe on Linux ARM64. Hardware frame time, compositor effects outside the app window and device-loss recovery remain open. [Specimen sheet](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/windows/native-comparison.png) · [Per-frame hashes and measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/windows/results.json)

On the labeled tonal steps at matched 2× scale, the live Linux windows scored as follows. Values are mean absolute error per RGB channel from 0 to 255.

| Appearance | Material | Outer 2 pt rim |
| --- | ---: | ---: |
| Clear | 2.09 | 8.55 |
| Regular | 4.45 | 11.57 |
| Frosted composition | 4.21 | 11.43 |

On the two contour chart positions, Regular's material error is 10.05 and 9.34. The [capsule comparison](#regular-capsule-calibration) records the before and after at two sizes. The native control uses platform typography. Additional controls need independent comparisons.

### Linux backdrop copies

The Linux renderer starts with the [optical bounds shared with Metal and D3D11](../patches/glass_sampling.rs). A single active Regular capsule bends its rays inward by at most one cap radius. It still needs room for blur, the keyline and filtering. A minifying thumb can sample outside the control and retains the wider margin. Linux keeps the full texture dimensions and updates a rectangle within each mip level.

#### Ordered glass batches

Within a run of glass controls, the [renderer](../ports/linux/renderer/liquid_glass.rs) can copy a shared area and refresh just the pixels an earlier lens changed. It checks the cost at each blur level before combining copies. Distant controls can share render passes while keeping separate copies. An intervening paint always ends the batch. For equal-size Regular groups, the copy margin accounts for the shader’s inward ray, outward reflection and exterior shadow.

Run the [comparison](../ports/linux/examples/backdrop_regions.rs) from the repository root on Linux with Vulkan.

```sh
./scripts/prepare-linux
cargo run --locked --manifest-path ports/linux/Cargo.toml --example backdrop_regions -- --batches 24
```

Two runs on Mesa llvmpipe matched the previous per-lens copies pixel for pixel in **520 frame pairs**. Each run alternated the drawing order of the two methods over ten layouts, with two warmups and 24 measured frames per layout. The mixed scene changes clips, scale, opacity and paint order across 39 lenses. The table shows work per measured frame at 2×.

| Layout | Pixels copied before → after | Fewer filtered pixels | Render passes before → after |
| --- | ---: | ---: | ---: |
| 1080p · eight spaced controls | 267,168 → 267,168 | 0% | 40 → 5 |
| 1080p · three shared rows of eight | 1,336,320 → 747,762 | 43.95% | 15 → 15 |
| 4K · 24 individual controls | 788,480 → 596,400 | 23.77% | 120 → 110 |
| 4K · three shared rows of eight | 1,308,672 → 731,982 | 43.94% | 15 → 15 |

The probe reports CPU encoding and optional Vulkan timestamps separately. Median Vulkan time for the spaced controls fell from 20.36 to 6.76 ms and from 19.40 to 6.84 ms. The shared 4K scene varied from 39.01 to 43.48 ms in the first run and from 29.33 to 26.05 ms in the repeat. These are offscreen software measurements. Display latency and hardware GPU performance remain open.

#### Snapshot size and recovery

A new Linux snapshot includes only the mip levels needed by the current lenses. At 3840 × 2160, Vulkan reported **31.64 MiB** for the base level of an isolated BGRA8 snapshot and **42.15 MiB** for all five levels. A Clear scene that reads only the base level saved 24.9%. Reducing frost reuses the deeper allocation until the window changes size or the last lens closes.

To compare this path with a full five-level render on Linux, run the following from the repository root.

```sh
./scripts/prepare-linux
cargo run --locked --manifest-path ports/linux/Cargo.toml --example backdrop_regions -- --lifecycle
```

All 800 frames matched pixel for pixel over 100 cycles on Mesa llvmpipe (software Vulkan). Each cycle changes frost, rotates the backing dimensions, switches between direct and intermediate rendering, then releases the images. Live Vulkan allocations returned to the same idle count and byte total after every cycle. These figures exclude unused allocator capacity and other process memory. Physical GPU memory and presentation time remain unmeasured.

In a moving slider and panel scene the panel copy shrank at all 128 positions. The slider thumb’s copy stayed unchanged. The table counts base pixels for both controls per frame, averaged over 32 draws per size. The last column compares the two local copies with each other.

| Window | Scale | Previous pixels | Current pixels | Reduction |
| --- | ---: | ---: | ---: | ---: |
| 360 × 200 | 1× | 74,880 | 57,600 | 23.08% |
| 720 × 400 | 2× | 247,040 | 143,616 | 41.87% |
| 1280 × 720 | 1× | 103,936 | 50,176 | 51.72% |
| 1920 × 1080 | 2× | 342,400 | 147,328 | 56.97% |

Both the [first run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/regions/inward/regions.json) and [repeat](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/regions/inward/repeat/regions.json) on Mesa llvmpipe matched the full reference in all 399 image comparisons. At 1080p the local copy with a final blit took a median 8.84 and 9.04 ms. Direct rendering took 5.08 and 5.00 ms. These clocks include queue completion and exclude display presentation. [Earlier bounds](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/group-color/regions/regions.json)

The [probe](../ports/linux/examples/backdrop_regions.rs) draws a third control over two fresh paints at 1×, 1.5× and 2×. A tall vertical button uses its long dimension for horizontal contrast samples. For this combination the renderer reads the full backdrop. Replaying the previous bounds for this button at 721 × 401 changed 24,684 channel values on trial 27. With the full backing area the difference was zero.

#### Initial local copy measurements

For a 29 × 22 pt slider thumb and a 280 × 44 pt panel in a 1920 × 1080 window, the [Linux renderer](../ports/linux/renderer/liquid_glass.rs) copied 91.74% fewer pixels per draw. Each lens still samples everything painted before it. The textures keep their full dimensions so neighboring surfaces, content masks and shader coordinates work as before.

The renderer starts with the entire lens, even when only a sliver is visible. Buttons sample the center and both ends to choose their contrast. The bounds include the maximum refraction, blur and contrast offsets, then an extra texel on each side at the coarsest mip for bilinear filtering. Projecting that rectangle back through each finer level with outward rounding covers odd dimensions and one-pixel axes. The base copy uses the resulting rectangle. Each downsampling pass draws only inside its own rectangle. This first optimization kept the color texture and the final full-window blit.

The [Vulkan probe](../ports/linux/examples/backdrop_regions.rs) alternated which path ran first, using the same textures for both. After four warm-up pairs it timed 32 pairs at each size, cycling through 12 thumb positions on a solid background. A second process repeated the experiment. The local copy finished sooner in 254 of 256 pairs.

| Window in pixels | Scale | Mean reduction in pixels copied | Median ms, full → local | Repeat, ms | Faster pairs |
| --- | ---: | ---: | ---: | ---: | ---: |
| 360 × 200 | 1× | 48.00% | 4.54 → 3.64 | 4.69 → 3.83 | 63/64 |
| 720 × 400 | 2× | 57.11% | 5.67 → 4.62 | 5.94 → 4.90 | 63/64 |
| 1280 × 720 | 1× | 94.36% | 6.73 → 5.02 | 7.04 → 5.35 | 64/64 |
| 1920 × 1080 | 2× | 91.74% | 10.12 → 7.34 | 10.38 → 7.37 | 64/64 |

These are offscreen times on Mesa llvmpipe in a Linux ARM64 container. They cover command encoding, a clear, both lenses, the final blit, submission and waiting for completion. GPUI layout and compositor presentation are outside the timer. Physical GPU performance and input-to-display latency remain open. [First run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/regions/first/summary.json) · [Raw samples](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/regions/first/regions.json) · [Repeat](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/regions/repeat/summary.json) · [Repeated samples](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/regions/repeat/regions.json)

Each process separately checked all channels after each of two successive lenses on 16 patterned scenes at six sizes. All 192 image pairs matched in each run, including overlaps, narrow clips and inactive glass. The [live window comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/regions/windows.json) matched 198 of 200 archived RGB hashes. The shifted chart differed from the earlier dark archive at 1× on both X11 and Wayland. Rebuilding the original renderer at `4d65803` and replaying those two windows matched the new renderer in all 52 frames. The archive difference predates this optimization. All recorded SwiftUI scores stayed unchanged.

The [original](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/regions/slider/before) and [optimized](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/regions/slider/after) renderers passed 32 slider drags in total across both themes, display servers and scales. Neither reproduced the [delayed Wayland drag](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/slider/linux/late/dark/wayland-1/motion.json) seen during a concurrent build. That case remains open.

Run the first command with Docker for a new measurement. The second checks the recorded comparison. The last runs the portable test suite.

```sh
./scripts/compare-linux --regions
python3 scripts/verify-regions.py evidence/performance/regions/inward --direct --ordinary --finish --sampling --check-recorded
./scripts/check-preview
```

### Direct Linux rendering

The [Linux window patch](../patches/zed-linux-direct-glass.patch) requests copy access only when the surface advertises it. Each frame uses the actual texture’s usage flags. With copy access, glass reads earlier paints from that frame and draws back into it. The renderer retains only the backdrop between frames. A render-only window still gets its own color texture and a final full-window draw. Changing size, format or copy access rebuilds the cached target.

The [first run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/direct/first/regions.json) and [repeat](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/direct/repeat/regions.json) rendered the same moving thumb and panel as the earlier study. Each process warmed up four times, then timed 32 sets of three draws per size. The order rotated through all six permutations. Every draw waited for the queue to finish. The two local-copy methods differ only in where the scene is painted and whether it needs a final copy.

| Window in pixels | Local → direct, median ms | Repeat, ms | Direct faster | RGBA8 scene saved |
| --- | ---: | ---: | ---: | ---: |
| 360 × 200 | 3.66 → 3.21 | 3.68 → 3.27 | 63/64 | 0.27 MiB |
| 720 × 400 | 4.57 → 3.83 | 4.61 → 3.91 | 64/64 | 1.10 MiB |
| 1280 × 720 | 5.18 → 3.60 | 4.95 → 3.50 | 63/64 | 3.52 MiB |
| 1920 × 1080 | 7.49 → 4.58 | 7.25 → 4.40 | 64/64 | 7.91 MiB |

Direct rendering finished sooner in 254 of 256 comparisons. The byte counts describe the omitted texture at four bytes per pixel, before driver alignment. These Mesa llvmpipe results measure serialized offscreen work. The input and presentation queues still need separate measurement on physical GPUs.

Each run compared every channel after each lens against full snapshots. All 192 comparisons matched for the intermediate scene, its final copy and direct output. All 200 [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/direct/light/windows.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/direct/dark/windows.json) X11 and Wayland captures matched the previous renderer’s RGB hashes. Its [light baseline](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/direct/light/bounded-windows.json) and [dark baseline](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/direct/dark/bounded-windows.json) are kept with that renderer revision. The material and rim differences from SwiftUI stayed unchanged. The live replays also matched 48 recovered frames against their moving controls. Both the checkout and the [temporary Cargo registry build](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/direct/registry.txt) matched all 56 resting slider images against the pinned preview.

The [two-CPU slider replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/direct/slider/summary.json) ran eight light-mode windows at 2× on llvmpipe. X11 and Wayland each ran the fallback followed by direct drawing, then reversed the order. The test pinned the app, compositor and capture tools to the same two virtual CPUs. Each window replayed cancellation and an outside release, then eight alternating 100 pt drags while pressed. Screenshots started near 32, 60, 155, 205 and 440 ms after the final move. The [traces](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/direct/slider/forward/wayland/direct/motion.json) include both ends of each capture interval.

All 64 drags reached the target within 1 pt in all five samples, with 36 identical pairs of held and released images. At the measured horizontal cut the direct thumb stretched to 27 pt, recoiled to 23 pt and settled at 25 pt while held. The intermediate path reached 26–27 pt before the same recoil. Both paths retained keyboard focus and the correct accessible value. Restricting CPU affinity did not reproduce the delays seen during concurrent builds. A screenshot interval cannot establish the exact presentation time.

A dark-mode repeat measured stretch and recoil in all 64 drags. Two leftward reversals on X11 were 12.5 pt short at the first sample, one on each rendering path. Both reached the target by the second sample, and all 36 held and released endpoint pairs matched. The 64 drags used a mouse pointer on software Vulkan. The native touch reference is the separate iPhone simulator recording. [Dark replay and per-drag widths](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/direct/slider-dark/summary.json) · [SwiftUI touch comparison](#liquid-glass-behavior-coverage)

Run `./scripts/compare-linux --slider --load` for a fresh replay and [the archived replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/scripts/check-preview) to regrade the recordings. The [grader](../scripts/verify-slider-load.py) counts early misses independently of late endpoint checks. The ordinary slider test still rejects any missed sample.

### Drawing surface recovery

On macOS 27.3.1 (26C91), the renderer sets the Metal layer’s opacity from the GPUI window background and invalidates the previous presentation receipt if the clear alpha changes. The [scripted replay](../src/recovery.rs) checks that an initially opaque window rejects the AppKit background helper, accepts it after switching to transparent and rejects it again after returning to opaque. Each replacement must retain its predecessor’s opacity. On the M2 Max at 2× in Aqua and Dark Aqua, all [12 recovered frames](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/renderer/recovery/opacity/results.json) matched the corresponding Glassloom control pixel for pixel.

The expanded replay on the same Mac checked [24 replacements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/renderer/recovery/backgrounds/results.json), including eight with blur active. All matched the moving controls exactly. The probe checked for one active, full-size AppKit effect view beneath the Metal host during blur, including after resize, and verified its removal on return to plain transparency. SwiftUI differences are reported separately.

The chart covers the entire window and can hide a stale clear color. A second scene leaves the center unpainted, draws a blue stripe and waits for the window to idle. In the [original Aqua capture](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/renderer/recovery/backgrounds/before-light), both opacity flags changed correctly but the center stayed black at alpha 255 until a forced redraw cleared it to 0. [Metal now requests a presentation](../patches/gpui-0.2.2-metal-background-redraw.patch) of the retained scene on a clear alpha change. At the 450 ms sample in [Aqua](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/renderer/recovery/backgrounds/light) and [Dark Aqua](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/renderer/recovery/backgrounds/dark), the transparent center reached 0 without a forced redraw, the stripe stayed opaque and restoring opacity returned the center to 255. These scripted, window-only captures do not measure compositor latency or the blur of content behind the window.

The [pacing tests](../patches/glass_pacing.rs) cover a missing drawable or an unsuccessful encode after the one-second refresh boost has expired. A clear alpha change allows one retry on the next display callback. A successful encode cancels the request, including when another dirty frame already supplied the new clear. A second failure ends the request without polling an idle window.

An isolated probe build returned `None` on the first drawable request after each clear alpha change and used Metal normally for the retry. The [replay log](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/renderer/recovery/backgrounds/retry.txt) records five retries per appearance, including both idle transitions. All ten retries encoded successfully and all 84 captured frames matched the clean replay byte for byte in RGBA. This simulated an acquisition failure. A physical device reset remains untested.

A window can survive the loss of the surface it draws into. The [Mac replay](../scripts/compare-recovery) asks the same NSView for a new CAMetalLayer, installs it, and checks that the old layer is detached. The replacement keeps the Metal device, size, scale, buffering limit and framebuffer access. GPUI retires the cached backdrop. A fresh drawable must show a different chart position without any further input. The probe tests both directions at 700 × 364 pt, at 804 × 404 pt with two buffers, and after returning to the original size and three buffers.

On Linux the development fixture injects the wgpu `Lost` acquisition result. GPUI drops the real surface, makes a new one from the same native window and instance, and retries the same scene once. The underlying device stays alive. The renderer keeps the selected alpha mode, atlas and offscreen glass target. The render pass checks the actual texture dimensions before reusing that target. On `dev`, `Outdated` and `Suboptimal` reconfigure the existing surface and retry the same scene once. The probe obtains a real drawable for `Suboptimal` and drops it before reconfiguration. The fault trigger belongs to the development dependency and is absent from the installed application build.

The first X11 attempt reported success but the [1×](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/renderer/recovery/first/x11-1/initial-recovered-a.png) and [2×](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/renderer/recovery/first/x11-2/initial-recovered-a.png) captures exactly matched the previous position. Requesting another redraw alone reproduced the failure. The working version preserves the selected surface alpha mode instead of interpreting every non-opaque mode as transparent. In a separate X11 1× comparison with that fix in place, the median time inside the recovery draw call across six replacements was 112.30 ms when [rebuilding the glass target](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/renderer/recovery/discard.log) and 11.23 ms when [retaining it](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/renderer/recovery/retained.log). This includes CPU encoding and submission and does not measure time to screen. The timing comparison uses one run per configuration on software Vulkan.

| Replay | Replacements | Recovered frames matching their own control |
| --- | ---: | ---: |
| [Metal](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/renderer/recovery/metal/results.json), 2×, Aqua and Dark Aqua | 12 | 12 |
| [Linux light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/renderer/recovery/linux/light/results.json), X11 and Wayland at 1× and 2× | 24 | 24 |
| [Linux dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/renderer/recovery/linux/dark/results.json), same configurations | 24 | 24 |

The [grader](../scripts/verify-recovery.py) requires changed pixels behind the lens between chart positions, matching window sizes and exact RGB equality after replacement. Linux adds two overlapping lenses and a foreground marker in the larger window. Its archived window logs retain fixture and recovery lines, and adapter logs retain the device and driver fields. On the M2 Max at 2×, the mean absolute error against the six corresponding SwiftUI Regular frames was 5.95/255 inside the material and 18.11/255 at the rim in light mode, and 5.53 and 12.87 in dark mode. The central label is excluded from the material score. Matching the pre-loss image preserves those optical differences.

With ordered glass batches enabled, the Linux replay also injected `Lost`, `Outdated` and `Suboptimal` before resize, after resize and after restoring the original size. All 144 first frames matched their controls across X11 and Wayland, light and dark appearances and 1× and 2× scales on llvmpipe. A physical GPU reset, suspend and resume, hardware Vulkan and Windows remain separate work.

### Dark Aqua calibration

The initial held-out tonal-step capture showed how much the fixed light formula missed in Dark Aqua. The follow-up used system SwiftUI Regular and the project's existing Frosted composition, in an active 2× window on the same M2 Max and macOS 27.2.1 build 26B131. The fit used the original contour chart and a new 225 pt black-to-white ramp. The shifted chart and six tonal steps remained independent checks. [Original mismatch](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/dark/before) · [Calibrated captures](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/dark)

The ramp showed a curved brightness response. At one sample row, native Regular mapped input levels 8, 122 and 247 to approximately 42, 127 and 172. Frosted mapped the same inputs to 47, 81 and 103. The two shaders now combine blurred and sharp color with a quadratic term in blurred luminance. Each dark preset also has its own directional rim intensity. Clear keeps its measured optical response, and strength interpolates through all three anchors. The optional SciPy fitting script reproduces the coefficients with `python3 scripts/fit-dark.py evidence/macos/dark`. [Fit and sampling geometry](../scripts/fit-dark.py)

| Dark 2× tonal steps, MAE / 255 | Metal material before | Metal material at initial fit | Metal rim at initial fit | Current Linux material | Current Linux rim |
| --- | ---: | ---: | ---: | ---: | ---: |
| Clear | 4.65 | 1.05 | 7.99 | 2.09 | 8.55 |
| Regular | 66.99 | 3.59 | 13.89 | 4.24 | 12.32 |
| Frosted composition | 133.03 | 3.08 | 8.42 | 3.54 | 8.68 |

The original dark Metal fit measured 5.81 on the shifted chart. The latest software Vulkan run measured 11.08 there at 2×. Regular's rim has the largest remaining error on the tonal steps. The macOS sweep exercised all 21 recorded strengths in both appearances. GPUI owns the glass background. The host control chooses the foreground color, as shown by the white specimen label in Dark Aqua. [Native verification](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/dark/native-results.txt) · [Linux comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/windows/dark/native-comparison.png)

Each Linux dark run starts with a light window, switches the real settings portal to dark, renders all 18 cases and restores light. The suite compares the round-trip pixels and requires identical Wayland and X11 frames at each scale. The 80 dark-suite captures include those transition frames. All 72 light-suite captures reproduced their previous client-area hashes on the measured Mesa software Vulkan adapter. The [desktop contrast replay](#linux-desktop-contrast) covers the separate high-contrast path. Physical GPU timing remains open. [Linux dark measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/windows/dark/results.json)

### Window activation

On macOS 27.2.1 build 26B131, a second titled AppKit window took keyboard focus while the probe app stayed active. The original fixture lost both key and main status. ScreenCaptureKit captured only that fixture before, during and after the transition. The same SwiftUI hosting view stayed mounted through each triplet. Each frame records AppKit key/main status, app activation, appearance, scale and accessibility settings.

SwiftUI softened Clear sharply on losing focus and removed most of its bright edge. Regular and the Frosted composition also changed. The former GPUI treatment retained the edge and left the center of Regular and Frosted unchanged. The original activation fit sampled the unbent backdrop with blur radii of 18, 12 and 32 pt at the three anchors. The [current surface calibration](#linux-desktop-contrast) retains those radii and adds displacement. The original chart and grayscale ramp supplied the color fit. The separate tonal steps below test that fit. [Fitting script](../scripts/fit-inactive.py) · [Previous measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/activation/before/results.json)

| Inactive 2× tonal steps | Previous Metal interior MAE | Calibrated Metal interior MAE | Calibrated Metal outer 2 pt rim MAE |
| --- | ---: | ---: | ---: |
| Aqua Clear | 19.36 | 4.42 | 13.61 |
| Aqua Regular | 11.87 | 2.93 | 8.41 |
| Aqua Frosted composition | 8.10 | 2.47 | 7.04 |
| Dark Aqua Clear | 40.19 | 4.81 | 13.62 |
| Dark Aqua Regular | 7.98 | 3.08 | 8.23 |
| Dark Aqua Frosted composition | 5.88 | 3.29 | 6.07 |

Errors are mean absolute RGB channel differences out of 255. The material mask excludes the foreground label and outer rim. The Clear rim remains the largest error on these tonal steps. [Aqua captures](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/activation/light.png) · [Dark Aqua captures](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/activation/dark.png) · [Full results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/activation/results.json)

The macOS suite recorded 67 frames per appearance, including all 21 strengths while the window was inactive. GPUI restored its key material in both masks across every preset and scene. The Linux suite transferred actual keyboard focus between the GPUI and GTK clients under X11 and Wayland. The 96 light and 104 dark captures matched across compositors at each scale. All 152 previously recorded client frames retained their RGB hashes. At 2×, inactive Dark Clear scored 4.88/255 in the interior and 13.50/255 at the rim on Mesa software Vulkan. Physical Vulkan hardware remains a separate measurement. [Linux light results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/windows/results.json) · [Linux dark results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/windows/dark/results.json)

### Switching to another app

We kept each specimen mounted while the probe gave focus to a sibling window, took it back, yielded foreground activation to a separate AppKit process and took it back again. ScreenCaptureKit recorded only the probe window. Every frame records which process owned the foreground alongside the AppKit key, main and application-active flags. The foreground companion exited with the probe. [AppKit cooperative activation](https://developer.apple.com/documentation/appkit/nsapplication/yieldactivation(to:))

On the M2 Max at 2×, all 182 Aqua and Dark Aqua frames passed. Within each renderer, every RGB channel in the settled capsule, including its label and rim, was identical for the two ways of losing focus. This held for Clear, Regular and the Frosted composition over both the chart and the tonal steps. Returning to the foreground restored the key-window interior and rim exactly. All 21 strengths remained distinct while the probe was in the background. The existing inactive treatment covers both transitions on the measured build. [Aqua comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/app-switch/light.png) · [Dark Aqua comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/app-switch/dark.png) · [Measurements and focus conditions](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/app-switch/results.json)

### Contrast measurements

The macOS probe reads Increase Contrast from `NSWorkspace` and observes `colorSchemeContrast` inside the SwiftUI view that draws each capsule. It records the window appearance and GPUI's light or dark choice separately. On the test Mac with Increase Contrast off, asking AppKit for the high-contrast dark appearance name resolved to ordinary Dark Aqua. Selecting that name alone cannot establish an increased-contrast baseline on this build. [SwiftUI contrast environment](https://developer.apple.com/documentation/swiftui/environmentvalues/colorschemecontrast) · [AppKit appearance matching](https://developer.apple.com/documentation/appkit/nsappearance/bestmatch(from:))

The standard run passed 45 captures in each appearance on macOS 27.2.1 at 2×. Every SwiftUI specimen reported standard contrast, and GPUI selected the expected color scheme in both windows. On the Dark Aqua tonal steps, GPUI's interior error against SwiftUI was 4.65/255 for Clear, 3.59/255 for Regular and 3.26/255 for the Frosted composition. [Standard scores](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/contrast/standard/results.json) · [Aqua conditions](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/contrast/standard/light-conditions.json) · [Dark Aqua conditions](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/contrast/standard/dark-conditions.json)

With Increase Contrast enabled in System Settings, the same M2 Max produced another 45 frames per appearance. Both macOS and the mounted SwiftUI views reported increased contrast. Reduce Transparency and Reduce Motion were off in both runs. The probe stayed in a key, frontmost window at 2×. GPUI selected the correct appearance in all frames. Before the renderer correction, comparing standard and increased captures within GPUI gave an exact match for every RGB channel inside every measured capsule. SwiftUI darkened Clear in both appearances. Regular and the Frosted composition became lighter in Aqua and darker in Dark Aqua. [Aqua comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/contrast/increased/light-contrast.png) · [Dark Aqua comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/contrast/increased/dark-contrast.png) · [Paired measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/contrast/increased/results.json)

| Held-out tonal steps | SwiftUI interior change from standard | Original GPUI interior error against increased SwiftUI | Predicted interior error after color fit |
| --- | ---: | ---: | ---: |
| Clear, either appearance | 96.64 | 99.18 | 3.54 |
| Aqua Regular | 37.45 | 36.78 | 2.96 |
| Aqua Frosted composition | 25.63 | 22.20 | 2.60 |
| Dark Aqua Regular | 78.88 | 80.85 | 7.72 |
| Dark Aqua Frosted composition | 46.75 | 49.30 | 1.25 |

Each value is a mean absolute RGB channel difference out of 255. The offline fit estimates a slope and offset from the interior of the original chart for each material and appearance. It then applies those coefficients to captured GPUI material pixels on the held-out steps and, for Clear and Regular, a shifted chart. Foreground text stays outside both the fit and its score. The Clear rim still scored 19.10/255 on the steps after the predicted correction. [Fit script](../scripts/fit-contrast.py) · [Coefficients and held-out scores](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/contrast/increased/material-fit.json)

### Adaptive labels on Metal

On macOS 27.3.1 (26C91), M2 Max at 2×, the [label probe](../reference/luminance-metal.rs) used a hidden GPUI window, standard contrast and transparency. It exercised active and inactive states in both appearances, five strengths, grayscale and color fields, split backgrounds, backing layers and opaque fallback. Reproduce with `python3 scripts/check-metal-luminance.py target/labels --keep`, then `python3 scripts/check-metal-luminance.py target/adaptive --adaptive-against target/labels`. This run used an optimized build of that probe.

With complete backdrop samples, all 9,940 cases per setting cleared 4.5∶1. Minimum contrast was 4.54∶1 with standard glass and 4.61∶1 with global adaptation. All 12,640 local opt-outs reproduced their standard crops exactly. Supplying only the left color of a split failed 618 of 2,700 cases with standard glass and 482 with adaptation. Provide samples from both sides of the label. These stationary measurements leave moving boundaries unverified.

### Live Metal contrast

Metal now applies the contrast correction inside the glass fragment pass. It interpolates the three calibrated presets at the requested strength, adds a directional edge highlight and sets coverage at the rounded boundary. The host draws its children afterwards. The window caches the macOS contrast preference and refreshes when AppKit reports a change, including one that keeps the same light or dark appearance. [Renderer patch](../patches/gpui-0.2.2-glass-contrast.patch) · [Chart-fitted coefficients](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/contrast/metal/renderer-fit.json) · [AppKit display options notification](https://developer.apple.com/documentation/appkit/nsworkspace/accessibilitydisplayoptionsdidchangenotification)

| Held-out tonal steps with Increase Contrast | Key interior error | Key rim error | Inactive interior error | Inactive rim error |
| --- | ---: | ---: | ---: | ---: |
| Aqua Clear | 3.50 | 16.10 | 4.42 | 13.61 |
| Aqua Regular | 3.02 | 11.93 | 4.00 | 10.13 |
| Aqua Frosted composition | 2.63 | 8.55 | 2.63 | 7.29 |
| Dark Aqua Clear | 3.50 | 16.10 | 4.81 | 13.62 |
| Dark Aqua Regular | 7.74 | 9.26 | 8.14 | 7.81 |
| Dark Aqua Frosted composition | 1.16 | 5.55 | 1.14 | 2.83 |

These are mean RGB channel errors out of 255 against SwiftUI on macOS 27.2.1, M2 Max, at 2×. The material mask excludes the foreground label and the outer two points, which are scored separately. The largest remaining error on these steps is Clear’s key-window rim. Native inactive Clear retained its standard diffuse appearance. Inactive Regular and Frosted needed their own color corrections. [Aqua comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/contrast/metal/light-contrast.png) · [Dark Aqua comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/contrast/metal/dark-contrast.png) · [Focus results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/contrast/metal/focus/results.json)

The live comparison used 90 increased-contrast captures and 134 key-to-inactive focus captures. All 21 strength stops produced distinct interiors in both appearances and focus states. Turning Increase Contrast on in an idle Aqua window and off in an idle Dark Aqua window produced identical capsule pixels to freshly opened Regular fixtures at each setting. Each transition fixture kept keyboard focus and received no input. A second 90-frame standard run reproduced all 58 previous GPUI capsule samples exactly. The WGSL counterpart passed active and inactive measurements offscreen on the same Mac. [Metal transition and strength results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/contrast/metal/results.json) · [Aqua WGSL results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/contrast/metal/light/wgsl.txt) · [Dark Aqua WGSL results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/contrast/metal/dark/wgsl.txt)

### Linux desktop contrast

The [desktop replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/desktop-preferences/README.md) recorded 472 samples in 24 Mesa llvmpipe Vulkan windows. X11 and Wayland produced identical crops in light and dark at 1× and 2×. A second client took focus while the portal changed contrast. All three presets recovered their original pixels on refocus. The joined pair, unequal horizontal trio and vertical trio each responded to the profile, focus and contrast changes. The group checks cover geometry and state changes. Comparable high-contrast SwiftUI group images are still missing.

On live tonal steps, the largest Clear rim error against SwiftUI fell from 15.98 to 5.06/255 across both scales. Dark Regular’s worst interior error fell from 7.80 to 1.28/255. The light Regular rim improved from 11.94 to 4.35/255 with circular ends. Continuous corners measured 6.19/255. The [comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/desktop-preferences/README.md) grades each outline independently.

On the inactive SwiftUI color chart the orange road crosses the rim closer to its position inside the lens than on the bare backdrop. We swept the sample position along the normal and compared RGB errors by distance from the edge. The shared calibration now scales the edge displacement by `1 / (1 + strength)` on inactive standalone surfaces. It uses the existing ray and blur taps. The [profile control](integration.md#linux-desktop-preferences) can reduce this effect to zero. On the separate full-size inactive Clear tonal steps, the worst rim error fell from 14.35 to 6.95/255 across both appearances and scales. The reduced high-contrast contact sheets are graded separately.

During each drag we edited saturation and rim width, switched contrast, disabled motion, reversed direction, restored motion and released outside the control. High contrast preserved the original measured finish. Standard contrast recovered the edits. The switch changed its binding once on release. The slider kept focus and reported 75, 30 and 75 through both its host callback and AT-SPI. The [software shader check](../scripts/check_wgsl.py) compares the specialized and full paths at both scales with contrast on and off.

## Press, drag and release

### Sharing work within one movement

At lift, the Rust tab lens can use one full-precision incoming pressure and velocity for height, width and backing. Each layer keeps its own return. A re-grip can leave three different starting points, so the controller checks that the histories agree before sharing. In a [replay of 216 releases](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/tab-lens/handoff/README.md) this reduced positive-time spring evaluations from 1,184 to 624. All 1,944 subsequent samples matched the prior implementation. This counts arithmetic work inside the handler. It leaves the optical comparison and frame-time measurement separate.

Each incoming [tab move](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/tab-lens/input/README.md) uses the same position, velocity and stretch to decide whether movement is starting again and to follow the new target. Reusing these samples within a single input packet saved 5,615 spring evaluations and 2,884 stretch evaluations. All 5,794 recorded move states and 1,944 release bounds were unchanged. A new input still retargets from its own clock.

[Switches, sliders and toolbar presses](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/rust-lift/README.md) no longer calculate a velocity correction after braking ends. A paired CPU replay matched 612,612 generated inputs bit for bit. The median speedup for this calculation ranged from 1.14× on a re-grip to 1.75× on release. [Web controls](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/web-lift/README.md) can reuse a settled lift or a fully raised plate until a visible dip is due. All 47,490 sampled values and scheduling decisions matched with 47.6% fewer evaluations. These tests isolate arithmetic and scheduling. They do not establish screen latency.

The same SwiftUI glass button, segmented picker and continuous slider were exercised with AppKit pointer events on macOS 27.2.1 (M2 Max, Aqua, 2×) and XCTest touch gestures on an iPhone 17 Pro simulator running iOS 26.2 (3×). The GPUI column comes from the working Rust strength slider on Metal. The picker and button use Apple's standard control styles. [Fixture](../reference/interaction/Controls.swift) · [macOS filmstrip](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/macos/comparison.png) · [Touch and Reduce Motion filmstrip](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/ios/comparison.png)

| Control and input | Rest | Held | Moving | Held at destination | Released |
| --- | ---: | ---: | ---: | ---: | ---: |
| SwiftUI button, Mac pointer | 87 | 87 | 87 | 87 | 87 |
| SwiftUI selection, Mac pointer | 53 | 53 | 53 | 53 | 53 |
| SwiftUI slider, Mac pointer | 19 | 26 | 28 | 24 | 19 |
| GPUI slider, Mac pointer | 18.5 | 24.5 | 27 | 24.5 | 18.5 |
| SwiftUI button, iPhone touch | 118 | 134 | 134 | 134 | 118.7 |
| SwiftUI selection, iPhone touch | 75.3 | 101.3 | 103 | 99.7 | 75.3 |
| SwiftUI slider, iPhone touch | 35 | 55.7 | 58.7 | 55.7 | 35.3 |

Widths are horizontal cross-sections in logical points. The scanline sits 8 pt above center for the button, 7 pt for the picker and 4 pt for the slider. Desktop thumb widths use an outer silhouette threshold of 15 RGB levels against the local backdrop. Other rows use the rim gradient on each side, excluding lettering. The iOS movie carries a colored marker outside the controls for delivered down, move and up. Samples use actual presentation timestamps. Desktop captures use an independent window snapshot at each stage. Desktop and touch gestures have different velocities and control sizes. These checks grade the visible shape at five phases. Spring constants, frame latency, thumb optics and perceived feel on physical touch hardware still need independent measurements. [Pointer scores](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/macos/results.json) · [Touch scores](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/ios/results.json) · [Gesture timestamps](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/ios/standard/timeline.json)

The Mac button darkened during an inside press. An 18 pt drag released inside and fired once. A second excursion of 100 pt horizontally and 45 pt upward canceled on macOS and fired on this iOS build. The Mac picker ended with its blue selection on the last segment. The separate value replay below shows that the pressed shade followed the pointer before release. On iOS its white resting selection became a wider glass lens, traveled with the finger and settled over the last segment. Both sliders updated their value during tracking. The released thumb returned to its resting size at the new value. [Watch the native touch gestures](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/ios/standard/gestures.mp4)

### Touch tab selection

The [SwiftUI tab study](https://github.com/cloakyard/glassloom/actions/runs/51565839618) recorded an iPhone 17 and iPad (A16) on the 26.5 simulators, build 23F77. The phone targets overlapped by 8 pt near the bottom. The tablet targets were 66, 86.5 and 80 pt wide at the top. The [Web replay](../site/scripts/replay-tab-input.mjs) checks each target center within 0.5 pt and retains a minimum Web height of 44 px.

In both appearances the five gestures ended on Routes, Routes, Saved, Map and Saved. Chromium 161, Firefox 162 and WebKit 27.2 on Linux each matched all 20 outcomes, with one callback per change and none for the hold. This checks settled selection. The original recording lacks per-event selection readings.

The [iPadOS 26.5 follow-up](https://github.com/cloakyard/glassloom/actions/runs/51816031501/job/160191823630) recorded the binding at each delivered event and added an 80 pt pull at each end. A [second run](https://github.com/cloakyard/glassloom/actions/runs/51821801082/job/160210244858) added two pauses between Map and Routes, with a finger position marker outside the bar. Each browser matched all 551 delivered selections and 20 checks after release, including the callback count. The previous page stayed selected throughout each drag.

At one third of the distance between centers, the held outline still matched Map at roughly 87 pt wide. At two thirds it matched Routes at about 108 pt. Linear interpolation gave 94.8 and 101.7 px. Easing across the middle third gave 88 and 108.5 px. The two holds constrain the width at those positions. The curve between them is an approximation.

The Saved rim moved about 2.5 pt in light mode and 2.75 pt in dark mode, measured at the horizontal centerline. The dark outline stayed near 102 × 55 pt. In Chromium 161 on Linux at 2× with software WebGL 2, travel fell from 11.2 to 2.9 px and the lens held at 102 × 55 px. The Web test uses 44 px targets for the native 36 pt row and allows 3 ± 0.6 px of travel and 0.5 px of size change. The mirrored layout is a Web regression check. The recording used left-to-right labels.

On the iPhone, two partially accented symbols can share the lens. On the iPad, the entire label changes tint at the crossing. The Web dock now separates these behaviors and bends the strokes near the rounded ends. It keeps the tablet hit targets fixed as the visible plate grows from 44 to 47 px.

We compared the previous dock (`0152b423`) and the revised one with that iPad recording on 10 pt stripes. The table gives mean absolute RGB error per channel out of 255, averaged equally over rest, center hold, right hold and both outward pulls. The plate sample excludes text and the lens. The rim sample is the inner 2 pt of the selection outline.

| Region | Dark before | Dark revised | Light before | Light revised |
| --- | ---: | ---: | ---: | ---: |
| Plate interior | 9.48 | 2.45 | 5.98 | 2.38 |
| Selection rim | 22.86 | 16.69 | 30.90 | 16.82 |
| Whole bar and selection | 21.99 | 12.98 | 23.60 | 14.40 |

#### Pausing between Map and Routes

The [iPhone 17 follow-up](https://github.com/cloakyard/glassloom/actions/runs/51821801082/job/160274717351) added the same two pauses and binding samples as the iPad. Chromium 161, Firefox 162 and WebKit 27.2 on Linux each matched 640 delivered iPhone selections and 551 iPad selections, plus all 40 release checks across both appearances.

The phone lens followed the widening bar. At one third and two thirds of the drag its center was about 100 and 130 pt from the left of the centered 320 pt crop. Using the original hit boxes gave 102.7 and 131.3 px. Following the visible plate gave 99.9 and 130.0 px. Magnifying around the finger alone also displaced a symbol by 2.04 px on a 12 px drag. The [dock test](../site/scripts/test-editor-consumer.mjs) now checks that the projected center stays within 0.6 px on drag and reversal without repainting the symbol.

The table compares `91cf148a` with the revised dock in Chromium 161 using software WebGL 2. Values are mean absolute RGB differences per channel out of 255, equally weighted over both pauses in light and dark appearances. Each pair uses the same approximate SwiftUI capsule mask at capture scale (3× phone, 2× tablet). Here the rim includes the inner 9 pt to cover the refracted lettering.

| Layout | Whole lens before | Revised | Rim before | Revised |
| --- | ---: | ---: | ---: | ---: |
| Phone | 20.21 | 15.26 | 24.72 | 20.15 |
| Tablet | 17.03 | 14.20 | 23.60 | 18.40 |

On the phone an 80 pt outward pull moved the lens about 6 pt without squeezing it. Previously the Web lens moved 12 px and changed from 114 × 73 to 103 × 82 px. In `6c1cb52a` it moved 5.8 px and stayed at 116 × 73 px. Apps can still opt into compression with [`elasticity`](../ports/web/README.md#magnify-labels-under-a-moving-tab).

Across 40 settled frames covering rest, lift, both pauses, outward pulls and opposite-brightness backgrounds, software WebGL 2 and WebGPU differed by at most one channel level. The native type, symbols and rim highlights still differ. These samples do not establish physical touch latency, display color or behavior on OS 27.

#### Color at the raised edge

In the same simulator frames a vertical stripe shifts right in red along the top edge and left along the bottom. Both Web renderers had those directions reversed. The [overlay test](../site/scripts/test-overlay-consumer.mjs) checks the order at both edges, a neutral edge at zero dispersion and an unchanged center. The shader still uses one sample on the flat face and three on the bevel.

Using the same masks and pauses as above, the taller lens, corrected rays and revised lettering gave these mean absolute errors in Chromium 161 on Linux. The lip sample covers the upper and lower 8 pt inside the capsule mask.

| Layout | Whole lens · `6c1cb52a` → revised | Inner 9 pt | Lips |
| --- | ---: | ---: | ---: |
| Phone | 15.26 → 13.26 | 20.15 → 17.82 | 21.12 → 15.22 |
| Tablet | 14.20 → 12.36 | 18.40 → 15.09 | 17.88 → 13.44 |

The phone held at 116 × 75 px through both outward pulls. Software WebGL 2 and WebGPU differed by at most one channel level across 48 paired frames, including the two-direction holds below. For the centered Routes label, solid ink against the adjacent face measured at least 4.65∶1 at rest and full lift over black in light appearance and white in dark appearance. This spot check excludes antialiased edges, custom colors and moving text.

#### Approaching a tab from either direction

The [two-direction study](https://github.com/cloakyard/glassloom/actions/runs/51897484967) added touch holds at 40% and 60% of the Map–Routes span on the iPhone 17 and iPad (A16) simulators, both on 26.5 (23F77). In each appearance a drag from Routes ended on the same page as a drag from Map at the same position. The binding stayed unchanged until release. Chromium, Firefox and WebKit each matched all 1,784 delivered selections and 56 release checks.

On the iPad the distance between the bright arcs measured 86–87 pt at 40% and 108–109 pt at 60%, excluding the lettering. The first Web fit changed width over the middle fifth. In Chromium the outer bounds measured 87.1 and 108.5 px in either direction. The inset reflection and outer bounds can differ by a pixel.

Across these eight frames per layout, whole-lens error against SwiftUI fell from 15.55 to 14.10 on tablet and 18.49 to 17.84 on phone, starting from `6c1cb52a`. The phone rim regressed in dark appearance. At the original one-third and two-thirds holds, the phone’s top and bottom highlights were 1–1.3 pt closer together in the new recordings.

The revised phone lens measures about 116 × 74 px. Its deeper shoulders carry a symbol farther around the curve. In Chromium 161 on Linux, the whole lens improved in all eight crossing frames against `a7d9850a`. Mean RGB errors use the same masks and 0–255 scale as above.

| Phone holds | Whole lens | Inner 9 pt |
| --- | ---: | ---: |
| 40% and 60%, dark | 17.50 → 16.06 | 26.37 → 22.67 |
| 40% and 60%, light | 18.18 → 16.57 | 28.48 → 24.41 |
| Earlier one-third and two-thirds, both appearances | 13.26 → 12.45 | 17.82 → 15.77 |

All 24 settled tablet frames were unchanged. Across both layouts the software WebGPU and WebGL 2 captures differed by at most one channel level in 48 pairs. Symbol shapes, accent colors and the reflection near the plate ends still differ from SwiftUI.

#### Following a moving finger

The position marker in the [two-direction study](https://github.com/cloakyard/glassloom/actions/runs/51897484967) moved ahead of the pill during a sweep. On an 85 pt/s stroke the center trailed the corresponding point on the expanded bar by roughly 6 pt. The [Web dock](../ports/web/README.md#magnify-labels-under-a-moving-tab) now follows touch with a bounded, critically damped spring. It keeps velocity through a turn and uses the original contact to choose the tab on release.

The table shows mean absolute horizontal center error in points against SwiftUI. Each comparison starts from `a7d9850a`. The [second run](https://github.com/cloakyard/glassloom/actions/runs/51902108152) used the same settings without retuning.

| Simulator · 26.5 (23F77) | First recording | Second recording |
| --- | ---: | ---: |
| iPhone 17 · both appearances | 5.15 → 1.13 (287 samples) | 4.81 → 1.41 (110 samples) |
| iPad (A16) · dark | 5.16 → 0.76 (139 samples) | 5.95 → 1.42 (74 samples) |

In the second recording, the phone rim also improved at the 40% and 60% holds. Its mean RGB error fell from 26.17 to 22.43 in dark appearance and 28.39 to 24.28 in light appearance. The [packaged replay](../site/scripts/replay-tab-input.mjs) matched all 1,725 delivered selection readings and 56 release checks in each of Chromium 161, Firefox 162 and WebKit 27.2 on Linux.

For each distinct moving contact on a crossing or sweep, fit the two bright arcs in the same movie frame as the position marker. Match the nearest delivered coordinate within one device pixel. Compare the center with the Web face in Chromium 161 on Linux at the recorded input time. Exclude end pulls, indistinct arcs and the low-contrast light tablet rim. This compares geometry on an input clock. It includes simulator scheduling and excludes browser display latency. Fast return strokes and physical touch on OS 27 still need review.

#### Crossing unequal tablet tabs

The same contact position produced different widths on the way out and back. On the dark iPad (A16) simulator, the outline grew from about 87 pt to 91 pt around 33 ms after crossing from Map into Routes, reached 103–104 pt at 100 ms and settled near 109 pt. During a return it was still about 106 pt wide where `5b710c4c` had already narrowed to 91 pt. The Web dock now starts resizing when the finger enters the next tab. It can finish during a pause or reverse mid-flight.

Using the same recordings, input clock and arc matches as above, the width errors in points were as follows.

| Dark tablet · 26.5 (23F77) | Mean absolute error | 95th percentile |
| --- | ---: | ---: |
| First recording · 139 samples | 1.67 → 0.75 | 8.19 → 2.48 |
| Second recording · 74 samples | 1.91 → 1.18 | 7.13 → 2.94 |

The second run still includes a 14.2 pt miss where a stationary contact spans multiple frames. A position marker alone cannot determine time into a hold. The phone uses a fixed slot width and its outline was unchanged by the divider adjustment.

#### Matched sweeps and flicks

The [next study](https://github.com/cloakyard/glassloom/actions/runs/51907126400) swept between Map and Saved in both directions on the same simulators. XCTest requested 140 pt/s with a 400 ms pause and 360 pt/s with immediate release. The fast tablet lens trailed by up to about 28 pt. The return narrowed the lens and made it taller on the phone. The Web dock now allows more travel as the lens gains speed and uses signed velocity for the sweep. A single jump from rest retains the tighter bound.

Mean absolute errors in points compare `5b710c4c` with the revised dock in Chromium 161 on Linux. The sample includes the earlier gestures in this recording. The flick rows are subsets. The arc search extended to 35 pt on the new sweeps to include larger offsets.

| Simulator · 26.5 (23F77) | Matched samples | Center | Width |
| --- | ---: | ---: | ---: |
| iPad (A16) · dark | 217 | 2.17 → 1.10 | 1.83 → 0.79 |
| iPad · flicks | 27 | 10.80 → 2.27 | 6.29 → 1.84 |
| iPhone 17 · both appearances | 101 | 2.19 → 1.74 | 1.72 → 0.97 |
| iPhone · flicks | 6 | 11.16 → 3.49 | 7.23 → 1.76 |

The [packaged replay](https://github.com/cloakyard/glassloom/actions/runs/51911329366) matched 2,501 selection readings and 76 releases in each of Chromium, Firefox and WebKit. Only six phone flick frames had usable arcs. The measurements cover simulated input in a left-to-right interface. Physical touch, mirrored layouts on Apple devices and display latency remain open.

#### Pulling past the outer tabs

During an 80 pt XCTest pull, the iPhone rim moved about 4 pt early and continued yielding. The iPad rim barely moved at first. The [recordings](https://github.com/cloakyard/glassloom/actions/runs/51912880711) used iPhone 17 and iPad (A16) simulators on 26.5 (23F77). The Web dock now separates grip travel from a spring that stretches and compresses the bar. The bar response and large label differences are design estimates. Physical touch on iOS and iPadOS 27 remains unverified.

For each dark recording, take the brightest outer rim across the middle 12 pixel rows on either end. Match the contact marker to a delivered input within one device pixel. Compare the outer edge of the Web lens in Chromium 161 on Linux at that input. Mean absolute horizontal error fell from 0.55 to 0.33 pt on the phone (11 matches) and 1.28 to 0.24 pt on the tablet (9 matches) between `12488bc9` and `65f21b70`. These samples informed the tuning. They measure one edge during the pull, without scoring the release animation.

The [browser replay](https://github.com/cloakyard/glassloom/actions/runs/51915269904) checked selection and callbacks over 100 gestures per browser, including 1,944 readings after lift. The [component tests](../site/scripts/test-editor-consumer.mjs) also interrupt a switch between 52 and 158 px labels, reverse the pull, and check fixed hit targets in both reading directions.

In the same iPhone 17 dark recording, the left pull’s plate measured about 64 pt tall at release and 60 ms later, then 62 pt at 133 ms. The [desktop tab view](../crates/glassloom/src/navigation/lens.rs) uses the press spring for this rise and a separate spring for the horizontal pull. Its default direct touch resistance follows the tablet curve. The Rust tests check geometry and timing. Matching desktop touch recordings remain open.

#### Tab bar return after lift

The [Web bar](../ports/web/README.md#magnify-labels-under-a-moving-tab) now contracts independently of the lens. This matters most when the contact ends just across a divider. The lens can still be moving toward the new label when the bar first compresses.

In the [same simulator study](https://github.com/cloakyard/glassloom/actions/runs/51912880711), compare the shoulder opposite the destination to its resting position. Across the middle 16 pixel rows, track the bright rim on the dark phone and the dark rim on the light tablet. Use the median from 300 ms onward as rest. Match the first 240 ms after lift by the recorded sample index, then compare with the change in `paintBounds` in Chromium 161 on Linux.

Relative to `c425b819`, mean absolute displacement error fell from 1.27 to 0.45 pt on iPhone 17 (95 samples) and 1.88 to 0.61 pt on iPad (A16) (55 samples). These samples informed the tuning. The light phone rim was hard to separate from the background and the dark tablet recording missed a release. The figures cover geometry on 26.5 simulators. Physical touch and display timing remain open.

#### Landing after a paused tab drag

In gestures 9–14 of the [tab study](https://github.com/cloakyard/glassloom/actions/runs/51912880711), the lens was already shrinking as it slid back to the label. The Web distance ramp kept it raised. [The revised dock](../ports/web/README.md#magnify-labels-under-a-moving-tab) uses the release spring for magnification and draws the returning fill at the same bounds as the lens. The tablet’s 36 px resting selection keeps its 44 px touch target.

For each frame from 40 to 240 ms after release, fit two circular ends to the SwiftUI fill. Search within 13 pt of each previous Web edge. Compare the average RGB level 1.25 pt inside and outside each arc, masking lettering. Keep frames with at least eight levels of mean contrast at both ends. Compare the fitted width to the Web face at the recorded sample time in Chromium 161 on Linux.

| Simulator · 26.5 (23F77) | Matched frames | Mean absolute width error · `48a8da92` → revised | First 40–140 ms |
| --- | ---: | ---: | ---: |
| iPhone 17 · light and dark | 53 | 4.27 → 2.55 pt | 5.30 → 2.81 pt (20 frames) |
| iPad (A16) · light | 20 | 5.55 → 2.73 pt | 6.43 → 2.96 pt (10 frames) |

These samples informed the tuning. The arc fit estimates the edge as the raised lens fades into the selection. It cannot separate both layers or measure physical display latency. The previous bar return scores were unchanged.

On the dark phone the top rim dimmed on the first release frame, while the lens was still raised. Across the same six drags, average the brightest RGB mean in each of the central 80 pixel columns of the upper lip. SwiftUI fell from 145 to 71 out of 255. The revised WebGL 2 lens fell from 136 to 72. Dimming the entire gesture made four of six held rims less accurate, so the change applies only on release.

#### Catching a tab switch

The [press study](https://github.com/cloakyard/glassloom/actions/runs/51939111531) marks the gesture and the elapsed sample on each recorded frame. Gestures 26–29 hold a different destination for 800 ms. On the iPhone 17 simulator (26.5, 23F77), the first surviving frame between 150 and 225 ms in each switch showed the lens ahead of the original Web spring in both appearances.

Estimate the center halfway between the outer rims, then seek the Chromium 161 animation to the marked time at 3× scale. Across those eight frames (153–220 ms), mean absolute center error fell from approximately 4.7 to 2.2 pt with a 315 ms phone switch period. The light right-to-left switch across two tabs got worse at 153 ms (about 7 pt ahead). These are calibration frames. The changing aspect ratio and physical display timing remain open.

The iPad (A16) simulator on the same build reached the destination earlier. Repeat at 2× with 66, 86.5 and 80 pt slots. Across all 17 frames marked strictly between 0 and 200 ms, mean absolute center error fell from about 33.5 to 4.0 pt when the tablet period changed from 350 to 157.5 ms. The largest remaining error was 12 pt at 40 ms. The dark two-tab return had no sample in this window. Both simulators ran at 60 Hz with motion and transparency enabled.

Replaying all 29 gestures in both appearances on each layout matched SwiftUI selections and callback counts in Chromium, Firefox and WebKit. Seeking the same frames in Firefox 162 and WebKit 27.2 also gave about 2.2 pt mean error on phone and 4.0 pt on tablet. These checks do not establish visual parity on physical devices or OS 27.

The [Web regression test](../site/scripts/test-editor-consumer.mjs) reads the painted selection before the first animation callback. On 52 and 158 CSS px tabs, the old fill jumped 105 px ahead of the lens. The test checks both edges against the displayed face within 1 px in both reading directions on phone and tablet layouts.

On Linux, tap for 67 ms, catch the lens at 141 ms, drag 10 px and release at 166 ms. Across eight switches between equal phone slots and unequal tablet slots, the instantaneous width change at that second release fell from 9.90–10.29 CSS px in Chromium to under 0.01 px in all three browsers. Height also changed by less than 0.01 px. This compares consecutive states at the same browser time. It tests continuity under synthetic input, without measuring Apple display latency.

The [desktop motion tests](../crates/glassloom/src/navigation/lens.rs) check that a second grip can catch a travelling lens without pulling the backing up to its height. They also cover catching a cancellation and lowering the lens while a paused drag finishes sliding. Native touch hardware still needs comparison.

#### Changing direction and switching tabs

In Chromium 161, hold the middle tab for 600 ms. Move 35 CSS px to one side, wait 32 ms and move 18 px past the starting point in the opposite direction. Across both directions on both layouts, the largest instantaneous width change fell from 21.25 px to less than 0.01 px. The height change fell from 17.28 px to less than 0.01 px. This compares the two sides of an input event at the same clock time. Desktop and Web use a 12 ms response to a decaying 65 ms impulse. These are tuning choices.

With a 218 px bar 4 px from the viewport edge, the press used to consume the entire gutter. Across a pull, recoil and reversal, the backing width now varies by 1.83 px on both layouts. Sampling the same input at 30, 60 and 120 Hz gave matching bounds at shared timestamps. This checks animation timing in a simulated frame loop, without measuring rendering throughput.

On the [second 26.5 recording](https://github.com/cloakyard/glassloom/actions/runs/51945803689), the phone lens narrowed going right and widened going left before rebounding. Flattening both ways increased its mean width error from 9.2 to 10.8 pt. That revision used a directional phone spring with a shorter period than the tablet spring.

At the change of direction the phone lens can shrink along both axes. The 26.5 fit separated this brief compression from directional stretch and softened the return for short trips. Dragging out of a switch or touching down again carries the displayed compression into the next movement.

For gestures 26–29 in the [first study](https://github.com/cloakyard/glassloom/actions/runs/51939111531) and the repeat, estimate the outer rims on marked frames between 120 and 225 ms. Compare the rendered Web face in Chromium 161 on Linux at the same elapsed times, from `1bc7dd65c` to `16e888c5c`. The rebound samples cover 225–350 ms in the repeat. Adjacent switches are gestures 26 and 27. The longer switches are 28 and 29.

| Simulator · 26.5 | Frames | Mean absolute width error | Mean absolute height error |
| --- | ---: | ---: | ---: |
| iPhone 17, first | 8 | 3.6 → 4.5 pt | 5.7 → 4.2 pt |
| iPhone 17, repeat | 19 | 4.0 → 1.2 pt | 2.3 → 1.7 pt |
| iPhone 17, adjacent rebound | 9 | 2.5 → 0.9 pt | 2.2 → 1.0 pt |
| iPhone 17, long rebound | 12 | 5.6 → 1.8 pt | 3.7 → 1.3 pt |
| iPad (A16), first | 11 | 2.8 pt unchanged | 1.7 pt unchanged |
| iPad (A16), repeat | 10 | 3.3 pt unchanged | 1.5 pt unchanged |

On the dark phone return from Saved to Map at 294 ms, SwiftUI measured about 100.3 pt wide. Web went from 110.5 to 102.0 pt. The repeat informed calibration. Width error increased on the earlier phone recording. Only two of the ten tablet repeat samples were in light mode.

The [frame viewer](integration.md#compare-tab-motion-on-mac) fits the bar to the outer accessibility frames and splits overlapping phone targets at their midpoints. Preserving the half overlaps as padding restored the reference width from 266 to 274 pt at rest without moving any target centers. The four 26.5 movies (build 23F77, simulated touch) yielded 1,719 distinct marked press and release frames. All 116 gestures matched selections and callback counts in Chromium, Firefox and WebKit. This checks input independently of rendering latency.

Across 4,345 logged times, WebKit and the other two engines agreed on whether the lens was active at 4,344. Where both drew the lens, all four bounds differed by less than 0.05 CSS px from WebKit. At 183.3 ms after lifting on the dark tablet’s `reset-map`, Firefox had stopped the lens layer while WebKit and Chromium still reported a 66 × 36 pt face. The movie skipped that mark. Check the last visible highlight on the next capture.

#### Pressing another tab on 27.3

On the [new recordings](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/README.md#pressing-another-tab), a new press opened the lens in either direction. This differs from a continuous sweep, where the sign of the finger velocity matters. The [Web dock](../ports/web/editor-dock.mjs) now uses travel magnitude for the initial shape impulse. A compact bar releases its compression as it opens. Neither response moves the hit areas.

The [rim reader](../scripts/measure-tab-press.py) measures both curved ends independently of the Web bounds. On two additional recordings held back from tuning, mean absolute width error over four presses per appearance fell from 8.97 to 2.29 pt on iPhone and from 6.65 to 3.06 pt on iPad. Center errors remained 4.28 and 6.22 pt. On iPad the first 100 ms of the two longer switches averaged 22.02 pt of center error. The difference varies between runs. Check the frame clock and the onset of travel on hardware before changing the selection spring.

### Web button pressure

With the default pointer scale of 1, a held button stops requesting frames once the remaining spring motion is hidden by the tint limit and any later pressure change is below 0.001. A release still samples the analytical spring. A face configured to grow keeps its visible overshoot.

Against `29ba0242`, a 600 ms keyboard hold took 10 press callbacks instead of 19 at a simulated 60 Hz and 19 instead of 38 at 120 Hz. Including release, the totals were 22 vs 31 and 42 vs 61. Across seven holds from 48 to 600 ms in Chromium 161, Firefox 162 and WebKit 27.2 on Linux, the maximum pressure difference was below 0.00025. Scale and surface invalidation counts were unchanged. These counts measure scheduled callbacks only.

### Held touch controls

In the [27.3 comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/README.md#held-glass), the lower lip of a switch, picker or slider was brighter than the upper one. The earlier control-specific shadows exaggerated that difference. A shared reflection follows the surface normal, a narrow shadow fades into the crest and a broader reflection extends below it. The slider still refracts the local rail color. The [35 native crops used for grading](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/held) improved individually, with mean rim error falling from 23.98 to 10.47 levels out of 255. Stripe positions stayed fixed to 0.001 pt and the flat face stayed pixel-identical. This measures a stationary grip.

#### Earlier 26.5 comparisons

The [SwiftUI fixture](../reference/interaction/Controls.swift) raises three controls over alternating 10 pt stripes. The [initial](https://github.com/cloakyard/glassloom/actions/runs/51636406045), [second](https://github.com/cloakyard/glassloom/actions/runs/51726276393) and [repeat](https://github.com/cloakyard/glassloom/actions/runs/51730577985) recordings supplied 21 calibration frames. XCTest delivered the contacts on iPhone and iPad simulators at 3× and 2× on 26.5 (23F77).

The [follow-up recording](https://github.com/cloakyard/glassloom/actions/runs/51738679917) revealed a measurement error. A slider return started near 196 pt, while the old probe assumed a mirrored start and included the uncovered stripe at 230 pt. The [reader](../scripts/sample-touch.py) now finds the blue fill endpoint and measures two stripes on the raised face, above and below the rail. It rejects missing rims and skips switch-off because the green rail hides the chart.

The [long strokes](https://github.com/cloakyard/glassloom/actions/runs/51747335623) and [mixed strokes](https://github.com/cloakyard/glassloom/actions/runs/51750231977) studies supplied 42 usable held frames from both device families in light and dark appearances. The table compares the [previous shader](https://github.com/cloakyard/glassloom/blob/cf675200/shaders/glass.wgsl) and the [revised rim](https://github.com/cloakyard/glassloom/blob/6cb5dadb/shaders/glass.wgsl) on those same frames.

| Held control | Frames | Mean absolute spacing error | Previous rim error | Revised rim error |
| --- | ---: | ---: | ---: | ---: |
| Slider | 18 | 0.092 pt | 14.775 | 14.347 |
| Switch | 9 | 0.132 pt | 15.197 | 14.354 |
| Segmented picker | 15 | 0.110 pt | 9.240 | 8.373 |
| All | 42 | 0.107 pt | 12.888 | 12.215 |

Rim error is the mean absolute RGB difference in the outer 2 pt inside the lens, on a 0–255 scale. Each frame has equal weight. That build shaded the band immediately inside the reflection and varied it around the curved ends of dark sliders and switches. Each frame improved on this measure. Stripe spacing was unchanged to 0.001 pt.

The [offscreen test](../scripts/webgpu/held-controls.mjs) compares mean RGB across matching columns 1–3 pt inside the straight upper and lower edges. The three dark iPhone switch frames showed a difference of 17.8–17.9 levels. Restoring the lower reflection raised the difference from 4.7 to 17.8 levels on the simulated chart. The test checks the direction of the light and allows five levels beyond the recorded range for the unlabelled chart.

A [separate recording](https://github.com/cloakyard/glassloom/actions/runs/51755201142) supplied four eligible light-mode frames, one per control on iPhone and one slider on iPad. Mean rim error fell from 13.549 to 12.857. All four improved and mean spacing error stayed at 0.099 pt. Both jobs stopped at the early editing check described [below](#finger-travel-on-web-media-sliders). The saved movies and contact logs were processed locally with the same timing exclusions. Neither job reached dark mode.

**Curved ends and reflected color.** The 26.5 fit narrowed the leading shadow on light switches, reflected more of the local slider fill at the ends and carried the backdrop color through the picker highlight. It reuses the existing five bevel samples. The dark switch lip difference on the bare chart is now 16.3 levels at both 2× and 3×.

After tuning on 103 frames, the [vGPU comparison](../scripts/webgpu/compare.py) used six separate iOS and iPadOS 26.5 Simulator recordings (23F77) in light and dark appearances. The first 28 eligible frames came from [two](https://github.com/cloakyard/glassloom/actions/runs/51788553668) [iPad runs](https://github.com/cloakyard/glassloom/actions/runs/51793058314), [one iPhone run](https://github.com/cloakyard/glassloom/actions/runs/51799982707/job/160140719743) and [both families](https://github.com/cloakyard/glassloom/actions/runs/51804026038). The [new iPhone recording](https://github.com/cloakyard/glassloom/actions/runs/51809341021/job/160182926626) supplied 14 more. Four slider returns were too close to the bevel to measure.

| Held control | Independent frames | [Previous rim error](https://github.com/cloakyard/glassloom/blob/8c767085/shaders/glass.wgsl) | Revised rim error | Spacing error |
| --- | ---: | ---: | ---: | ---: |
| Slider | 16 | 13.87 | 13.15 | 0.087 pt |
| Switch | 11 | 14.54 | 13.11 | 0.147 pt |
| Segmented picker | 15 | 8.28 | 7.52 | 0.081 pt |
| All | 42 | 12.05 | 11.13 | 0.100 pt |

Every rim improved. The check compares each frame separately, allows at most 0.001 pt of spacing change and requires identical output at least 5 pt inside the lens. Dawn on Mesa llvmpipe rendered approximate track colors without labels, outer shadows or browser composition. Moving controls, physical hardware and version 27 need separate checks.

The current offscreen checks use Dawn directly through the Node `webgpu` package. On M2 Max Metal, [36 frames](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/webgpu-readback/README.md) matched the earlier vGPU harness byte for byte. Drawing and copying each frame together halved submissions. One staging buffer grows when needed. These counts describe the test harness only.

Use Node.js LTS with a WebGPU adapter. On Linux, install a Vulkan driver such as Mesa lavapipe or set `VK_DRIVER_FILES` to the SwiftShader ICD JSON. The harness no longer downloads a fallback driver. The first two commands run the regression checks without a simulator. For the comparison, install Pillow and NumPy and extract the held frame artifacts for each family and study into separate subdirectories of `captures/`. The repository retains the measurements after the workflow artifacts expire. Pass `--shader path/to/glass.wgsl` to test a saved revision against the same frames.

```sh
npm ci --prefix scripts/webgpu --ignore-scripts
npm test --prefix scripts/webgpu
python3 scripts/webgpu/compare.py captures
# For a rim-only change, also check each frame against the previous shader.
previous=$(mktemp)
git show 8c767085:shaders/glass.wgsl > "$previous"
python3 scripts/webgpu/compare.py captures --check-rim-against "$previous"
rm "$previous"
```

The [spring workflow](../.github/workflows/swiftui-springs.yml) extracts the frames after a controls study. On a push to `dev` that changes the reader, include `[replay controls RUN_ID]` in the commit message to reprocess a retained run. If the two device families finished in separate runs, use `[replay controls IPHONE_RUN_ID IPAD_RUN_ID]`. To inspect an original movie, run `python3 scripts/sample-touch.py light.mp4 light` alongside its gesture logs and read `heldSpacing` in `light/timeline.json`. Repeat for dark.

### Touch reversals between frames

The [input replay](../site/scripts/replay-control-input.mjs) feeds the same contact positions and timestamps to a packaged Web control twice. One run delivers each move separately. The other groups moves by display frame using `getCoalescedEvents()`. Both use a controlled clock with identical frame boundaries. With the site dependencies and Playwright Chromium installed, extract a controls artifact into `captures/` and run `node site/scripts/replay-control-input.mjs captures`.

The [iPhone simulator recording](https://github.com/cloakyard/glassloom/actions/runs/51726276393) supplied 1,021 XCTest touch samples on iOS 26.5 (23F77). Chromium 161 on Linux replayed 14 drags at 60, 30 and 15 Hz. These are the largest differences between the two delivery methods across the 42 trials.

| Quantity | [Earlier build](https://github.com/cloakyard/glassloom/commit/e4511313) | With touch history |
| --- | ---: | ---: |
| Switch position | 2.51 px | <0.01 px |
| Switch tint | 15.87 percentage points | <0.01 percentage points |
| Segmented picker position | 3.83 px | <0.01 px |
| Continuous slider width | 0.76 px | <0.01 px |

Each replay committed once. The contact logs are independent of movie timing. This comparison measures Web input handling and cannot establish display latency.

### Metal input and display waits at 120 Hz

Regrade the [archived Metal traces](integration.md#recheck-the-archived-comparisons) under `evidence/performance/metal` using `python3 scripts/presentation_trace.py "$trace" --all`. The M2 Max on macOS 27.3.1 received scripted AppKit wheel input at 1080p. In `startup/product/forward-1920-independent-120-after.json`, all 120 measured positions appeared. Step 48 matched the 45.666 ms p95. GPU work took 1.688 ms, followed by 37.957 ms before presentation. Every measured GPU pass took at most 2.307 ms. The shortest wait after GPU completion was 24.106 ms. In reverse launch order p95 was 29.100 ms.

Run the same command with `--dispatch` on the four `ordered-depth/{forward,reverse}-1920-shared-120-{2,3}-default.json` traces. Switching from three to two drawables shortened forward p95 from handler to display from 37.360 to 32.275 ms, but input enqueue to display rose from 37.430 to 40.608 ms. Of 120 dispatches, 54 took more than one 120 Hz interval. Reverse order improved from 37.470 to 32.257 ms from enqueue. Keep the enqueue clock and both launch orders in the release check.

### WebGL frame work on the M2 Max

With 24 lenses on `glassloom-00ac64d236618d4b`, the M2 Max measured the following 95th percentiles from update to GPU completion. Each pair compares individual and grouped lenses within one run. The software renderer stress test ran concurrently. A previous run of WebKit WebGL 2 at 1080p on `glassloom-4a3b0d54f1362ce7` measured 32 → 35 ms, so the 1080p improvement there did not repeat consistently.

| Browser | Renderer | 1080p | 4K |
| --- | --- | --- | --- |
| Chromium 161 | WebGPU | 16.8 → 12.6 ms | 16.9 → 12.8 ms |
| Chromium 161 | WebGL 2 | 18.8 → 15.2 ms | 20.1 → 16.7 ms |
| WebKit 27.2 | WebGPU | 26 → 20 ms | 26 → 21 ms |
| WebKit 27.2 | WebGL 2 | 32 → 29 ms | 41 → 35 ms |

On macOS 27.3.1, reusing the WebGL 2 read framebuffer for 24 lenses reduced framebuffer binds from 64 to 43. Chromium 161 and WebKit 27.2 matched all 12 baseline checksums at 1080p and 4K. These counts measure API calls. Frame time still varies with layout and resolution. Run `node site/scripts/test-webgl-tiles.mjs "$WEB"/glassloom-* --apple` to check full buffers and the first frame after a rejected foreground upload.

Run `node site/scripts/test-apple-gpu.mjs "$WEB" webkit timing "$OUT/forward.json"` against the extracted ZIP. Repeat with `GLASSLOOM_REVERSE_LAYOUTS=1` and a different output path. On macOS 27.3.1, the 0.3.0 build `glassloom-6cf92676d71e6fb0` ran 60 scripted updates per scene at 2× scale. For 24 lenses the median WebGL 2 call counts per frame fell from 24 to 3 draws, 22 to 3 mipmap builds and 23 to 1 framebuffer copies when grouped. The groups merge adjacent lenses, so the pictures also differ.

| Browser and order | 1080p p95, individual → grouped | 4K p95, individual → grouped |
| --- | --- | --- |
| Chromium 161, individual first | 19.7 → 16.4 ms | 20.3 → 16.3 ms |
| WebKit 27.2, individual first | 34 → 34 ms | 41 → 37 ms |
| WebKit 27.2, grouped first | 34 → 34 ms | 39 → 39 ms |

The next ZIP, `glassloom-7e11bc7863c76c22`, passed the same forward test. Chromium measured 18.9 → 15.8 ms at 1080p and 18.2 → 16.8 ms at 4K. WebKit measured 33 → 34 ms and 41 → 37 ms respectively. Both browsers verified 1,000 recoveries each across WebGPU and WebGL 2.

These times include browser scheduling and waiting for JavaScript to observe GPU completion. In the earlier WebKit comparison, grouping tied in both 1080p runs. At 4K it saved 4 ms when the individual lenses ran first and tied in reverse order. The 1080p p95 frame interval stayed at 18–19 ms. The test cannot establish when a frame reached the display.

For a moving photo under these fixed-depth lenses, [the package check](../site/scripts/check-apple-gpu.mjs) now limits the 95th percentile to one texture bind and zero parameter writes per frame. On WebKit, five grouped 1080p draws fell from ten binds and five parameter writes to five binds and no writes. Forced readback matched 192/192 WebGL frames across target resizes, foreground swaps, memory modes and material changes. Timing with forced readback was 5.69 ms before and 5.71 ms after.

When a clear lens reads an updated rail, a distant frosted control can reuse the existing blur levels. [The WebGL 2 check](../site/scripts/check-backdrop-reuse.mjs) requires two mipmap builds instead of three in that case and still requires three when the frosted control overlaps the update. In Chromium 161 on macOS 27.3.1 a 192-frame SwiftShader replay cut builds from 356 to 292. All 12,575,904 pixels matched. For a second comparison run `node site/scripts/measure-coast.mjs "$WEB"` on both builds and repeat with `--apple-gpu`. Across WebGPU and WebGL 2 at widths of 390 and 820 CSS px, each adapter matched its own prior and full redraws in all 200 frames. This measures redundant work and pixel agreement. It does not measure display time.

### Web photo contrast under delayed sampling

On macOS 27.3.1 (26C91), Chromium 161 ran software WebGPU and WebGL 2 in light and dark appearance. The test holds a foreground read while the photo moves, then releases it. Four photos at six positions over Clear, Regular and Frosted produced 288 label observations per phase. All 184,896 icon and text core pixels per phase cleared 4.5∶1. The comparison from `glassloom-6eaecde67489f6f2` to `glassloom-4a3b0d54f1362ce7` repeated the check on Chromium 161 with SwiftShader. The minimum was 5.17∶1 while waiting and 5.04∶1 after settling.

To compare two passing builds, run `GLASSLOOM_WEB_PACKAGE="$WEB" node site/scripts/test-luminance-photos.mjs "$OUT"` once per extracted package with separate output directories. Use `python3 scripts/verify-luminance-photos.py --stable --compare "$BEFORE" "$AFTER" --folder "$CHECK"` to compare both preview and settled frames. The archived regression test still requires its original low-contrast baseline.

Two captures of the unchanged baseline `glassloom-199154a04da314af` differed by one color level outside the labels in a single settled frame. `glassloom-34ca44b3124ea9eb` matched all 392 frames of one baseline exactly and differed from the other only in that same frame. All 1,176 label crops matched. Run `node site/scripts/test-foreground-motion.mjs --pixels "$AFTER" "$CHECK"` to check the 1,176 label crops against the graded atlas.

Run `node --test site/scripts/test-foreground-history.mjs` to check a host redraw while a contrast read is pending or its sample key has already settled. Reapplying the recorded backing repaired all 48 mismatches. Teardown cleared all 24 stale attributes. Across 5,760 unchanged redraws the repair caused no DOM writes, new transfers or scheduled frames.

Add `--motion` to the capture command with a separate output folder, then run `node site/scripts/test-foreground-motion.mjs --live "$MOTION" "$CHECK"`. On the isolated 0.3.0 candidate, Chromium’s software p95 draw intervals ranged from 18.1 to 24.6 ms across WebGPU and WebGL 2. No label reversed ink or lost backing across 1,428 intervals. Under concurrent browser and simulator load, the earlier `glassloom-40e8fcd6e4def75a` run timed out at 12 seconds after 79 draws of the dark WebGL scene. The repeat completed all four sequences with zero reversals but reached 195.8 ms p95. These runs used the same foreground code. The two load conditions cannot establish a speedup. Three-label reads peaked at 64,512 bytes on WebGPU and 57,888 on WebGL 2, down from 82,944. Both staging buffers fell from 128 to 64 KiB.

For hardware motion checks, capture with `--motion --apple chromium` or `--motion --apple webkit`. Then run `node site/scripts/test-foreground-motion.mjs --live "$MOTION" "$CHECK" --apple chromium` or substitute `webkit`. On M2 Max, Chromium 161 and WebKit 27.2 verified the active Apple adapters for 960 updates in total. All 2,856 label intervals matched the graded photo states, with no ink reversals or loss of backing. The largest p95 submission intervals were 10.1 and 19 ms respectively. Browser submission times do not establish mobile display timing or rule out visible flashes.

### Web slider presentation on the M2 Max

On macOS 27.3.1, Playwright alternated Home and End 24 times per renderer in the 0.3.0 ZIP. The [display probe](../reference/interaction/WebFaderDisplay.swift) samples only the test window using ScreenCaptureKit. The rail and glass changed in the same frame on all 144 updates with WebGPU and WebGL 2. All 72 opaque updates reached their expected rail position. Glass p95 ranged from 24.66 to 25.85 ms in Chrome 159, 27.55 to 28.31 ms in Chromium 161 and 28.98 to 31.11 ms in WebKit 27.2. This measures time from the automation command to the captured change. It includes event delivery and compositing and excludes physical panel scanout.

To repeat, use an extracted ZIP in `WEB` and install the site test dependencies, Playwright browsers and Google Chrome on an Apple silicon Mac. The display probe needs screen recording access. Keep its windows visible.

```sh
mkdir -p target
out=$(mktemp -d target/web-display.XXXXXX) || exit 1
export GLASSLOOM_DISPLAY="$out/display"
swiftc -parse-as-library -O reference/interaction/ControlRecording.swift \
  reference/interaction/WebFaderDisplay.swift -o "$GLASSLOOM_DISPLAY"
for engine in chrome webkit; do
  for phase in validation timing display; do
    node site/scripts/test-apple-gpu.mjs "$WEB" "$engine" "$phase" "$out/$engine-$phase.json" || exit 1
  done
done
node site/scripts/check-apple-gpu.mjs "$out" --display
```

For callback and GPU completion timing, use `chromium webkit` with `validation timing` and omit `--display` from the final command.

### Finger travel on Web media sliders

The [December return strokes](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/slider-returns-0.3/README.md) start with a stationary hold and a drag to the upper limit. A second contact drags back 173 pt. After a 500 ms settle the native iPhone label read 0.188, while iPad read 0.257 and 0.256. Neither a tap nor a long hold on the bare rail changed those values. A five-stop slider returned from four to zero in every recording.

The [Web replay](../site/scripts/replay-slider-returns.mjs) delivers the recorded packets to a mounted 252 px slider. During pickup the early iPad samples moved 8, 17.5 and 27.5 pt from the start. Treating that sequence as free travel too soon gave a peak error of 15.608 rail points. The opt-in delivered mode now follows short outward moves through the crossing. It still treats an isolated jump as travel. The replay used to adjust the code had a maximum error of 0.111 pt on iPad and 0.044 pt on iPhone in Chromium, Firefox and WebKit. These labels constrain where the slider landed. The pickup point is inferred.

A [second recording](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/slider-returns-0.3/web/README.md) followed the Web build. All 28 fresh contacts stayed within 0.044 rail points in the three browsers. This falls within the label rounding interval. All 16 fresh drags had usable video timestamps, including both stepped strokes missing in the first set.

The [first study](https://github.com/cloakyard/glassloom/actions/runs/51747335623) recorded eight 116 pt XCTest strokes per simulator in light and dark appearances. The [follow-up](https://github.com/cloakyard/glassloom/actions/runs/51750231977) shortened four strokes to 66 pt. SwiftUI ran on iOS 26.5 (402 × 874 pt, 3×) and iPadOS 26.5 (820 × 1180 pt, 2×), both build 23F77. Each delivered event supplies one binding observation, even when it carries several contacts.

The [media slider](../ports/web/README.md#magnify-a-media-timeline) accepts a return stroke across the lifted thumb. A contact 25 pt from the resting centre previously caused an [unintended seek](https://github.com/cloakyard/glassloom/actions/runs/51752432515). Once the thumb lifts, travel uses the full 252 pt rail. The 66 pt strokes moved the SwiftUI value by 56 pt on iPhone and 54 pt on iPad in both directions and appearances. The initial Web comparison reserved 10 px on compact viewports and 12 px on larger ones. The latter is the midpoint of the 10–14 pt range observed on longer iPad strokes.

The table shows peak absolute error in points of rail travel. Chromium 161 replayed the [packaged control](https://github.com/cloakyard/glassloom/commit/d18019107a86150b8bee8f7e37721ecad81558ff) at the recorded viewport and scale. Compare the fixed 10 px pickup in the [first replay](https://github.com/cloakyard/glassloom/actions/runs/51752773954) and [follow-up replay](https://github.com/cloakyard/glassloom/actions/runs/51754041120).

| Simulator and strokes | Observations | During drag | At lift | At next press |
| --- | ---: | ---: | ---: | ---: |
| iPhone, 116 pt | 669 | 4.33 | <0.000002 | <0.000002 |
| iPhone, 116 and 66 pt | 444 | 99.67 | 99.67 | <0.000004 |
| iPad, 116 pt | 659 | 5.50 | 2.00 | 2.00 |
| iPad, 116 and 66 pt | 536 | 4.50 | 1.00 | 1.00 |

Peak iPad lift error fell from 4.00 to 2.00 pt and from 2.50 to 1.00 pt. Both exceed the 0.5 pt target. On one iPhone stroke a 1.73 s gap preceded a packet with 106 contacts. SwiftUI read 27.51% at lift and 67.06% at the next press. Both observations remain in the check. The earlier recordings lack an independent reading between them.

Across the four sets, 104 gestures replayed at 60, 30 and 15 Hz gave 312 comparisons. Individual and grouped delivery agreed on sampled thumb width, picker position, switch position and tint. Each gesture committed once. The next recorded selection matched Web on all 120 picker trials and 72 switch trials with a following observation. The last switch tap in each sequence had no following observation. Physical iOS 27 and iPadOS 27 checks remain open, including reversals and travel near the rail ends.

On the separate light-mode recording, all eight slider strokes were still editing 103–108 ms after lift. The SwiftUI binding moved 0.65–1.24 pt beyond the lift value in the direction of travel. On the next press it matched the lift value exactly. Web’s peak error at lift was below 0.000004 pt on iPhone and 1.00 pt on iPad. All 54 switch and picker trials agreed with the native selection. The [recorder](../reference/interaction/TouchApp.swift) now keeps the early reading and samples the slider for 600 ms after lift. The [replay](../site/scripts/replay-control-input.mjs) compares the inactive reading separately from lift and the next press.

The [longer iPhone recording](https://github.com/cloakyard/glassloom/actions/runs/51759634945/job/160011550652) captured eight releases. The binding moved 0.82–1.11 pt at its peak, 76–97 ms after lift. Editing first read inactive at 316–342 ms. Chromium replay at 60, 30 and 15 Hz matched the binding at lift, the final inactive reading and the next press within 0.000004 pt. During the drag the peak difference was 4.33 pt.

The [iPad retry](https://github.com/cloakyard/glassloom/actions/runs/51759634945/job/160019040892) captured eight more strokes. The [first adaptive tablet pickup](https://github.com/cloakyard/glassloom/commit/d6a96eb624ec805c53c7c64bd100590b5196368b) used the next outward sample after 10 px, capped at 12 px. Across the four iPad sets (28 strokes), mean absolute error at lift fell from 0.82 to 0.32 pt. The number within 0.5 pt rose from 10 to 22. The worst stroke in the first set rose from 2 to 3 pt. Set `touch.dragThreshold` to `12` for the earlier fixed distance.

On the retry, peak error at lift fell from 2 to 1.5 pt. In one dark forward drag, 32 contacts arrived together after 533 ms. The finger had travelled 64 pt. SwiftUI reported 5.5 pt of value travel, then 53 pt on the next delivery. The updated replay keeps the 47.5 pt discrepancy at that event and the 0.5 pt release limit. All 54 switch and picker trials agreed with the recorded selection.

**Visible return.** Across the eight iPhone releases, the narrowest measured white cap was 35.7–36.1 pt wide. It settled at 36.6–36.9 pt. Measurements use half contrast against the local rail on either side. The clear lens needs a separate edge measurement. Movie timestamps skipped up to 145 ms immediately after lift on one return, so these widths do not establish transition timing. Web now lets the 37 × 24 px solid cap compress to about 36.1 × 23.4 px after a long hold. Only its CSS transform changes after the glass clears.

The [faster iPhone study](https://github.com/cloakyard/glassloom/actions/runs/51762880900/job/160021970441) repeated the 66 pt strokes with XCTest velocity 240 instead of 80. A magenta marker outside the controls identifies each post-release reading. The [reader](../scripts/sample-touch.py) matched 102 of 242 probes to frames without interpolating gaps. Both edges of the white cap were measurable in 85 frames. Using each stroke’s final width as its baseline, mean absolute error in width change fell from 0.43 to 0.18 pt when the touch return spring changed from 235 to 450 ms at 0.30 bounce. These frames calibrated the spring. The comparison cannot measure display latency.

**Fast scrubs remain open.** At lift, Web matched all eight values within 0.000004 pt. On the four faster strokes SwiftUI then continued 13.86–15.64 pt along the rail before it stopped editing. The final iPhone cap position confirmed the movement. On the [iPadOS 26.5 simulator](https://github.com/cloakyard/glassloom/actions/runs/51762880900/job/160021970552), all four faster strokes moved 51 pt by lift. The binding moved another 14.85–19.01 pt in the same direction before settling. Both fixtures requested a 500 ms hold before lift.

On all four fast iPad strokes, the first contact beyond 10 pt was at 11 pt and the next was at 15 pt. Allowing that next sample up to 15 px reduced the fast strokes’ error at lift from 3 pt to less than 0.00001 pt. All 28 earlier iPad results at lift were unchanged. The default Web slider commits once at lift, so the worst difference from the final iPad value rose from 16.01 to 19.01 pt. The inactive value and the next press still fail the independent replay checks.

**Optional momentum.** The [Web slider](../ports/web/README.md#let-a-slider-coast-after-lift) estimates speed from moving finger samples. A critically damped spring starts at the lift value. At or above the speed threshold the default target includes 99 ms of travel. Below it, the thumb returns to the lift value. These are Glassloom parameters fitted to simulator behavior.

[Chromium replay](../site/scripts/replay-control-input.mjs) kept the same lift value and one commit for individual and grouped events at 15, 30 and 60 Hz. The table compares the Web and SwiftUI bindings at rest in points of rail travel. Each row contains eight strokes, counted once. The strict 0.5 pt limit for the default mode still fails on fast strokes.

| iOS or iPadOS 26.5 recording | Precise mean error | Smoothed mean error | Smoothed worst error |
| --- | ---: | ---: | ---: |
| [iPhone, slow and fast](https://github.com/cloakyard/glassloom/actions/runs/51762880900/job/160021970441) | 7.15 | 0.34 | 1.29 |
| [iPad, slow and fast](https://github.com/cloakyard/glassloom/actions/runs/51777929353/job/160070380121) | 8.49 | 1.27 | 4.56 |
| [iPhone, medium and immediate lift](https://github.com/cloakyard/glassloom/actions/runs/51777929353/job/160070380089) | 9.73 | 3.68 | 12.67 |
| [iPhone, measured re-grips](https://github.com/cloakyard/glassloom/actions/runs/51777586092/job/160073861487) | 13.71 | 12.01 | 44.62 |
| [iPad, measured re-grips](https://github.com/cloakyard/glassloom/actions/runs/51777586092/job/160073861649) | 6.78 | 0.65 | 2.01 |

In the first medium-speed recording, XCTest requested 160 pt/s and a 500 ms pause on four strokes. SwiftUI continued 10.69 and 12.67 pt on the two forward strokes and returned to the lift value on both reverse strokes. The input speeds estimated by Web were within 0.04 px/s of each other, just below the threshold. The four immediate lifts at 240 pt/s all landed within 1.58 pt with momentum. Separately, the [browser tests](../site/scripts/test-touch-consumer.mjs) check steady 80 and 140 px/s drags at 15, 30, 60 and 120 Hz. A slow 15 Hz drag previously appeared to exceed 120 px/s when smoothing capped the sample interval.

The [first iPad attempt](https://github.com/cloakyard/glassloom/actions/runs/51775118341/job/160061356651) stalled during delivery and eventually landed at 9%. Two fixed grips missed the thumb. These strokes are excluded. The fixture now locates the resting cap from the native percentage before each drag.

Both [re-grip runs](https://github.com/cloakyard/glassloom/actions/runs/51777586092) captured all eight strokes. On iPad the four medium strokes crossed 10 pt at 12 or 12.5 pt. Waiting for the next outward sample at 14.5 or 15 pt reduced their lift errors from 2.5–3 pt to under 0.000001 pt. Across all eight strokes, mean landing error with momentum fell from 2.03 to 0.65 pt. These figures use the [updated pickup](https://github.com/cloakyard/glassloom/commit/ed03b49de97b5deef2732021f490db0b5bd8c5b9) in local Chromium 161 replay. It left the earlier 36 iPad lift values unchanged.

The table uses the original contact timestamps. The [dispatch replay](../site/scripts/replay-control-input.mjs) also delivers each packet at its recorded receipt time. One dark iPhone stroke delivered 51 samples together. At lift the binding had moved just 7.67 pt. The observer received the lift 1.39 s late. Starting a fresh throw increased landing error from 34.49 to 44.62 pt. The [Web slider](https://github.com/cloakyard/glassloom/commit/7599162fb94584109f4db3f94aae856f42f58af5) now commits at lift when the entire release duration has already elapsed. The eight-stroke mean with recorded dispatch fell from 12.01 to 10.74 pt. The 34.49 pt residual remains unexplained.

Of the 24 strokes with a delivery clock, only that late lift changed its landing. Each stroke committed once. Local Chromium 161 replay across seven complete recordings covered 182 gestures at 15, 30 and 60 Hz. All 378 switch and picker trials with a native selection agreed. Six recordings exceeded the 0.5 pt limit for a slider endpoint, inactive value or subsequent press. The slow iPhone recording passed.

**Release from delivered events.** The [two-interval mode](https://github.com/cloakyard/glassloom/commit/5a8f537e) weights the previous moving interval at 80% and the latest at 20%. Reversing drops the earlier speed. If lift shares the last move’s timestamp, the projection subtracts the distance Web already displayed. The [spring](https://github.com/cloakyard/glassloom/commit/f2a6f1b1) starts at a quarter of the estimated speed with a 360 ms response and commits at 450 ms. This is an empirical fit. Browser batching can change the result.

Chromium 161, WebKit 27.2 and Firefox 162 replayed the same seven iOS and iPadOS 26.5 Simulator recordings on Linux. Each engine produced the results below to the precision shown. Both modes received the recorded packets. Four recordings lacked receipt times and used the last contact time of each packet. Errors are absolute differences in binding position on the 252 pt rail. Each timed reading counts once, independent of the display cadence sweep.

| Measurement | Smoothed | Delivered |
| --- | ---: | ---: |
| First 125 ms, 300 readings | 1.60 pt | 0.97 pt |
| Full release, 1,726 readings | 2.15 pt | 1.13 pt |
| At rest, 56 strokes | 2.43 pt | 1.18 pt |
| Landings within 0.5 pt | 33 | 50 |

Four tablet pickups missed by 1–1.5 pt. The delayed iPhone lift missed by 34.49 pt and another iPhone drag began moving 27.33 pt later in SwiftUI. All six are included. With the default precise slider, 29 of 56 strokes exceeded the limit at rest. Switch and picker selections matched in all 378 trials per engine. The measurements cover binding position. Optics and physical devices require separate checks.

A separate [iPadOS 26.5 light capture](https://github.com/cloakyard/glassloom/actions/runs/51788553668/job/160110352371) requested 120 and 320 pt/s with immediate lift. At the faster speed a 9.5 → 15 pt crossing exposed a boundary error. The [15 pt limit](https://github.com/cloakyard/glassloom/commit/ba095cf7) reduced the delivered landing error from 3 pt to below 0.001 pt on this single fast stroke. The slower strokes missed by 2 and less than 0.001 pt. The return press arrived 1.627 s late, with all the movement in one packet. SwiftUI stayed at 52% and XCTest failed. Web committed the final contact and cleared the expired lens immediately. The failed run lacks dark mode and stays separate from the table.

Seven eligible light frames showed refraction. Against vGPU on SwiftShader, mean absolute stripe spacing errors were 0.052 pt for the slider, 0.095 pt for the picker and 0.340 pt for the switch. Mean rim errors were 13.95, 6.58 and 14.65 levels out of 255 respectively. One slider return was too close to the bevel for a spacing measurement.

The [complete iPad rerun](https://github.com/cloakyard/glassloom/actions/runs/51793058314/job/160118668485) included both appearances. All four fast strokes crossed 15 pt and picked up at the next outward sample, 20.5–21 pt. Allowing this sample before free travel reduced mean landing error across the eight strokes from 3.375 to 0.50 pt with delivered momentum. All four fast strokes landed within 0.001 pt. The two slower forward strokes missed by 2 pt each.

There is a tradeoff. The earlier partial run had a similar path but picked up sooner. Its fast forward error rose to 6 pt. On its stalled return Web advanced 45 pt while SwiftUI stayed still. A fixed numeric pickup is available for applications that need a consistent distance. The default seek still commits at lift.

**Independent 26.5 simulator replay.** With delivered momentum, [iPhone in dark mode](https://github.com/cloakyard/glassloom/actions/runs/51799982707/job/160140719743) landed within 0.5 pt on 4 of 4 strokes. The light picker contact cancelled before moving. [iPad in both appearances](https://github.com/cloakyard/glassloom/actions/runs/51799982707/job/160140719748) landed within 0.5 pt on 3 of 8 strokes. One delivery lagged 744 ms and missed by 34.69 pt at rest. The mean iPad error was 6.71 pt including that stroke. All 81 confirmed switch and picker selections per browser matched across 60, 30 and 15 Hz. Both jobs still failed the default precise seek check.

The held controls showed refraction. Comparing stripe spacing with software Vulkan gave mean absolute errors of 0.082 pt across four iPhone frames and 0.131 pt across seven iPad frames. Rim color differences stayed visible at 13.42 and 13.30 levels out of 255 respectively. These stills do not measure release timing.

**Tablet pickup when moves arrive together.** In some iPad recordings SwiftUI started travel at the first delivered crossing. The next position arrived as part of a later event. With `touch.dragThreshold: "delivered"`, that position now counts as travel. Automatic pickup still follows the individual samples, regardless of batching.

**A move just before lift.** In a [new iPhone capture](https://github.com/cloakyard/glassloom/actions/runs/51804026038/job/160153572998), the last 1 pt of a return was counted twice when lift arrived 0.235 ms later. An earlier iPad drag had the same problem over 5 pt and 0.070 ms. Delivered momentum now subtracts the last movement from the projected throw when the input timestamps are within 1 ms. Set `liftWindow: 0` to require equal timestamps. A late dispatch still cannot start a stale throw.

The [replay](../site/scripts/replay-control-input.mjs) used 52 iPad and 44 iPhone drags on the 26.5 simulators (23F77, both appearances). Both sets informed tuning. Chromium, Firefox and WebKit agreed on all 2,925 release readings. The table counts landings within 0.5 pt of SwiftUI.

| Web slider | First 80 drags | New 16 drags | Mean error at rest |
| --- | ---: | ---: | ---: |
| Default precise seek | 34 | 6 | 8.87 pt |
| Delivered momentum, automatic pickup | 65 | 13 | 2.04 pt |
| Delivered momentum and pickup | 70 | 14 | 1.84 pt |
| Both with [late input recovery](../ports/web/README.md#recover-delayed-touch-input) | 73 | 15 | 0.45 pt |

The 1 ms window corrected two landings with delivered pickup and left 94 unchanged. The [new iPad recordings](https://github.com/cloakyard/glassloom/actions/runs/51804026038/job/160153572964) accounted for both new misses. One lift reached the app 2.14 s late and missed by 19.94 pt. The earlier 45 pt miss is also included. Switch and picker selections matched in all 648 confirmed trials per browser at 15, 30 and 60 Hz.

Recovery changed four strokes. A press delayed by 1.63 s left the binding alone. Three established drags with lifts delayed by 0.74–2.14 s landed immediately at the projected value. Mean error over the release readings fell from 1.80 to 0.73 pt. The other 92 traces stayed unchanged. One fast phone return still missed by 27.33 pt. These are simulator measurements and need independent validation on physical touchscreens.

The [iPhone comparison](https://github.com/cloakyard/glassloom/actions/runs/51804026038/job/160158032927) found a mean stripe-spacing difference of 0.060 pt and a rim difference of 12.37 levels out of 255 over nine held frames. Only one [iPad picker frame](https://github.com/cloakyard/glassloom/actions/runs/51804026038/job/160158032913) qualified. Both used software Vulkan and failed the default precise seek check.

On five eligible held slider frames from the [first medium-speed iPhone capture](https://github.com/cloakyard/glassloom/actions/runs/51777929353/job/160070380089), mean stripe-spacing error was 0.149 pt. Mean absolute RGB error within the outer two points of the rim was 14.24/255. [The comparison](../scripts/webgpu/compare.py) used software Vulkan and excluded one light return where stripes crossed the bevel. Physical iOS 27 and iPadOS 27 remain unverified.

**Redraw requests.** Chromium 161 replayed a 500 ms Space press and a separate first-to-last picker update at 60 and 120 Hz. [Before](https://github.com/cloakyard/glassloom/commit/f005f7f6274c4dd6507667775b648c44096c48a9) and [after](https://github.com/cloakyard/glassloom/commit/89626afd5eac1b1bac0fb1e595d2770f1af57052), the sampled CSS pressure and selection positions were identical. The button requested 2 surface redraws, down from 30 and 60. The picker requested none, down from 22 and 43. These counts measure calls to `invalidate` before the renderer batches work.

**Fresh iPhone replay.** [iOS 26.5 Simulator, both appearances](https://github.com/cloakyard/glassloom/actions/runs/51809341021/job/160176640023) supplied eight more drags. Delivered momentum landed within 0.5 pt on all eight in Chromium, Firefox and WebKit. The mean error across 248 timed release readings was 0.149 pt. The default precise seek still failed the comparison, with a maximum difference of 19.28 pt at rest. All 54 confirmed switch and picker selections per engine matched. The iPad and Mac jobs were cancelled in the queue.

**Stationary holds.** A [controlled clock](../scripts/check-springs-selection.mjs) measured the default Web switch and segmented picker with a stationary finger. The shared motion loop requested 11 paints instead of 21 at 60 Hz and 21 instead of 41 at 120 Hz. Once the lens reaches full lift, it can sleep if the next return is already within the spring's settling thresholds. A release at 205 ms retained the spring velocity. A custom bounce of 0.65 still showed the second dip. These counts measure paint callbacks. GPU timing requires a separate measurement.

The [iPad follow-up](https://github.com/cloakyard/glassloom/actions/runs/51814219037/job/160193923653) on iPadOS 26.5 Simulator matched all 54 switch and picker selections per engine. Delivered momentum landed within 0.5 pt on eight of eight slider strokes, averaging 0.183 pt error over 238 release samples. Default precise seek missed by up to 19.20 pt. The five measurable light-mode frames had 0.120 pt mean stripe-spacing error. Outer rim error fell by 0.459 to 10.849 RGB levels out of 255 compared with `8c767085`. No dark frame qualified for this optical comparison.

### Bitmap layout and template tint

A 64 × 40 RGBA coastline provides opaque, partly transparent and transparent landmarks. SwiftUI and Glassloom used the same bytes for intrinsic 1× and 2× assets, stretch, fit, two aspect-fill crops, two template opacities and a backdrop. Each window showed six states across center, top-left and bottom-right alignment, unclipped fill, a Regular capsule and restoration. Native captures used a 2× Mac on macOS 27.2.1. Linux used X11 and Wayland with software Vulkan at 1× and 2×. [SwiftUI fixture](../reference/interaction/BitmapReference.swift) · [Apple’s image sizing guide](https://developer.apple.com/documentation/swiftui/fitting-images-into-available-space) · [Apple’s template rendering mode](https://developer.apple.com/documentation/swiftui/image/templaterenderingmode/template)

| Runtime | Largest measured edge difference | Worst mean RGB difference per bitmap tile, light / dark | Regular capsule rim difference, light / dark |
| --- | ---: | ---: | ---: |
| Metal, 2× | 0.5 pt | 1.50 / 1.37 | 13.73 / 11.65 |
| Linux, 2× | 0 pt | 1.06 / 1.37 | 13.77 / 11.68 |
| Linux, 1× | 0.5 pt | 2.93 / 2.32 | 16.55 / 13.63 |

Color differences are mean absolute sRGB channel differences on a 0–255 scale. The measured bounds cover both intrinsic sizes, fit and each fill’s edges. We also checked flat source pixels inside both crops to distinguish an incorrect anchor from an incorrect frame. The template swatches check alpha values 0, 88, 160 and 255 against the expected background and tint. Removing the capsule restored the measured artwork exactly. The rim shows a larger remaining optical difference than the underlying artwork. These measurements cover a single bitmap. [Mac measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/images/results.json) · [Linux light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/images/linux/light/results.json) · [Linux dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/images/linux/dark/results.json)

Repeat with `./scripts/compare-images` on a 2× Mac and `./scripts/compare-linux --images` in both appearances. To compare another Linux run with a particular Mac capture, use `python3 scripts/verify-images.py LINUX_RUN --linux light --reference MAC_RUN`.

The [Windows drawing comparison](#windows-bitmap-color-and-shape-comparisons) tested the live bitmap in both appearances.

### Refraction in the default capsule

The first coastline comparison exposed a difference between the circular and continuous capsule paths. The 72 × 32 pt continuous capsule could sample artwork up to 45 pt away at its edge. At Regular strength both paths now limit that distance to the end radius, 16 pt on the coastline. The limit fades toward Clear and Frosted. Standard-contrast active windows use the correction. The face, highlight and shape formulas are the same as in the preceding renderer. [Metal change](../patches/gpui-0.2.2-glass-continuous-bend.patch) · [Portable shader](../shaders/glass.wgsl)

| Coastline rim, mean absolute RGB difference from SwiftUI (0–255) | Light, before → after | Dark, before → after |
| --- | ---: | ---: |
| Mac Metal, 2× | 13.73 → 5.75 | 11.65 → 5.97 |
| Linux X11 and Wayland, 2× | 13.77 → 5.84 | 11.68 → 5.75 |
| Linux X11 and Wayland, 1× | 16.55 → 9.66 | 13.63 → 8.87 |

The coastline measurement includes 2 pt on each side of the mathematical outline. For an independent test, five positions moved gray, plum and teal boundaries under a 76 × 72 pt capsule. Its rim uses the inner 2 pt of a separate SwiftUI shape mask. Across these 15 positions, mean Metal rim error fell from 13.46 to 11.97 in light mode and from 13.43 to 11.68 in dark mode. Two dark rims got worse at the +20 pt position, gray by 1.04 and teal by 0.91. The 16 pt rounded panels on the same backdrop and the stationary panels on solid colors kept identical pixels. The maximum average native repeat difference on either rim was 0.01. [Per-position and per-renderer results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/capsule-refraction/results.json)

We also captured the Mac bitmap at 0%, 25%, 50%, 75%, 100% and back at 50%. The Clear and Frosted endpoints matched their earlier Glassloom pixels exactly, and returning to Regular restored the first Regular frame. SwiftUI provided native Clear and Regular plus the project's Frosted reference composition of thick material under Regular glass. The intermediate settings are Glassloom settings. In eight Linux windows, Left and Right selected the same five strengths. Each measured face was closest to its corresponding Metal capture, and returning to Regular restored the entire Linux window. That run exposed a 16.10-level dark Clear rim difference, investigated in the next study. [Strength comparisons](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/capsule-refraction/strengths/results.json)

Reproduce the static windows with `./scripts/compare-images` and the material sweep with `./scripts/compare-images --strength`. Run `./scripts/compare-shapes` for the moving boundaries. On Linux use `./scripts/compare-linux --images` and `--shapes` in each appearance. The shape grader compares the default capsule to its recorded native error at the same density and tracks the circular control separately. An improvement to the circular control can change the ordering of their scores on a solid background. Regrade the saved pixels with `python3 scripts/verify-bitmap-refraction.py --check-recorded`.

### Clear refraction across capsule sizes

The 72 × 32 pt Clear coastline capsule pulled distant land colors into the water at its rim. Shortening the edge ray to at most 1.25 times the end radius and spreading the transition toward the face brought the light Metal rim difference from 15.70 to 6.24 and the dark difference from 16.10 to 6.79. The face improved from 3.45 to 2.73 in both appearances. On Linux the light and dark rim errors fell to 6.26 and 6.83 at 2×, and 9.36 and 10.05 at 1×. X11 and Wayland matched at each density. The change fades into the existing Regular response between strengths 0 and 0.5 for compact, continuous capsules. [Metal implementation](../patches/gpui-0.2.2-glass-clear-capsule.patch) · [Measurements by renderer and appearance](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/clear-capsules/results.json)

We fitted the response on the coastline. A separate chart repeats the same vertical bars, horizontal bands and diagonal color boundary beneath three sizes. SwiftUI rendered each size, a bare backdrop, and a separate white capsule mask on black. We measured the inner 2 pt of each mask as the rim and the rest as the face, on a common 2× sRGB grid. Each number below is an equally weighted mean of the three rim scores against SwiftUI, in RGB levels out of 255. The Mac ran macOS 27.2.1 (26B131) with standard contrast and transparency. Linux used Mesa llvmpipe. [SwiftUI chart](../reference/interaction/BitmapReference.swift) · [Glassloom chart](../crates/glassloom/examples/images/scene.rs)

| Capsule size | Metal, light 2× | Linux, light 2× | Linux, light 1× |
| --- | ---: | ---: | ---: |
| 72 × 32 pt | 33.18 → 7.83 | 33.28 → 7.92 | 34.78 → 12.79 |
| 104 × 48 pt | 23.05 → 10.20 | 23.10 → 10.26 | 25.73 → 15.10 |
| 140 × 64 pt | 11.52 → 11.21 | 11.54 → 11.25 | 15.28 → 15.41 |

The smallest Mac capsule's horizontal-band rim improved from 50.73 to 9.99. On the largest capsule the diagonal rim worsened from 10.15 to 10.44 and the horizontal-band face from 4.74 to 6.22. Returning to Clear restored the original Clear pixels in all ten Glassloom window configurations. Regular and Frosted produced identical pixels before and after in those windows. A separate 248 × 76 pt circular Metal control matched all 33 earlier crops in each appearance, including the full 21-stop strength sweep. The HLSL and WGSL each replayed 36 Linux crops per appearance on the Mac GPU. A live Windows comparison and a hardware Vulkan run are pending. [Large circular control hashes](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/clear-capsules/circular-controls.json)

A separate light-mode repeat sampled the first Clear draw after a 450 ms wait. Both X11 windows still showed the bare chart. Both Wayland windows showed Clear, and all four windows restored Clear at the final step. The capture script now retains an early duplicate, then waits for the pixels to change before grading the settled state. The subsequent timing study follows the first key through to the visible chart. [First-sample classification](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/clear-capsules/first-draw/results.json)

Reproduce with `./scripts/compare-images --clear-chart`, then `./scripts/compare-linux --images --clear-chart` in light and with `GLASS_APPEARANCE=dark`. Use `./scripts/compare-images --strength` for the coastline and `python3 scripts/verify-clear-capsules.py --check-recorded` to grade the archived windows.

### First Clear draw on software Vulkan

Adding nine standalone capsules took about half a second on the first draw with the general Linux shader. We compared a pipeline specialized for ordinary active surfaces with the general pipeline in the same build. A fresh process received C after showing the bare chart. The recorder sampled a 4 pt strip through the horizontal bands at all three capsule sizes. Each sample had to match the expected state at every size. The next keys moved through quarter strength, Regular, Frosted, Clear, bare and Clear again. SwiftUI received the same transitions except for Glassloom's intermediate quarter stop. [Window recordings and timelines](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/clear-capsules/timing) · [Grader](../scripts/verify-clear-timing.py)

| First settled Clear sample | General pipeline | Standalone pipeline | Standalone after an earlier draw |
| --- | ---: | ---: | ---: |
| X11, 1× and 2× | 489–513 ms | 382–397 ms | 24–52 ms |
| Wayland, 1× and 2× | 468–480 ms | 355–373 ms | 27–44 ms |
| SwiftUI, Mac 2× | — | 29–39 ms in the native renderer | 21–29 ms |

Linux ranges cover the upper bounds from two fresh processes per pipeline, compositor, density and appearance. The second set reversed pipeline order. The new first-draw interval ended before the old interval began in all 16 paired comparisons. Across those runs, the median upper bound fell from 485 to 378 ms. Median pipeline construction fell from 175 to 162 ms. Construction accounts for only part of the delay. The Linux clock starts in the example's input handler, which excludes virtual keyboard connection and key-release delays. The lower bound comes from the start of the last stale grab. The upper bound comes from the end of the first grab in the settled sequence. SwiftUI used ScreenCaptureKit presentation timestamps on macOS 27.2.1 at standard contrast. An endpoint was within 0.5 of an RGB level of its final stream image at each size, with the destination also checked against the independent still. The Linux strips matched their archived stills exactly. [Per-input bounds and build times](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/clear-capsules/timing/results.json)

The CPU adapter compiles the same WGSL with group, button and inactive shading disabled when the first frame contains only eligible surfaces. Clear, intermediate strengths, Regular and Frosted share that pipeline. A first frame containing a glass button or group already needs the general pipeline. If a group first appears later, its first draw can still incur compilation. All 48 full window captures matched their archived RGB pixels. Each of two offscreen sweeps matched the full-snapshot reference in 144 additional comparisons spanning 21 strengths, lifted slider thumbs, clipping, opacity, fractional scales and transitions to general controls. Hardware Vulkan and live Windows need separate measurements. [Full window hashes](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/clear-capsules/timing/settled-rgb.json) · [Offscreen comparisons](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/clear-capsules/timing/regions)

The first implementation compiled a second shader when an ordinary panel shared a window with a newly pressed slider. In all four dark X11 runs on two CPUs, the accessibility value advanced from 95% to 75% while the first press screenshot still showed the resting thumb at 95%. The renderer now reuses the surface shader for the lifted thumb when a prepared lens pipeline is unavailable. Across all eight repeat windows, the first press showed the lifted thumb at 75%. All 64 subsequent drags stretched and recoiled, and each thumb was within 1 pt of its target in the first scheduled sample at 32 ms. [Before and after first presses](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/clear-capsules/timing/slider-press/results.json) · [Drag measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/clear-capsules/timing/slider-press/load-summary.json)

Run `./scripts/compare-images --clear-chart --first-draw` on a 2× Mac. On Linux run `./scripts/compare-linux --images --clear-chart --first-draw` and append `--general` for the control. Repeat with `GLASS_APPEARANCE=dark` and reverse the launch order for a second set. Use `python3 scripts/verify-clear-timing.py --check-recorded` to check the archived timings.

### Adaptive color and gradients

The [native SwiftUI scene](../reference/interaction/GradientReference.swift) and [GPUI scene](../crates/glassloom/examples/gradients/scene.rs) draw six 160 × 112 pt fills and three swatches. The second frame reverses the horizontal axis, moves the intermediate stop from 36% to 68%, moves the centers and rotates the full sweep. A third frame varies stop opacity independently. The fourth returns to the first. All ten GPUI windows restored the measured region exactly.

The first horizontal strip in light mode favored Oklab interpolation. The mean absolute error of the three sRGB channels was 13.11 levels for direct sRGB interpolation, 5.30 for linear light and 0.44 for Oklab in a numerical fit to the column averages. This fit describes one reference strip. The table below uses the rendered images, including diagonal clamping, a nonzero inner radius and the seam on a 240° sweep.

| Largest tile mean absolute error, out of 255 | Opaque gradients | Varying opacity | Solid swatches |
| --- | ---: | ---: | ---: |
| [Mac at 2×](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/gradients/results.json), light | 1.369 | 3.300 | 7.333 |
| Mac at 2×, dark | 1.335 | 1.452 | 1.667 |
| [Linux at 1× and 2×](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/gradients/linux/light/results.json), light | 1.665 | 3.352 | 6.667 |
| [Linux at 1× and 2×](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/gradients/linux/dark/results.json), dark | 1.651 | 1.885 | 2.000 |

The rotated seam showed that angular fills use unit coordinates. With physical angles the shifted light Mac tile averaged 15.35 levels of error. Using the unit rectangle and blending endpoints over about 1.4° reduced that to 0.77. The blend width is an empirical fit. A 1× pixel can span opposite sides of a 2× seam, with single-channel errors as high as 221. The largest swatch discrepancy is the half-opacity adaptive color on a light background. Color management, wide gamut and compositing still need work.

The [grader](../scripts/verify-gradients.py) converts embedded profiles to sRGB, repeats 1× pixels on the native 2× grid and checks each tile’s mean, 99th percentile and peak or seam outliers. It grades the fills before glass. The [live example](../crates/glassloom/examples/gradients.rs) shows Clear, Regular and Frosted over the fills. Its screenshots illustrate the effect separately. Linux used software Vulkan on X11 and Wayland. The [Windows comparison](#solid-colors-and-gradients) covers the same settled tiles at 96 DPI. Hardware timing during animation remains open.

Reproduce the initial interpolation and angle fits with `python3 scripts/fit-gradients.py`. Run `./scripts/compare-gradients` on a 2× Mac and `./scripts/compare-linux --gradients` with `GLASS_APPEARANCE=light` and `dark`. Regrade the archived captures with [the archived replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/scripts/check-preview).

### Nested corners and vector paths

The [SwiftUI reference](../reference/interaction/PathReference.swift) and [GPUI scene](../crates/glassloom/examples/paths/scene.rs) draw the same panels and paths in four states. The first parent has a 38 pt circular radius and an 8 pt inset. The second uses 48 pt and 18 pt. Both leave a 30 pt inner radius. The third uses 20 pt and 24 pt, making the inner corners square. The last state restores the first.

At a 30 pt radius, SwiftUI’s ContainerRelativeShape inherits a circular edge and ConcentricRectangle follows a continuous curve. Their masks differed by 224 device pixels in the standard 2× frame. The third panel introduces a new 26 pt container. Its innermost radius follows the nearer container and changes from 20 pt to 12 pt. Glassloom accepts the enclosing geometry explicitly. This study covers equal insets on a circular rounded rectangle.

The lower two paths share a cubic upper edge, two quadratic lower segments and an inner rectangle. Four pointer probes per path test a miss, a filled side, the center and the other side. The SwiftUI gesture and GPUI mouse-down handler both check local point containment. Reversing the rectangle removes the center from the nonzero path. Even-odd always excludes it. All 32 classifications per run matched. These probes test filled-area membership. Native gesture cancellation, stroke hits and screen-reader navigation need separate checks.

The canvas clips two translated rectangles, reverses their order and draws a cubic stroke after leaving the clip. The [grader](../scripts/verify-paths.py) measures intersection divided by union for each mask on the 2× grid and checks layer order, clip leakage, corner profiles, center holes and restoration independently.

| Lowest overlap across both appearances | Corners | Path fills | Clipped layers | Stroke |
| --- | ---: | ---: | ---: | ---: |
| [Mac at 2×](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/paths/results.json) | 99.85% | 99.60% | 99.65% | 96.92% |
| [X11 and Wayland at 2×](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/paths/linux/light/results.json) | 99.76% | 99.78% | 99.85% | 99.20% |
| [X11 and Wayland at 1×](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/paths/linux/dark/results.json) | 99.47% | 99.09% | 99.04% | 92.29% |

The 1× dark stroke measured 92.29%. The best possible binary mask on that grid reaches 92.58% when each output pixel must cover a whole 2 × 2 block of reference pixels. That bound describes this measurement only. It does not grade color or antialiasing quality. Linux used software Vulkan. For Windows at 96 DPI see the [layout replay](#windows-layout-and-range-controls). Arbitrary masks and animated changes remain open.

Run `./scripts/compare-paths` on a 2× Mac and `./scripts/compare-linux --paths` in both appearances with `GLASS_APPEARANCE=light` and `dark`. Regrade saved captures with [the archived replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/scripts/check-preview).

### Shape outlines and glass

The [SwiftUI fixture](../reference/interaction/ShapeReference.swift) and [GPUI scene](../crates/glassloom/examples/shapes/scene.rs) draw a rectangle, two types of rounded rectangle, a circle, an ellipse and a capsule. The frames change from 128 × 64 pt to 64 × 88 pt with right-to-left layout, then show a 4 pt inside stroke at the original size. The final frame restores the fills. The lower row compares implicit Regular glass, a circular capsule and a circle on a uniform teal backdrop.

On macOS 27.2.1 the native `DefaultGlassEffectShape` path equaled the continuous capsule and differed from the circular capsule at both sizes. To recover the curve, we inspected `path(in:)` for 18 widths from 64 to 285 pt at a height of 64 pt and eight continuous rounded rectangle radii from 1 to 32 pt. The [vector check](../reference/interaction/ContinuousCorners.swift) found a maximum deviation of 0.00042 pt between the fitted and native first-quadrant control points. This measures the fitted coordinates before rasterization. Each quadrant has three cubic Bézier segments. The shoulder between the straight edge and the broader arc occupies up to 0.529 radii and shortens as the frame approaches a square.

Glassloom fits those segments to single surfaces. The shader folds the quadrant along its diagonal, projects onto the selected cubic twice from an initial chord estimate, then uses the tangent to compute the surface normal and signed distance. The Regular rim keeps more of the backdrop hue. The opaque path uses the same control points. Single lenses encode the curve choice in unused negative spacing. Joined groups keep their existing geometry. The explicit circular capsule stays beside the default shape as a control. Crops of that capsule and the circle were pixel-identical to the prior renderer in all 40 original frames.

| Lowest mask overlap | Mac 2× | Linux 2× | Linux 1× |
| --- | ---: | ---: | ---: |
| Six solid shapes | 99.46% | 99.71% | 98.74% |
| Inside borders | 95.39% | 96.95% | 89.18% |
| Three glass silhouettes | 99.37% | 99.37% | 98.55% |

The [grader](../scripts/verify-shapes.py) converts tagged captures to sRGB and divides the intersection of each pair of masks by their union. For solid colors it assigns each pixel to the closer of foreground and background. For glass it thresholds the green channel halfway between the backdrop and center. All masks are compared on the 2× reference grid. Each 1× pixel covers four samples. On the light ellipse border, even the best aligned binary 1× raster can reach only 89.58%. The measured overlap was 89.18%. The grader computes that ceiling from the native mask and requires each 1× border to land within one percentage point. This bound concerns binary coverage only. It does not describe antialiasing quality.

The [Mac captures](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/shapes/results.json) and [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/shapes/linux/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/shapes/linux/dark/results.json) Linux runs compare both renderings against the same SwiftUI target. Each sample contributes equally. The numbers below measure mean absolute RGB error out of 255 in a 2 pt band. Smaller values are closer. The comparison includes both the curve and the rim shading change.

| Band and sample count | Circular | Continuous | Samples closer |
| --- | ---: | ---: | ---: |
| Default glass on teal, inner rim | 13.328 | 8.263 | 20 of 20 |
| Glass on gray, plum and amber, inner rim | 13.742 | 7.787 | 60 of 60 |
| Opaque fill, inner edge | 2.215 | 2.287 | 12 of 30 |
| Opaque fill, outer edge | 3.230 | 1.641 | 30 of 30 |

On teal, each wide and tall default lens improved both silhouette overlap and rim error. Across all three teal silhouettes, the largest interior error was 5.69 and the largest rim error was 19.54. The color study uses an independent white SwiftUI mask for a 128 × 64 pt panel with a 16 pt radius and a 76 × 72 pt default lens. The largest interior error there was 9.20. In the [first continuous capture](https://github.com/cloakyard/glassloom/tree/0a56b472/evidence/interaction/shapes), nine gray rims were worse than circular controls. The new shader adjusts the brightness of low-chroma faces, narrows the side reflection on compact dark lenses and accounts for how much of the crest fits in a pixel. Across 20 gray samples the mean rim error fell from 7.787 to 4.973 and interior error from 3.867 to 1.163. All 20 were closer in both regions. The compact dark Mac rim went from 5.303 to 2.564. The other 40 plum and amber rim scores were unchanged.

The bottom row compares explicit opaque fills at radii of 16, 24 and 32 pt with matching SwiftUI colors. Reduce Transparency was off. Finer subdivision helped the Linux opaque path, while the standard Mac path retained the smaller inner error.

Linux used Mesa software Vulkan on X11 and Wayland. Both WGSL and translated HLSL passed comparisons against 74 X11 crops per appearance on a Metal host, including all six lenses at five boundary positions and three additional gray levels at both scales. The [Windows shape comparison](#shape-hits-outlines-and-moving-glass) subsequently checked the settled contours and rectangular clipping at 96 DPI. Hardware Vulkan and Windows frame-by-frame tracking remain open.

All ten GPUI windows restored the measured content exactly. The [21 pointer positions](../reference/interaction/shapes.points) produced the same shape names and background misses in every window. SwiftUI used a content shape and a tap gesture. The GPUI host tested the filled contour on pointer down. This checks targeting only. Drag cancellation, focus and assistive actions need separate tests.

Reproduce the [Mac report](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/shapes/results.json) with `./scripts/compare-shapes` on a 2× Mac. For the [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/shapes/linux/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/shapes/linux/dark/results.json) X11 and Wayland captures, run `./scripts/compare-linux --shapes` in Docker and repeat with `GLASS_APPEARANCE=dark`. These runs used software Vulkan. Regrade all archives with [the archived replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/scripts/check-preview).

#### Glass over a shifting boundary

In the [Backdrop comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/site/src/components/ShapeStudy.astro), the panel and compact lens stay fixed. A hard boundary between two grays, plum and amber, or teal and cream shifts from −40 to +40 pt in 20 pt steps and returns to −40 pt. SwiftUI uses continuous corners. GPUI repeats the same sequence with continuous and circular corners. Each image is a settled capture. This measures the color response at known positions. It cannot establish how quickly a frame appeared or whether an animation skipped frames.

The grader checks the exposed strip against the expected colors and location. For each of the six lenses it verifies that the average interior RGB change points in the same direction as SwiftUI’s. It measures each of the five distinct positions once, then compares the signed RGB changes across all five moves including the return. The table averages 300 lens comparisons per metric across ten windows. The 2 pt rim comes from the same independent SwiftUI mask as the color study.

| Mean absolute error out of 255 | Circular | Continuous |
| --- | ---: | ---: |
| Rim at each position | 15.049 | 12.196 |
| Interior at each position | 5.748 | 5.436 |
| Rim change between positions | 11.180 | 10.228 |
| Interior change between positions | 5.611 | 5.687 |

The improved rim response and the small regression in interior change were consistent across all ten windows. Both GPUI sequences restored the initial pixels exactly. SwiftUI’s return differed by up to four levels in one light pixel. The grader also limits mean return error to less than 0.01.

The bottom row stays on three gray levels held out from this adjustment, with sRGB values of 48, 153 and 229 at radii of 16, 24 and 32 pt respectively. Across 30 samples, mean rim error fell from 11.326 to 6.901 against circular controls. All interiors improved. Four rims were worse, at levels 153 and 229 in light mode on both 1× Linux backends. Tone and radius vary together here, so the study cannot isolate which caused those misses.

#### Clipping glass while the backdrop moves

A 128 × 64 pt panel stays at its original size inside a 104 pt clip. A 4 pt green stripe crosses the cut and the exposed background. The [SwiftUI fixture](../reference/interaction/ShapeReference.swift) uses a leading-aligned frame and `.clipped()`. The [GPUI example](../crates/glassloom/examples/shapes/scene.rs) puts the original lens inside a narrower parent with `overflow_hidden()`. Below it, an unclipped compact lens responds to the same boundary and a third lens stays on a fixed gray.

On a 2× M2 Max Mac, a [shared recorder](../reference/interaction/ShapeMotion.swift) requested a window stream at 120 Hz. It copied the same six horizontal rows from each complete buffer in sRGB. Five long holds establish each lens’s appearance at known offsets. The probe then moves the background in 20 pt steps from −40 to +40 pt and back, first with a 50 ms wait between commands and then with 16 ms. The timeline records actual command and presentation timestamps. The [grader](../scripts/verify-shape-motion.py) registers all three exposed boundaries and identifies the closest held position independently on three panel rims, three panel faces and three compact faces.

Across [the first run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/shapes/motion/mac/results.json) and [the repeat](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/shapes/motion/repeat/results.json), both apps showed all 128 commanded moves in order across both appearances and speeds. Every sampled lens cut matched the exposed position in all 1,646 complete buffers, including repeated frames. The first fast move appeared 14.1–20.9 ms after the first command in SwiftUI and 24.6–34.9 ms in GPUI across the four paired recordings. Each run uses its own command timestamps. These intervals end at the window capture presentation timestamp. Physical display latency needs a separate measurement. The sampled trailing area showed bare backdrop and the foreground stripe kept its color. At rest the visible part of the Metal panel differed from the original unclipped panel by 0.09 RGB levels in light mode and 0.18 in dark mode, averaged out of 255. The equivalent native capture differences were 0.46 and 1.23.

| First run, mean absolute RGB error against SwiftUI on the held scanlines | Light | Dark |
| --- | ---: | ---: |
| Panel face | 5.59 | 5.60 |
| Compact face | 6.31 | 5.21 |
| Panel rim | 7.51 | 8.48 |

On [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/shapes/motion/linux/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/shapes/motion/linux/dark/results.json) software Vulkan, X11 and Wayland captured all five positions and a return at 1× and 2×. The entire visible panel region outside the stripe matched the previous unclipped GPUI capture pixel for pixel. The full cut exposed the backdrop, the stripe stayed intact and every window restored its starting image. These 48 stills measure settled paint and optical response. Timing on physical Linux GPUs, native Windows, curved and animated clips, and scroll-event-to-display latency remain open.

#### Metal buffering during the reversal

Eight more GPUI windows ran the same commands with two and three Metal drawables, exchanging launch order in each appearance. Each recording retained the live layer’s drawable count. [Both buffer counts](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/shapes/motion/buffers/results.json) produced identical sRGB scanlines at all five held offsets in each paired launch.

| Median fast-command to capture time | Three drawables | Two drawables |
| --- | ---: | ---: |
| Light, three first | 32.11 ms | 19.98 ms |
| Light, two first | First step missing | 32.17 ms |
| Dark, three first | 28.84 ms | 30.30 ms |
| Dark, two first | 30.64 ms | 30.04 ms |

The two-buffer windows showed all 64 slow and fast moves. Three buffers showed 63 of 64. In the light window opened after the two-buffer run, the exposed edge jumped from −40 to 0 pt and the captured lenses followed it. The missing −20 pt frame makes a median across all eight fast commands unavailable for that run. All eight windows returned to the starting position. With one trial per order and appearance, the timing benefit varied. Glassloom retains the per-window option and the default of three drawables. Reproduce with `./scripts/compare-shapes --motion --buffers`.

### Sidebar selection and disclosure

The [native view](../reference/interaction/SidebarReference.swift) uses a SwiftUI sidebar list with a selection binding. It contains two sections, a mutable ForEach, an explicit DisclosureGroup, a recursive OutlineGroup and numeric badges. The [Rust view](../crates/glassloom/examples/sidebar/scene.rs) uses the public list with a flat sidebar fill calibrated to the recorded window. The example puts glass on a separate detail panel. This test covers settled sidebar behavior and placement. It does not establish live material parity.

The [20 steps](../reference/interaction/sidebar.steps) replay pointer and arrow input along with model edits. The SwiftUI harness mutates favorites directly. The GPUI example routes the same edits through M, I and D. The list starts with a gray selection. Clicking Saved focuses the list and turns the selection blue. Saved follows its ID through reversal, insertion and removal. Down skips the Library heading, Right expands Local. A second Right keeps Local selected without another change callback. Down then chooses Recent.

| Checkpoint | Bound selection | Visible result |
| --- | --- | --- |
| Close Local | Recent | No highlight moves to Projects |
| Open Projects and Design | Recent | The hidden selection stays bound while new rows appear |
| Click Icons, then press Left | Design | The parent becomes selected |
| Fold Projects | Design | Its rows and selection highlight disappear |
| Reopen Projects | Design | The highlight returns and Design still exposes Icons |
| Left, Down, Up | Design | The branch closes, selection visits Notes and returns |

The [Mac results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sidebar/results.json) and Linux [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sidebar/linux/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sidebar/linux/dark/results.json) results cover ten GPUI windows across two appearances, including X11 and Wayland at 1× and 2× on software Vulkan. The [grader](../scripts/verify-sidebar.py) checks each recorded selection, marker identity, 12 pt indentation step, header, visible chevron direction, selection band and count presence. It checks badge width by digit count and the trailing edge. It does not read individual digits. The row markers and highlights landed at the same positions. Badge ink ended within 0.5 pt on Mac and 1 pt on Linux. Header center differences reached 0.25 pt and 0.75 pt respectively.

After each Linux pointer replay, AT-SPI opened Design and selected Icons. Focus and selection followed the new row. The pinned AccessKit adapter reports the expanded flag as false even with Icons visible. The disclosure action therefore changes its name from Expand Design to Collapse Design. The missing state remains an accessibility gap. The Mac run does not test VoiceOver. Expansion timing, renaming the selected item, multi-selection and non-sidebar uses of these SwiftUI APIs need separate comparisons.

#### Keyboard scrolling between sections

At 96 DPI, Windows reproduced the 20 full-height SwiftUI sidebar states. Reordering and inserting Favorites kept Saved selected. Closing Projects hid the highlight while preserving Design’s selection, and reopening restored it. The visible “Favorites” and “Library” titles appeared in UI Automation, while arrow navigation skipped the headings. Header ink centers differed by at most 0.75 pt and badge right edges by at most 1 pt. [Windows frames and selection measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sidebar/windows/light/results.json)

In a 192 pt window, keyboard navigation revealed Archive at the bottom of the viewport, then scrolled another 42 pt to Projects. SwiftUI left 10 pt below the last row. Glassloom originally stopped flush with the bottom. It now reserves that inset for an overflowing sidebar. The selection, highlight and scroll offset matched SwiftUI at all 12 stops, including the return to Inbox. Repeating the sequence at 215 pt exercised partially clipped rows. The largest offset error was zero at both heights. Pinned headers, independent section collapse and wheel momentum remain open. [Earlier Windows scroll positions](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sidebar/scroll/windows/before/results.json) · [192 pt comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sidebar/scroll/windows/light/results.json) · [215 pt comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sidebar/scroll-215/windows/light/results.json)

A fresh Mac replay also exposed an appearance difference. In sRGB, the light sidebar background was (230, 229, 228) in SwiftUI and (223, 223, 224) in Glassloom. The dark values were (75, 74, 73) and (69, 69, 70). Rebuilding the original SwiftUI fixture produced the same new colors. The original fixed-background check failed on those frames. A [later paired comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/outline-menu/README.md) used the current SwiftUI samples throughout all 40 states. The revised standard Mac palette matched the background, inactive selection and active selection in both appearances. [Original and repeated background samples](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sidebar/appearance-repeat/results.json)

The [AppKit replay](https://github.com/cloakyard/glassloom/actions/runs/49152102245) follows a separate pair of 1× sidebar windows with Reduce Transparency and Reduce Motion on. The same accessible Saved row moved through reversal, insertion and removal. The probe invoked eight AppKit actions in each appearance, including selecting Icons two levels deep and folding Projects. A hidden selection left focus on the outline. Reopening the branch restored focus to Design. The two headings stayed separate from the row count.

With Reduce Transparency on, the sidebar uses its own opaque background and shares selection colors with the table. The [first recording](https://github.com/cloakyard/glassloom/actions/runs/49151287236) showed that the ordinary palette missed both native backgrounds. The values below are sRGB samples at the same points in the two appearances. The comparison checks the background at every step and the selection when visible. The ordinary material and a custom system accent retain their existing behavior.

All six sRGB samples now match SwiftUI exactly. Row positions and selection matched in all 20 sidebar states per appearance. Header centers and badge edges differed by at most 1 pt.

| Reduce Transparency | Light in both apps | Dark in both apps |
| --- | --- | --- |
| Background | 246, 246, 246 | 56, 56, 56 |
| Inactive selection | 220, 220, 220 | 70, 70, 70 |
| Active selection | 0, 100, 225 | 0, 89, 209 |

Use `./scripts/compare-sidebar --scroll` for both native scroll heights. On Windows the workflow builds the sidebar example with `windows-glass` and runs `ports/windows/layouts.py` for each viewport. Regrade all three archived sizes with `scripts/check-preview`.

#### Sidebar speech across a scroll boundary

With no pointer input, the [first X11 recording](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sidebar/speech/before/x11-1.json) left focus on the window for all eleven steps. The sidebar example now gives the window a focus handle at startup so the first Tab can enter the list. AccessKit only reports an active descendant when the control has focus.

We replayed the keys in a 192 pt sidebar with Orca 48.1 and software rendering. At 1× and 2× on both X11 and Wayland, AT-SPI reported the expected focused and selected row at all 44 checkpoints. Orca requested the expected words and the monitor captured audible output at 42. All 40 steps after Tab passed, including scrolling to Archive, inserting Shared and returning to Inbox after deleting the selected row.

| Session | Expected speech at 1× | At 2× | Opening events in order |
| --- | --- | --- | --- |
| X11 | 10/11 | 10/11 | Frame focus, selection, Inbox requested, Inbox focus |
| Wayland | 11/11 | 11/11 | Selection, frame focus, Inbox focus |

On X11, Orca requested Inbox before the first Tab. At Tab it requested only the key name. The live X11 comparison still fails on that omission. The [recordings](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sidebar/speech) include speech requests and lossless monitor audio. The check measures audio activity and the requested phrase separately.

Run `./scripts/compare-linux --sidebar --orca x11` and `./scripts/compare-linux --sidebar --orca wayland` in separate sessions. Use `python3 scripts/verify-sidebar-speech.py --check-recorded --audio` to verify the archived [results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sidebar/speech/summary.json), including the two misses.

### Table selection and column resizing

The [library table](integration.md#build-a-table) plays the same 24 inputs and resting states in SwiftUI and Glassloom. The macOS 26.7.3 and Windows Server 2022 [recordings](https://github.com/cloakyard/glassloom/actions/runs/49147921147) cover light and dark at 1×. Linux X11 covers light at 1×, 1.25×, 1.5× and 2×. Headless Sway 1.10.1 covers both appearances at 1× and 2× with Xwayland disabled. Each Linux run adds two scroll thumb drags and a Shift range that grows and shrinks.

| Interaction | Measured result |
| --- | --- |
| Sort by track count, reverse, then restore title order | Cascade moves from row 2 to 10 to 4 to 2. On Windows, X11 and Wayland the retained accessibility object reports all four positions. |
| Drag the first divider 36 pt | The column widths change from 242, 172 and 109 pt to 278, 161 and 84 pt. Returning the divider leaves the middle column at 161 pt. |
| Hide Genre after returning the divider | The first implementation gave Tracks all the spare space. The native grid caps Tracks at 194 pt. Glassloom now respects that maximum and gives Title the remaining 329 pt. |
| Show Genre again | Title, Genre and Tracks end at 248, 161 and 114 pt respectively. |
| Close Albums after selecting Blue Hour | The selected ID survives collapse. No visible row takes the highlight. AT-SPI reports focus on the table until the next visible selection. |
| Advance to Wind | The last row leaves 10 pt below the highlight. The outgoing row clips at the header edge, including the 5 pt area above the first resting row. |

The [edit replay](https://github.com/cloakyard/glassloom/blob/dev/ports/table_edits.steps) adds 37 Glassloom states per configuration. It opens the shared glass menu by secondary click and Shift-F10, dismisses and activates commands, drags a row, moves it with Alt-Up and Alt-Down, swaps siblings and moves an open folder. Windows exposes the popup in UI Automation and restores the table when it closes. Linux AT-SPI retains the table in the tree and moves focus to the popup.

We invoked **Move down** and **Move up** through UI Automation on Windows and AT-SPI on Linux. The Mac probe used the arrow keys and Return. Both upward commands were disabled for the first row. The last row disabled Move down. All three hosts restored the selection on Cascade. This measures accessible actions and focus. Speech output is still untested.

Holding the pointer at y = 325 pt scrolled to the last row and drew a 2 pt insertion line at y = 318 pt. Escape brought the first row back without a move. Repeating the hold and releasing appended Cascade below Wind. A hold at y = 94 pt then moved the viewport to the top and showed a line at y = 97 pt. We check the line across the row, excluding the area under the pointer tip in the upper Wayland capture. The grader checks the cumulative number of requests at each step and all nine destinations. A release over the header, a cross-parent drop and a drag while sorted must send no request.

The [Linux driver](https://github.com/cloakyard/glassloom/blob/dev/ports/linux/table.py) also checks an interruption between recorded steps. It drags Harbor to the bottom and follows the same accessible row through 91 points of scrolling. Shift-F10 opens the menu while the pointer is still held. After release and dismissal, Harbor must regain focus at its original position without a move.

The native reference supplies 15 additional layouts. Two come from invoking enabled commands in a host-supplied AppKit menu on the SwiftUI outline. The others use model changes, column visibility or an explicit scroll to the first or last row. The native table did not expose its SwiftUI context menu through AppKit’s menu lookup. These comparisons cover the resulting row order, indentation, selection, fitted widths and scroll bounds. Native context-menu tracking and the speed of native drag autoscroll remain open.

The 12 configurations add up to 764 Glassloom observations. The two native appearances contribute another 78 reference images. The [comparison script](https://github.com/cloakyard/glassloom/blob/dev/scripts/verify-table.py) checks rendered ID markers, selection bands, column dividers and scrollbar bounds against the native recording. The toolbar uses the shared glass surface. The Mac runner had Reduce Transparency and Reduce Motion enabled. Its optical match and typography are outside this test. Physical display scaling remains open.

A second Mac pass substitutes 17 AppKit actions among the same 61 steps in each appearance. It selects rows, changes disclosure, sorts through the column elements, opens contextual menus and invokes their commands. Cascade kept the same accessibility element while sorting and moving between siblings. When sorting placed it at the bottom edge, the reported row height fell from 24 to 15 pt. Hiding Genre removed its header and its cells. Opening a menu transferred focus away from the outline and dismissal restored the visible selection.

The [outline comparison](https://github.com/cloakyard/glassloom/blob/dev/scripts/verify-outlines.py) reads the public NSAccessibility interface in the fixture process. It checks the visible rows against the captured pixels, the SwiftUI layout and host callbacks. It does not measure VoiceOver speech or external process navigation. Run `python3 scripts/verify-outlines.py --check-recorded` to regrade both controls. The [recordings](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/outlines) retain the action target and the accessible hierarchy for every step.

Run `python3 scripts/verify-table.py --check-recorded` to regrade the saved captures. For new Linux measurements run `./scripts/compare-table-linux` with Xvfb, xdotool, ImageMagick and AT-SPI available. For Wayland use `./scripts/compare-table-wayland` with Sway, grim, wtype, jq, Vulkan tools, GTK desktop portal, D-Bus and AT-SPI installed. Both runners start isolated sessions. The [desktop comparison workflow](https://github.com/cloakyard/glassloom/actions/workflows/table.yml) records both macOS implementations and the Windows example.

#### Direct contact in lists and tables

The [Field Recordings view](../crates/glassloom/examples/rows/scene.rs) pairs a list of stations with a table of clips. Each has a branch and a scrollable viewport. The [Wayland](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/rows/linux/wayland-touch.json) and [X11](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/rows/linux/x11-touch.json) recordings agree on 222 steps across six scale settings. The first 157 samples also drive the Win32 and AppKit tests. A small motion across a row edge or from a disclosure into its label produced no selection. Panning 88 pt moved two rows. The next tap selected Clip 04.

On Linux, shifting the table by 16 pt during a touch or mouse drag left the folder in place. A fresh touch at the original grip moved Clip 01 and its child to the end. During a mouse resize the app replaced the 225 pt column width with 235 pt. Releasing the mouse elsewhere kept 235 pt.

On Linux, Windows and macOS, holding Station 03 opened its actions while Station 02 stayed selected. A tap over another row dismissed the menu without selecting that row. Holding Clip 03 and releasing over Select Clip 03 left Clip 02 selected. Only a fresh tap changed the selection. Pausing over the grip still allowed a drag. On Linux the replay also waited past the hold deadline after a row replacement and after keyboard navigation in each control. No stale menu appeared.

Adding Clip 03 left both Clip 02 and Clip 03 selected through cancellation of the next contact. Removing Clip 03 kept it as the range anchor. Selecting a range back to Clip 01 included the child, Clip 02. Clear selection then removed all three. After sorting by seconds, the range from Clip 20 through Clip 18 selected the first three rows in display order. The Linux trace records membership separately from the cursor. AppKit and UI Automation report the selected rows visible in the viewport.

The [group replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/table/groups.json) selected Clip 04 first and added Clip 03. Pulling the grip on Clip 04 above the open folder produced a single request for 03 and 04 in that order. Both rows stayed selected when moved back. A mixed selection of 02 and 03, a drop on a child, a cancelled drag and a second contact produced no request. [AppKit](https://github.com/cloakyard/glassloom/actions/runs/50233503622) and [Windows](https://github.com/cloakyard/glassloom/actions/runs/50233503590) produced the same 37 callbacks for 163 inputs. These are simulated contacts.

The [Music Library comparison](https://github.com/cloakyard/glassloom/actions/runs/50233503673) follows Cascade and Dawn through 24 states per appearance on Mac and Windows. A separate SwiftUI table moves the same two IDs with `IndexSet` and reads back the selected rows from AppKit. The six shared states agree on root order and membership. The Glassloom replay also checks the expanded children, cursor, painted highlights, edge scrolling, menu dismissal and a late mouse release after the keyboard changes the selection. The SwiftUI study measures host edits and selection only. It does not exercise a SwiftUI drag recognizer.

The [column study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/table/columns.json) tracks the order of stable column keys separately from the row order. The SwiftUI outline’s AppKit table disabled user dragging. Calling `moveColumn(0, toColumn: 2)` directly moved the original column objects from indices 0, 1, 2 to 1, 2, 0 and retained their widths and selected row. Glassloom adds user dragging as an opt-in behavior. The [desktop replay](https://github.com/cloakyard/glassloom/actions/runs/50254615773) checks the rendered row marker and insertion line as well as the state callback. All 21 states agreed across 12 recordings. Those include light and dark on Mac and Windows, four X11 scales and two Wayland scales in both appearances. Windows UI Automation reported Title in position three, then two. After the sort on Tracks, Escape returned focus to Releases. Use `scripts/compare-table-linux --columns` or `scripts/compare-table-wayland --columns` for the [same inputs](../ports/table_columns.steps) on Linux.

On Linux, AT-SPI reported the heading’s new position after each keyboard move. [Simulated touch on Wayland](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/table/linux/wayland-touch.json) and [X11](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/table/linux/x11-touch.json) preserved a two-row selection across a drag, cancellation, an intervening host edit, a divider resize and a tap to sort. The [Web consumer](../site/scripts/test-table-consumer.mjs) exercises mirrored layouts, overlapping contacts and a focused text input inside a moving cell. These tests leave physical input and screen reader speech open.

The [exact-width study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/table/widths.json) extends the column replay with 30 more states. Each of the 12 configurations matched all 51 states. The recordings cover both appearances on macOS and Windows, four X11 scales and both appearances at two Wayland scales. After moving Tracks to first place, its range was 84–194 points. Entering 195 and pressing Return left the draft open. The partial value `130.` disabled Apply. Committing 130.5 points left Genre at 172 and reduced Title from 242 to 220.5. A secondary click on Genre opened its new range of 114–238.5. Escape discarded the draft. Committing the upper limit left Title at its minimum of 154. The comparison checks both the reported widths and the position of the colored marker in Title.

The Linux touch replay tapped a divider, cancelled a press on Apply, committed 140.5 points, then opened Genre with a stationary hold. A host reorder between pressing and releasing Apply left the new order intact and kept the original two rows selected. The keyboard remained on the headless Wayland seat throughout the replay. Removing the test keyboard during an edit had previously dismissed the field when the window lost focus. Physical touch and pen input and on-screen keyboards still need device checks.

Orca originally reported the heading and its position after Apply without the new width. When the editor is enabled, the focused heading now includes the fitted width. Orca 48.1 generated 11 heading announcements and four field descriptions in order on each of X11 at 1× and 1.25× and Wayland at 1× and 2×. Cancel and Escape restored 109 and 172 points. Apply reported 130.5 and 238.5. These checks use Orca’s generated utterances. Audio playback, VoiceOver and Narrator remain open. Run `scripts/compare-table-linux --columns` or `scripts/compare-table-wayland --columns` with `GLASS_TABLE_ORCA` set to the reader executable to include the speech checks.

The [Mac and Windows position study](https://github.com/cloakyard/glassloom/actions/runs/50247947175) drives the same [27 inputs and checkpoints](../ports/table_positions.steps) in light and dark mode. All four captures agree on order, cursor, membership, sort, widths and requests. Each sent exactly three requests. In the [first recording](https://github.com/cloakyard/glassloom/actions/runs/50244766879), moving back to position 2 restored focus to Dawn but left Cascade partly hidden above it. The revised table reveals the full group when it fits. The comparison now checks 48 pt of continuous selection and both colored row markers after moving down, pressing Escape and moving back. Windows UI Automation reported Cancel when Shift-Tab skipped disabled Move, then Move for a valid draft and Releases after submission. The Mac driver dispatches GPUI keystrokes. VoiceOver and Narrator still need a separate speech check.

The [exact-position replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/table/positions.json) checks draft text, button availability, visible row focus, membership, order and callback count. Moving Cascade and Dawn to 12 placed them last. Escape kept them there. Returning them to 2 restored the original order. Moving Blue Hour inside Albums counted only the two children. The X11 run also gathered two nonadjacent rows after an outside tap dismissed the first attempt.

Orca 48.1 generated one destination string per accepted move at 1× and 1.25× on X11 and at 1× and 2× on Wayland. There were 18 in total, including none for cancellation, invalid entries or mixed parents. On Wayland the table ran in Sway and the reader used a private X display for its keyboard map. These are generated utterances. Their timing and surrounding row names varied. Run `scripts/compare-table-linux --positions` or `scripts/compare-table-wayland --positions` to check the editor. Set `GLASS_TABLE_ORCA` to the Orca executable for the speech assertions.

The touch study tapped outside the visible button faces within the 44 pt targets. A cancelled contact left the draft open. Cancel and an outside tap restored table focus. A host reorder invalidated the next draft. Reopening and confirming moved both rows to position five in the new order. [Wayland](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/table/linux/wayland-touch.json) at 1× and 2× and [X11](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/table/linux/x11-touch.json) at 1×, 1.25×, 1.5× and 2× matched all six checkpoints. Use `scripts/compare-touch-wayland --table` and `scripts/compare-touch-x11 --table`. These tests simulate direct contact and use keyboard input for the range and digits. Physical touchscreens and on-screen keyboards still need testing.

With Clip 02 selected, dragging the grip on Clip 01 below Clip 03 moved the open folder and its selected child together. Moving Clip 03 below the folder restored the original order. A cancellation, a second finger and a drop on a child produced no move requests. The [Web table replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/table.json) checks folder movement in Chromium and selection by range in all three engines. In Chromium, cancelling after the source row left the DOM restored the original scroll position.

In the Linux replay, moving Clip 09 to the beginning during a held touch left Clip 04 selected. A fresh tap selected Clip 05 at the same coordinates. Page Down then advanced five visible rows to Clip 11 and a late release preserved that choice. A mouse drag moved Clip 09 after Clip 03 in the 44 pt layout. Holding the grip 4 pt above the bottom edge scrolled the original folder out of view. Escape restored the starting offset. A second hold at the same coordinates followed by release placed Clip 01 and Clip 02 after Clip 20.

Dragging 24 pt changed the first column from 201 to 225 pt and the second from 122 to 98 pt. Escape discarded a later edit. Changing the preferred width to 235 pt from the host during another drag kept that value after release. The next drag stopped at 275 pt, leaving the second column its 48 pt minimum.

The [AppKit recording](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/macos/touch.json) matches all 37 callbacks of the expanded Windows run. It shows the first header growing from 201 to 239 pt, then returning to 201 pt on cancellation. A second finger cancelled a 166 pt preview. On the third drag the width reached 249 pt and returned to 225 pt before release. Only the release sent a change to the host.

On Windows, the [first run](https://github.com/cloakyard/glassloom/actions/runs/49794777818) painted Clip 02 as selected while UI Automation exposed no SelectionItem pattern for the table row. AccessKit Windows 0.29.2 supports this pattern on tree items. Glassloom now uses that role with the description “row” and keeps the grid, column cells and row index. The [two readings of Clip 02](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/windows/rows/selection.json) show the change. The [expanded Windows run](https://github.com/cloakyard/glassloom/actions/runs/51279304947) recorded 37 callbacks. The [64 snapshots](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/windows/rows/rows.json) check selection, complete rows and 44 pt menu commands. After the 88 pt pan, the top inset also showed the bottom 5 pt of Clip 02. Clip 03 was the first complete row. Check how Narrator announces the hierarchy on hardware.

### Touch selection in Trail notes

The [fixture](../crates/glassloom/examples/touch_edit/scene.rs) records the focused field and the endpoints of its selection in UTF-16 units. The title begins with “Café” using a combining accent. Holding the first word selected `0..5`. Dragging across the rest of the title selected `0..11`. Cancelling restored the caret at 11. The multiline drag extended “Visible” to the end of “Return by noon” (`12..42`). A second finger during the next hold restored that range.

The [AppKit](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/macos/touch.json) and [Win32](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/windows/touch_edit/ranges.json) recordings agree on 25 selection changes across 54 simulated samples. Windows also checks focus, the title’s TextPattern selection and password protection after 15 releases. Dragging the first handle past the end of “Café” changed the range from `0..5` to `5..11`. Dragging it back restored the word. The pixel check distinguishes the two blue knobs from a caret and verifies their rows after a drag or cancellation. Windows exposed neither TextPattern nor ValuePattern on the masked field. The replay uses a synthetic value. Selection offsets themselves can disclose the length of a password.

[Wayland](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/linux/wayland-touch.json) at 1× and 2× and [X11](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/linux/x11-touch.json) at 1×, 1.25×, 1.5× and 2× passed all 256 steps. The 202 steps beyond the shared desktop sequence include injecting Japanese marked text through the GPUI input handler, editing a selection and undoing it, and taking over a search with the keyboard. The initial search test failed because the focus path skipped the touch listener. The focused control now cancels the pending hold itself. A swipe moved the first visible offset from 0 to 8 and left the caret alone. The next hold selected “Three” at `8..13`.

In the long note, dragging the end handle below the editor selected through offset 33. With no further motion or refresh requests from the driver, the editor continued to offset 44. Reversing above the editor reached offset 0. A second contact restored the original selection and 40 pt scroll offset. A separate drag ended before its first animation frame. Its last visible line and selection stayed in place. The search handles could cross and cancel. The same drag on masked text left the entire value selected.

The long title contains 80 UTF-16 units, starting with the same combining accent. Dragging the end handle past the right edge first selected `0..55`. Without another move it reached `0..80`. Reversing the drag passed through `0..25` and reached the start. A second finger restored both `0..5` and the original viewport. On a fresh drag, lifting at the end left the final character visible. Left then returned to the start. The replay checks the caret rectangle and the character under the finger at both limits.

In “A אבג B” the first Hebrew letter sits to the right of the other two. The [geometry checks](../ports/linux/examples/fixture_touch/edit/geometry.rs) query both halves of each letter through the input handler in a field and a note. Holding the word selected `2..5`. Dragging its right handle past the following B selected `5..7`. A tap can reach offset 2 from either side of the word. After a cancelled hold the caret returned to the tapped side. Left from the right edge crossed offsets 3, 4 and 5. Backspace at 3 removed the first Hebrew letter and Undo selected that letter again. The search replay checks the same arrow behavior on a Hebrew query. Moving down and back across a shorter line returned the caret to its original column.

The [selection handle](../crates/glassloom/src/editor/contact.rs) used to count at most 50 ms of elapsed time per frame. On a busy software renderer, dragging to the far end of the title stopped at offset 72 or 78 when the 1.2-second check expected 80. The editor now accounts for up to 125 ms per frame. This keeps the drag moving at the requested speed down to eight frames per second and limits the jump after a stall to 45 pt horizontally or 1.75 rows vertically. The six 256-step traces matched the saved selections with the same gesture deadlines.

The first soft break in the long note fell at offset 48. A tap on the end of the first row and a tap at the start of the second row both returned 48. A Right or Left press crossed the break without consuming a letter. A query for the next character always returned the second row, even with the caret on the first. Cancelling a drag restored the original row.

These checks use simulated Linux contacts and the platform’s shaped glyphs. For mixed text, Glassloom uses Unicode bidirectional levels to find each grapheme’s leading and trailing edges. It divides a shared ligature advance evenly among its graphemes. Check font-specific caret positions and native input method windows on each desktop.

The [Web consumer](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/consumer.json) switches a text input and a text area to another document while composition is active. Simulated completion during blur and delayed completion both preserved the old document. The first replacement and undo in the new document restored its original selection. The same consumer simulates a smaller visual viewport, a shifted top edge and a keyboard rectangle over Search. In Chromium, Firefox and WebKit, the active end of a backward selection stayed visible. A long note scrolled inside the field and kept the formatting layer aligned. A keyboard beside the field, pinch zoom, blur and destruction left the surrounding panel in place. These checks do not measure hardware or candidate-window behavior.

### Wrapping and accessibility in mixed text

The [Trail notes check](../crates/glassloom/examples/touch_edit/check.rs) drives a real editor window with simulated pointer and keyboard events. It measures letter bounds through the input handler. In “A אבג B” three Left presses moved from offset 2 to 5 through the Hebrew letters. Three Right presses retraced the same screen positions.

Before the fix, the first line of a repeated Hebrew phrase ended after one letter. The shaper returned glyphs in display order, so the suggested break offsets could decrease. The [wrapping code](../crates/glassloom/src/editor/document/wrap.rs) now fits graphemes in document order, prefers Unicode line breaks and reshapes the result to check the width. An oversized word can break between graphemes. The editor retains the paragraph direction across soft breaks without adding characters to the document.

The [Wayland](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/linux/wayland-direction.json) and [X11](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/linux/x11-direction.json) runs agreed at all six scale settings. The 120-unit sample wrapped at UTF-16 offsets 48 and 96. A continuous sequence of 89 Hebrew letters with vowel marks wrapped at 74 and 148. Each mark stayed with its letter. The fractional scales moved the line origin by up to 0.67 pt. Relative caret distances agreed within 0.01 pt.

In a [second paragraph](../crates/glassloom/examples/touch_edit/continuation.rs), the next row started with “ABCDEFG”. Left initially jumped over all seven letters. Entering the row at its first visible edge now lands beside G. The next Left passes G. Two Right presses return to the previous row. In the Arabic field, one arrow crossed lam and its vowel mark together. Backspace removed both and Undo restored them as one selection.

The [AT-SPI client](../ports/linux/direction_access.py) set three selections and three carets in each configuration. Two selections crossed the change in writing direction. The full field stayed in logical order and the password remained protected. On [Windows at 96 DPI](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/windows/direction.json), the same phrase wrapped at 48 and 96. The continuous sequence wrapped at 72 and 144. DirectWrite had placed the final space outside the left edge, so a click at the end of the first row returned 47. The [renderer](../patches/gpui-0.2.2-windows-rtl-space.patch) includes the trailing advance in the drawing origin.

On macOS, [the previous replay](https://github.com/cloakyard/glassloom/actions/runs/49868773269) reported the same left edge for the final Hebrew letter and its space, even with a directional mark after the space. The [Core Text patch](../patches/gpui-0.2.2-mac-rtl-space.patch) now moves the line origin when trailing whitespace extends left of zero. It leaves ordinary letter overhangs alone. The [editing check](../crates/glassloom/examples/touch_edit/check.rs) also probes both halves of the last letter and two consecutive spaces in a single-line field. All six Linux configurations and [the AppKit replay](https://github.com/cloakyard/glassloom/actions/runs/51282844507) passed that check. At 1× on macOS 26.7.3, the [recorded row ends](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/macos/direction.json) were 48, 96 and 120 for the phrase and 72, 144 and 178 for the continuous sequence, matching Windows at 96 DPI. The first row now includes its final space. Three Left presses followed by three Right presses returned to the same caret position.

Fields, search and multiline editors now publish [character positions](../crates/glassloom/src/editor/access_rows.rs) from the same layout they draw. Each visual row contains runs in document order, with positions measured from each run’s leading edge. The layout clips them to the viewport. A fully hidden row has zero height. On Linux the two scalars in “é” share one painted rectangle. On Windows the same grapheme takes one character step and two UTF-16 units.

The Linux client checked both directions of the mapping. It read the bounds of each Hebrew letter and queried the character at the center. In a separate window, the keyboard replay measured the caret on both sides of those letters. All the rounded edges agreed at all six scale settings. In the note, selecting the range `8..86` crossed a soft wrap at 48. At 1× the range measured 300 by 40 pixels across two rows. Moving the caret to the document end hid the first line and made the last character available for hit testing.

On [macOS at 1×](https://github.com/cloakyard/glassloom/actions/runs/50012526865), a separate [Accessibility client](../reference/interaction/TextAX.swift) queried the title, note and password field. Adding the title’s 21-point inset to the [three letter rectangles](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/macos/text-ax.json) reproduced all six edges from the [keyboard recording](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/macos/direction.json). The note wrapped at UTF-16 offset 48. Its two visible rows measured 40 points together. Selecting “South” brought the last line into view and hid the first one. The center of each tested rectangle returned the original range, including the two-unit emoji and the combining accent with its base. The client could read the secure role but retrieved no password text.

Setting `AXSelectedText` replaced only the wave emoji in “x🌊éZ”. The caret moved to offset 2 and the combining accent stayed with the following letter. The client also checked the insertion point at the start of a soft-wrapped row, on the empty line after a final newline and in an empty field. The placeholder occupied no part of the accessible value.

On Wayland, GPUI shaped the three letters “ffi” in “office” into a single 12.298-point advance. A query near the right edge of the first “f” returned offset 4 instead of 2. The [editor](../crates/glassloom/src/editor/visual.rs) now looks up caret positions in the font that shaped the glyph, including a fallback font. The [GDEF reader](../crates/glassloom/src/editor/ligature.rs) accepts a complete set of increasing positions inside the advance. It uses the design coordinates of formats 1 and 3. Missing or invalid stops and format 2 outline points fall back to equal spacing between graphemes. Device and variation adjustments remain open.

The [test font](../scripts/make-caret-font.py) puts the first cut in “ff” at 240 of 900 design units. At 13 pt, equal spacing would have placed the caret at 5.85 pt. [CoreText](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/macos/direction.json), [DirectWrite](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/windows/direction.json), [Wayland](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/linux/wayland-direction.json) and [X11](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/linux/x11-direction.json) all placed it at 3.12 pt. In the 14 pt note, the two interior positions in “ffi” were 3.36 and 11.48 pt. Changing to Noto Sans 2.004 on Linux moved those positions to 4.41 and 8.834 pt. The [input check](../crates/glassloom/examples/touch_edit/check.rs) also probes both sides of each letter in “office” and “éoffice” with the ordinary system font.

In the first X11 input method replay, selecting ב in “A אבג B”, typing Pinyin and pressing Escape deleted the selected letter. The shared editor now preserves the displaced text, formatting and selection while a conversion is pending. A commit creates one undo entry. Cancelling restores the selection and leaves Redo available. The [X11 recording](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/linux/xim/1/tree.json) covers the title, note, a soft wrap and a selection after scrolling. At four scales, [all 16 Fcitx panels](../scripts/verify-edit-composition.py) started within 1 pt horizontally of the painted underline. The [scrolled example](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/linux/xim/2/scroll.png) shows the candidate window below the final line.

On Wayland, attaching a pointer after the window gained keyboard focus destroyed the text input object. Sway sent no new focus event. The [seat handler](../patches/zed-linux-wayland-keyboard.patch) now retains the keyboard and its input object across pointer and touch capability changes. The [protocol trace](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/linux/wayland-ime/1/seat.txt) shows the same object receiving Japanese input after a pointer connects. The [1×](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/linux/wayland-ime/1/tree.json) and [2×](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/linux/wayland-ime/2/tree.json) replays checked 64 states and eight committed cursor rectangles. When “🌊東京湾” [wrapped across two lines](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/linux/wayland-ime/2/wrap.png), the anchor moved to the start of the underline on the caret’s line.

A longer conversion exposed a second problem. Changing “みず” to “🌊東京湾” moved the caret onto the next line, but the editor [kept the old anchor](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/linux/wayland-ime/before/reflow.json) at (319, 156). A synchronous request could still see the previous layout. The editor now waits for the new glyph positions and retries any missed update. In the [2× recording](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/linux/wayland-ime/2/reflow.json), the anchor moved to (31, 176) and back as the text grew and shrank. Moving the caret [just past 🌊](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/linux/wayland-ime/2/reflow-4.png) and [selecting 京](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/linux/wayland-ime/2/reflow-5.png) moved the anchor between the same two lines without changing the text.

The [Wayland adapter](../patches/zed-linux-wayland-preedit.patch) used to discard both cursor offsets from the input method. It now converts byte offsets in each pending string to UTF-16 units and delivers the selection with that string. In [Fcitx Pinyin](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/linux/wayland-panel/cursor.json), Left twice, Home, Right and End moved the accessible caret through positions 11, 10, 3, 4 and 12. It [previously stayed at 12](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/linux/wayland-panel/before/cursor.json). The [cursor visibility patch](../patches/zed-linux-wayland-hidden-cursor.patch) handles the Wayland pair `(-1, -1)` separately. It hides the insertion stroke while keeping the marked text and logical selection. Missing or malformed offsets still use the default position. At 1× and 2× the [hidden caret](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/linux/wayland-ime/2/wrap-hidden.png) changed only the insertion stroke in both editors. The [restored frame](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/linux/wayland-ime/2/wrap-convert.png) matched the initial image pixel for pixel.

For the [visible panel comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/linux/wayland-panel/tree.json), one focused editor moved between two virtual Sway outputs with “zhong guo” still underlined. At 2×, the marked text [ended at pixel 187](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/linux/wayland-panel/before/title-moved.json). Rounding down the vertical position put the [first row of the panel](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/linux/wayland-panel/before/title-moved.png) over the last pixel of the underline. [Rounding the bottom edge up](../patches/zed-linux-wayland-anchor.patch) left the [entire underline visible](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/linux/wayland-panel/title-moved.png). Across four selections and three stops, the panel began within half a point horizontally of the first marked character. The test finds the highlighted candidate in the screenshot and compares it with both the application’s committed rectangle and the character bounds reported by AT-SPI. Physical monitors and direct touch still need separate checks.

The [Windows composition replay](../ports/windows/edit_ime.py) inserts Japanese text in place of a Hebrew letter in a field and a Latin letter in a wrapped document. The example supplies the marked strings and Windows delivers the composition start, clear and end messages. Reading back the Input Method Manager (IMM) forms checks where the application asked Windows to place the candidate and composition windows. In [the Windows run](https://github.com/cloakyard/glassloom/actions/runs/50032283258), all 18 pairs agreed with the painted caret as the text wrapped, the caret moved past an emoji and the window received simulated DPI changes. UI Automation checked focus, value and selection in 32 states. In the [wrapped document](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/windows/ime/wrap/ime.json), moving from the [end of the mark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/windows/ime/wrap/long.png) to [just after the emoji](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/windows/ime/wrap/inside.png) moved the panel anchor from (187, 196) to (305, 176) in client pixels. Cancelling by clear or by end alone restored the selection and preserved Redo. All 16 comparisons with earlier frames matched pixel for pixel, including the return to 96 DPI.

Both [Apple Pinyin](../reference/interaction/TextCandidates.m) and [Microsoft Pinyin](../ports/windows/edit_pinyin.py) have separate window checks. These compare the set of visible windows before typing, during the conversion and after committing 中国. A candidate must appear near the marked text, move with the field and disappear on commit. This measures the window’s bounds and lifetime. It does not grade candidate glyphs. On [macOS 26.7.3 arm64](https://github.com/cloakyard/glassloom/actions/runs/50056132811), Apple Pinyin hosted the [candidate windows](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/macos/pinyin.json) inside the editor process on WindowServer layer 20. Filtering out every window owned by the application hid both panels. Both measured 397 × 28 points. The panel moved from (341, 356) to (366, 438) as the conversion moved from the field to the document. Each time, the panel appeared 6 points below “zhong guo” and disappeared when Space replaced the selection with 中国.

The [Windows runner](https://github.com/cloakyard/glassloom/actions/runs/50038139484) reported US English (0x0409), so it recorded no Pinyin popup.

AppKit asks for a screen rectangle and the UTF-16 range it covers. A wrapped request can cover several lines while the first rectangle describes only one. The [AppKit replay](../reference/interaction/TextInput.m) compares that first fragment with Accessibility, including a hard line break, a soft wrap and a caret just after an emoji. It also calls the text client without an output pointer for the adjusted range. On [macOS 26.7.3 on arm64](https://github.com/cloakyard/glassloom/actions/runs/50032283537), [all seven rectangles](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/macos/text-input.json) matched Accessibility exactly. In the document, the first line covered eight UTF-16 units including the newline. Only six of the 29 marked units fit before the soft wrap. Moving from the end of the mark to just after the emoji returned the caret to the preceding line, 20 points higher. Both desktop replays supply text directly. Measuring a visible candidate panel still needs an installed input method on each platform.

The [Windows client](../ports/windows/direction_access.py) selected six ranges through UI Automation. In the first run, the final Hebrew letter occupied pixels 17 through 22 relative to the field. The reported rectangle began at 16 and ended before 21. The provider now rounds the two screen edges before calculating the width. The [new rectangles](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/windows/mixed-text/selections.json) matched all eight painted fragments exactly. Selecting the first three characters produced [two highlights](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/windows/mixed-text/disjoint.png) with the unselected Hebrew letters between them.

The [multiline replay](https://github.com/cloakyard/glassloom/actions/runs/49990574126) added five selections. The [recorded rectangles](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/windows/mixed-text/document/selections.json) matched eight more fragments at 96 DPI, including a [hard break](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/windows/mixed-text/document/hard.png), a [soft wrap](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/windows/mixed-text/document/wrap.png) and the [final word after scrolling](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/windows/mixed-text/document/scroll.png). The password control exposed no value, text pattern or children. Physical touch accuracy, spoken output and native editor comparisons remain open.

The [Windows DPI replay](https://github.com/cloakyard/glassloom/actions/runs/50002924676) kept the same UI Automation provider and window for each control. It sent `WM_DPICHANGED` to the example at 120, 144, 192 and finally 96 DPI. The [split highlight](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/windows/text-dpi/120-retained.png) and the [scrolled selection](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/windows/text-dpi/document/192-retained.png) survived each resize without reselecting. Both returned to their original rectangles at 96 DPI.

At 125%, four pixels at the corners of the focus ring initially counted as selection blue. The ring blended to RGB (184, 208, 244). Sampling within two levels per channel of the solid fill (186, 214, 251) distinguished them. Across [five field observations](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/windows/text-dpi/selections.json) and [25 document observations](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/windows/text-dpi/document/selections.json), the fill reached every edge of all 47 reported rectangles and stayed within them. The physical monitor remained at 96 DPI. Moving the window between monitors still needs a separate test.

The [Web editor](../ports/web/text-editor.mjs) uses a native text area for input and an overlaid copy for formatted text. With right-to-left text, a click inside the first Hebrew word could land in the English word. The copy now follows changes to the text area’s `dir` attribute. In automatic mode it determines a separate direction for each paragraph. Firefox kept the earlier paragraph order when switching from `rtl` to `auto` until the editor laid out the formatted runs again.

The [browser checks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/consumer.json) click inside two underlined paragraphs. One starts in Hebrew and the other in English. Chromium, Firefox and WebKit returned UTF-16 offsets 1, 5, 9 and 13 in each of the three modes. The test changes direction with the same field mounted. It exercises native insertion points with a mouse.

### Touch targets in playback settings

The [playback example](../crates/glassloom/examples/touch_targets/scene.rs) puts a mixed checkbox next to a disabled one. It also has a switch, a three-way picker with a disabled middle option, a bounded stepper and a reset button. The 28 gestures produced 13 changes. Dragging from Low across the disabled Auto segment to High committed only on lift. A drag that started in the padding worked too. Reversing to Low, adding a second finger or lifting on Auto left Low selected. Lifting across a boundary, cancelling a switch drag, selecting the current option and tapping an arrow at its limit left the values alone. A held stepper tap produced one change on release.

The [AppKit study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/macos/touch.json) checks the initial state and each input sample, including the intermediate press. The [Windows recording](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/windows/touch_targets/touch_targets.json) checks all 29 settled states through UI Automation. The first checkbox starts indeterminate, goes on and then off, and returns to indeterminate on reset.

[Wayland](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/targets/linux/wayland-touch.json) and [X11](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/targets/linux/x11-touch.json) agreed at six scale settings. Each run checked 79 shared samples, then clicked four areas of touch padding and the actual checkbox before moving keyboard focus and pressing Space. Only the face click and Space added callbacks. These tests use simulated contacts. Finger accuracy on a physical display and spoken feedback remain open.

### Touch momentum and nested scrolling

The [Linux fixture](../ports/linux/examples/fixture_touch/nested.rs) measures offsets from the painted cells. A vertical page contains a lazy column and a horizontal strip. A 48 pt movement scrolled the column alone. The next 60 pt brought it to its 88 pt limit. Only the following 24 pt moved the page. Reversing restored the column first. A separate horizontal gesture stayed on the strip when the finger crossed into the column. A precise diagonal wheel step over the strip moved the page by twice the vertical component, as in the [SwiftUI wheel study](#nested-wheel-routing).

A 40 pt flick carried the column to 88 pt and the page to 64 pt. Initially Linux kept consuming taps after reaching both limits. Each viewport now reports whether it actually moved. Once the entire chain stops, the next tap activates the target. Catching a moving page still consumes the contact. [Wayland](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/nested/linux/wayland-touch.json) at 1× and 2× and [X11](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/nested/linux/x11-touch.json) at 1×, 1.25×, 1.5× and 2× agree on all 28 samples.

The last six samples check what happens when the view under the finger changes. The test replaces a child with another at the same element ID during a fling, keeps the old reader alive and also changes readers before the drag threshold. Dismissing the child stops the motion before the exposed parent can take it. A new tap and a new swipe work immediately. The implementation tracks the original scroll offsets through weak references. Hitbox numbers change between frames and cannot identify a particular scroll view.

The [Windows test](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/windows/rows/rows.json) moved 160 pt under the finger. The first complete row changed from Clip 03 to [Clip 17](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/windows/rows/release-157.png), beyond the reach of the drag alone. A tap over Station 03 caught the reverse fling with [Clip 13](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/windows/rows/release-158.png) as the first complete row. The [later frame](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/windows/rows/release-159.png) matched every pixel of the table body. Station 02 remained selected until a fresh tap. The exact stopping row depends on frame timing. The test checks for an intermediate position and a stable frame.

During a [later Windows replay](https://github.com/cloakyard/glassloom/actions/runs/50010032712), rounding the two edges of the thumb independently made it [61 pixels tall](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/windows/rows/thumb/before.png) between rows. At both ends it measured 60 pixels. The [table](../crates/glassloom/src/table/views.rs) now rounds the height once and uses the same track endpoints for painting and dragging. The [repeat run](https://github.com/cloakyard/glassloom/actions/runs/50012526757) measured [60 pixels after the catch](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/windows/rows/thumb/after.png) and at both ends. The next frame matched the entire table body.

In the [first AppKit run](https://github.com/cloakyard/glassloom/actions/runs/49818196846) the first complete row was Clip 07 after the flick. The table moved only as far as the finger. The [timestamped replay](https://github.com/cloakyard/glassloom/actions/runs/49821471519) delivered the same positions with 16 ms sample intervals. The table reached Clip 17, stopped with Clip 13 at the top on a reverse fling, then returned to Clip 01. Catching the fling produced no selection callback.

AppKit and Win32 use the native event timestamps for release velocity. A group of samples delivered together after a busy frame retains its original spacing. The frame clock only measures travel after the release. If the Win32 tick count wraps, that sample starts a fresh run.

The desktop recognizer uses the Linux defaults of 50 logical pixels per second to start, a ceiling of 8,000, exponential decay of 0.998 per millisecond and a stop at 10 pixels per second. A gap over 40 ms ends a run of samples. The [portable replay](../crates/glassloom/tests/desktop_touch.rs) compares integrated distances on both axes at 60 and 120 Hz. Simulated contacts exercise app behavior. The physical sampling rate, driver delivery and native deceleration still need device comparisons.

#### AppKit navigation outside the viewport

A [shorter viewport](https://github.com/cloakyard/glassloom/actions/runs/49154521536) puts the last row of each control out of reach of a pointer. The in-app client reads the expanded order three rows at a time. It asks AppKit to reveal a row without selecting it, then uses the original reference to press it. The probe also tries to press Icons after collapse and Shared after deletion. Neither stale action changes the selection.

The [navigation recording](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/outlines/navigation) covers 15 table states and 19 sidebar states in each appearance on macOS 26.7.3 at 1× with Reduce Transparency and Reduce Motion. Across 68 states and 52 actions we checked 496 visible and 214 offscreen rows against the host model. The comparison checks visible bounds and selections against the screenshots. Run `python3 scripts/verify-outline-navigation.py --check-recorded` to repeat it.

#### A separate macOS accessibility client

The [Swift client](https://github.com/cloakyard/glassloom/blob/dev/reference/interaction/OutlineAX.swift) has only the app’s process ID. It finds the outline through the accessibility server, requests individual rows, and keeps the original references to the first and last items. That exposed two failures that the in-app comparison could miss.

| Mac implementation | Request the last row | Scroll to it | Press the original first row |
| --- | --- | --- | --- |
| [Weak references](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/outlines/client/before) | Reference expired before the label read | Invalid element | Success, first row still visible |
| [Retained views](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/outlines/client/scroll-error) | Label available | Viewport moved, error −25205 | Invalid element |
| [Virtual elements](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/outlines/client) | Label available | Success, selection preserved | Success, first row selected |

In a [standalone AppKit experiment](https://github.com/cloakyard/glassloom/blob/43867589e2448a699e9cc3ae4c79c845daa2947e/reference/interaction/OutlineActions.m), a view received `AXScrollToVisible` but the caller got an unsupported attribute error. This happened with the view both attached and detached. With an `NSAccessibilityElement` the same call succeeded. Glassloom now uses virtual children and keeps recently requested rows alive between calls. Only visible rows need cell elements. A range query retains the last 128 requested rows or the latest larger page. Clients working beyond this window should request the range again.

The [macOS 26.7.3 replay](https://github.com/cloakyard/glassloom/actions/runs/49158521700) passed 13 checkpoints and nine actions in light appearance. It expanded Local, scrolled to Wind and Projects, pressed the last and first items and moved focus back to the last item. VoiceOver was off. These results cover the server replies and the observed control state. Spoken navigation still needs a separate test. Regrade the responses with `python3 scripts/verify-outline-client.py --check-recorded`.

The [large outline probe](https://github.com/cloakyard/glassloom/blob/dev/reference/interaction/OutlineRanges.m) isolates the same Objective-C bridge with a synthetic 100,000-row model. An [external process](https://github.com/cloakyard/glassloom/actions/runs/49157851927) read the count, requested the final three items, requested the last one again, then scrolled to it and pressed it. The [trace](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/outlines/client/ranges) contains exactly three model reads, at indices 99,997 through 99,999. Both actions reached item 100,000. This measures the cost of answering the range request. The Rust model, GPUI layout and rendering costs are outside that count.

#### Table redraw after a drop

One light [AppKit replay](https://github.com/cloakyard/glassloom/actions/runs/49157504431) failed the pixel check after moving Albums with its children. The [host and accessibility records](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/outlines/before/branch/branch.json) put Dawn first and Albums third. The [screenshot](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/outlines/before/branch/branch.png) still showed Albums first and the insertion line below Cascade. We have no second sample of that drop before the next input.

The [Mac replay](https://github.com/cloakyard/glassloom/actions/runs/49158521700) now keeps the first sample and takes another 500 ms later after five row moves in each appearance. It sends no intervening input or redraw request. The grader checks the table body, selection, insertion line and scrollbar for changes and still checks the original frame against the SwiftUI layout. A late correct frame cannot hide an earlier miss.

The [first repeat](https://github.com/cloakyard/glassloom/actions/runs/49157851927) matched the expected drop. In the next run the table body matched exactly in all ten pairs. The [initial](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/outlines/table/light/gpui/branch.png) and [idle](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/outlines/table/light/gpui/branch-idle.png) captures both show Albums in third place. The cause of the earlier mismatch remains open.

### Scrolling and grid placement

The [SwiftUI view](../reference/interaction/CollectionReference.swift) places a horizontal and vertical lazy stack and two three-lane lazy grids in independent scroll views. Each holds 1,250 distinct swatches. The [GPUI scene](../crates/glassloom/examples/collections/scene.rs) uses the public collection APIs. Each viewport shows 256 pt along its scrolling axis, with 40 pt cells and 8 pt gaps. The small eager grid below uses two explicit rows. The fourth swatch spans two 80 pt columns and their 8 pt gap.

| Jump | Stack center hit | Grid center hit | Visible indices per stack | Visible indices per grid |
| --- | ---: | ---: | --- | --- |
| Initial | 2 | 7 | 0–5 | 0–17 |
| Center 61 | 61 | 61 | 58–64 | 51–71 |
| End 1,249 | 1,247 | 1,243 | 1,244–1,249 | 1,233–1,249 |
| Start 12 | 14 | 19 | 12–17 | 12–29 |
| Return to 0 | 2 | 7 | 0–5 | 0–17 |

Both directions use zero-based indices. The final grid track holds two swatches. Each state receives a click at the center of each viewport. [Mac](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/collections/results.json) and Linux [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/collections/linux/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/collections/linux/dark/results.json) captures matched all 20 target indices per window. The ten GPUI windows cover both appearances on Metal at 2× and Mesa llvmpipe Vulkan on X11 and Wayland at 1× and 2×. All restored the measured area exactly.

The [grader](../scripts/verify-collections.py) checks SwiftUI and GPUI against the same per-pixel item map. It converts tagged captures to sRGB and allows seven levels per channel for conversion. The palette separates IDs by at least 20 levels in one channel. The test includes margins, gaps and clipped partial items. GPUI construction logs collect the distinct indices requested per state across repaints. The largest set contained 56 of 5,000 source items. This measures visible work in GPUI. SwiftUI prefetching and allocation counts were not measured.

On the Mac, each view received precise local wheel events on its horizontal and vertical grids. Both moved 48 pt, leaving the neighboring stacks unchanged. Reversing the events restored the original pixels. The Linux comparison uses jumps and pointer input. Trackpad momentum, overscroll, dynamic item sizes, insertion and removal, pinned sections, keyboard traversal and assistive navigation remain open.

### Wheel input behind glass

Two native SwiftUI scroll views expose 80 pt of horizontal and vertical travel behind six stationary capsules. Unequal band widths and heights make each offset identifiable. The reference uses native Clear and Regular. Frosted uses Regular over a 70% thick-material backing. The Rust scene uses the three Glassloom presets. Both hide indicators during capture. [SwiftUI scene](../reference/interaction/ScrollGlassReference.swift) · [Rust scene](../crates/glassloom/examples/scroll_glass/scene.rs)

An early single-axis viewport disagreed with SwiftUI on eight of twelve direction checks. For example, a purely vertical 20 pt wheel event moved horizontal content by 20 pt in GPUI and 0 pt in SwiftUI. Giving GPUI both wheel deltas while constraining physical travel to the content axis corrected those cases. The expanded replay matched all 20 directions in each appearance. It includes bare content, all three capsules, opposing signs, a one-unit margin and tied magnitudes. Vertical won the ties. The neighboring viewport stayed at zero. [Original offsets](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/before/results.json) · [Corrected offsets](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/axes/results.json)

On the 2× Mac running macOS 27.2.1, the fixture hit-tested the window and sent 48 AppKit pixel wheel events per window to the receiving view. Timing starts immediately before dispatch. The capture alternated the launch order in both appearances. A horizontal and vertical witness identify the bare backdrop in each captured buffer. Three cuts per capsule independently identify which of the five held offsets the glass shows. Every lens followed its visible backdrop across the 4,996 sampled frames. The eight windows presented all 256 requested steps across the 50 ms and 16 ms sweeps. The two return captures had identical interior pixels in each window. At 16 ms input spacing, median event-to-presentation times per sweep ranged from **13.16 to 17.11 ms in SwiftUI** and **21.10 to 30.84 ms in Glassloom**. Held-position mean absolute sRGB channel differences ranged from 1.56–2.20 for Clear, 5.59–9.57 for Regular and 4.59–10.02 for Frosted on the 0–255 scale. [Frame results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/mac/results.json)

X11 and Wayland received discrete wheel input on software Vulkan, in both appearances at 1× and 2×. The 112 stills include one perpendicular step per axis in each window. Those inputs left both views at zero. Aligned notches produced the sequence 0, 78, 80, 80, 2, 0 pt. Endpoints restored exactly in the measured interior. These captures cover settled scrolling. Trackpad momentum, rubber-banding, nested routing, Linux hardware timing and a live Windows window remain open. [Light Linux measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/linux/light/results.json) · [Dark Linux measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/linux/dark/results.json)

Run `./scripts/compare-scroll-glass` for the Mac timing study and add `--axes` for the diagonal inputs. Use `./scripts/compare-linux --scroll-glass` in light and with `GLASS_APPEARANCE=dark`. Regrade the archived pixels and input timestamps with [the archived replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/scripts/check-preview).

### Nested wheel routing

The left viewport scrolls a column, the right viewport scrolls a horizontal row, and both sit inside a page that scrolls horizontally or vertically. The children each have 80 pt of travel and the page has 60 pt. Two stationary Regular capsules cover the input locations. A different sequence of colored bands identifies each viewport's position from the captured pixels, even when the parent moves. [Matched SwiftUI fixture](../reference/interaction/ScrollGlassReference.swift) · [Rust scene](../crates/glassloom/examples/scroll_glass/scene.rs)

In the initial light run, a 20 pt wheel step over the column moved both the child and the parent by 20 pt. SwiftUI moved just the child. The next 100 pt input moved the native child its remaining 60 pt and left the page at zero. A third step, starting with the child already at its edge, moved the page by 20 pt. Reversing direction immediately moved the child. Glassloom now routes each eager scroll event according to the space available at its start. [Before measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/nested/before/results.json)

The earlier vertical-page build matched 31 of 36 precise inputs in each appearance. With the pointer over the horizontal row, it moved the page 8 pt where SwiftUI moved it 16 pt. Replaying an expanded 54-input sequence before the correction reproduced seven mismatches with a vertical page and eight with a horizontal page. Each position measures three independent offsets from the pixels. [Original 36 positions](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/nested/mac/results.json) · [Expanded baseline](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/nested/diagonals/before/results.json)

On macOS 27.2.1, both apps now agree on all 54 precise positions in each layout and appearance. With the child scrolled to 30 pt, a diagonal with 7 pt along the page moved the parent from 32 to 46 pt. Reversing the input returned it to 32 pt. A 7 pt step passed by a same-axis child at its edge moved the page 7 pt. Equal 4 pt components selected the vertical axis. On a vertical page this moved the parent 8 pt over the row. On a horizontal page it moved the column 4 pt while the parent held still. AppKit delivered one wheel event per step, with both components and no gesture or momentum phase. [Mac positions and restored lenses](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/nested/diagonals/mac/results.json)

Four matching scroll positions exposed a material difference. In the earlier renderer the two Regular rims differed from SwiftUI by up to 32.88 sRGB levels in the outermost 2 pt. The largest error occurred after the first 20 pt column step on the dark vertical page. [Original color measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/nested/diagonals/mac/results.json) · [Regular capsule calibration](#regular-capsule-calibration)

On Linux software Vulkan, Wayland matched all 432 precise positions across two page directions, two appearances and 1×/2× scales. A virtual pointer delivered both components in one frame. The fixture recorded the event received by GPUI and the verifier checked its position and both deltas before reading the pixels. X11 matched all 136 discrete positions against the equivalent 78 pt Mac inputs. The exposed backdrop and measured lens regions restored exactly in every Glassloom run. Physical trackpad gestures, momentum, deeper nesting and Windows runtime behavior remain open. [Vertical light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/nested/diagonals/linux/vertical/light/results.json) · [Vertical dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/nested/diagonals/linux/vertical/dark/results.json) · [Horizontal light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/nested/diagonals/linux/horizontal/light/results.json) · [Horizontal dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/nested/diagonals/linux/horizontal/dark/results.json)

Run `./scripts/compare-scroll-glass --nested --diagonals` on a 2× Mac with event posting and screen recording access. It targets the frontmost study window and restores the pointer. Run `./scripts/compare-linux --scroll-glass --nested --vertical-page` and repeat with `--horizontal-page`, in light and with `GLASS_APPEARANCE=dark`. Each archive retains the input log, start and return windows, and lossless pixel strips from every step. Regrade them with [the archived replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/scripts/check-preview).

### Regular capsule calibration

In the earlier renderer a 112 × 40 pt Regular capsule could sample up to 45 pt away at the edge, more than twice its 20 pt end radius. Limiting the distance from which Glassloom samples the backdrop improved the dark rim in an offscreen replay. Changing the highlight alone made that case worse. The renderer now caps the displacement at one end radius at Regular strength and preserves the face color in the directional reflection over the outer 2 pt. The correction fades toward Clear and Frosted. It applies to active, standard-contrast surfaces with circular ends. [Metal patch](../patches/gpui-0.2.2-glass-capsule.patch) · [Portable shader](../shaders/glass.wgsl)

We tested the first two vertical-page positions in each appearance, then checked the other twelve positions, including the horizontal page. In the live 2× Mac windows the rim error at the original dark step fell from 32.88 to 12.50. Across all 16 positions, average rim error fell from 21.53 to 13.02 and average interior error from 9.80 to 8.61. The largest remaining rim error is 19.02 on the light horizontal page after scrolling across the child, close to its earlier 19.07. The light horizontal page's first interior reading rose from 6.58 to 7.08. Measurements are absolute sRGB channel differences on a 0–255 scale at matching page, row and column offsets. [Every position and native repeat](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/regular-rim/results.json) · [Mac input and restoration](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/regular-rim/mac/results.json)

The 248 × 76 pt labeled capsule supplies a second size. Each before and after sweep recorded 59 frames per appearance on macOS 27.2.1. The table excludes foreground text and compares the same outer 2 pt. The two native repeats differed by at most 0.024 levels averaged over a rim. The Clear and composed Frosted control crops matched exactly across renderer versions. [Light controls](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/regular-rim/charts/light/conditions.json) · [Dark controls](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/regular-rim/charts/dark/conditions.json)

| Larger capsule rim | Aqua before → after | Dark Aqua before → after |
| --- | ---: | ---: |
| Contour chart | 20.60 → 16.02 | 15.08 → 13.15 |
| Shifted chart | 21.67 → 16.10 | 16.83 → 13.73 |
| Tonal steps | 16.89 → 11.52 | 14.13 → 11.97 |

The Linux replay uses the same Mac references. Wayland supplies precise pixel events, X11 supplies discrete steps, and each runs at 1× and 2× in both appearances and page directions. At 1× each reference pixel averages four 2× native sRGB samples. Across the 16 Linux resting comparisons, average rim error fell from 16.95 to 11.92. All 16 improved. Across 56 selected post-input comparisons, the new rim scores ranged from 8.86 to 19.25. The Windows comparison runs translated HLSL on the Mac adapter. Windows hardware and WARP measurements remain open. [Linux and Mac results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/regular-rim/results.json) · [HLSL tonal steps](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/windows/offscreen/summary.json)

The separate installed-slider replay missed the first leftward position once on dark 2× Wayland. The requested value was 20% (105 pt). The first capture, taken 33–74 ms after the last pointer move, still showed 117.5 pt. The next capture showed 105 pt. A second complete consumer run passed both drags. In its first leftward frame the thumb reached 105 pt, stretched to 27 pt wide, recoiled to 23 pt and settled at 25 pt before release. The missed first frame keeps redraw timing open. [First capture](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/regular-rim/slider-dark-wayland-2/left-0.png) · [Next capture](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/regular-rim/slider-dark-wayland-2/left-1.png) · [Input and capture times](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/regular-rim/slider-dark-wayland-2/motion.json) · [Repeat](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/regular-rim/slider-dark-wayland-2/repeat/motion.json)

### Single-line fields

The [SwiftUI fixture](../reference/interaction/FieldsReference.swift) places a regular rounded TextField and SecureField in a 416 × 206 pt window on macOS 27.2.1. Each control is 304 × 24 pt. The [same 46 steps](../reference/interaction/fields.steps) ran in Glassloom on Metal at 2× and in software Vulkan windows under X11 and Wayland at 1× and 2×, in light and dark appearances.

Two Shift–Left presses select `ke` in `lake`. Copy, Right and Paste produce `lakeke`. Cut clears the selected line, Paste restores it and Backspace leaves `lakek`. Tab moves to Password. After three synthetic keystrokes, selecting all and attempting Copy and Cut leaves the clipboard and password unchanged. Replacement and Backspace leave one dot. Return submits once and selects it. Shift–Tab selects the entire name.

The last 19 steps compare word movement and deletion. In `lake lake`, Option–Left stops at offsets 5 and 0. Option–Right then lands at 4. Extending forward from there includes the space (4–9). Extending backward from the end selects only the second word (5–9). Option–Backspace leaves the trailing space on the first press and removes it with the previous word on the second. Option–Delete clears the pasted word from its start. Glassloom maps these gestures to Ctrl on Linux.

| Maximum edge difference from SwiftUI | [Mac](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/fields/results.json) | [Linux light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/fields/linux/light/results.json) | [Linux dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/fields/linux/dark/results.json) |
| --- | ---: | ---: | ---: |
| Focus ring, top and bottom | 1.5 pt | 1 pt | 0 pt |
| Password dots | 0.5 pt | 1 pt | 1.5 pt |
| Selection, left and right | 1 pt | 1 pt | 1 pt |
| Plain text bounds | 0.5 pt | 1.5 pt | 1.5 pt |

The [grader](../scripts/verify-fields.py) checks the trace independently of the pixels. All ten Glassloom runs matched the expected selection ranges, values or masked lengths, clipboard classes, focus and submission counts. The first Metal implementation still showed a caret after reverse traversal. Selecting before the first focused paint fixed the stale frame. A font-dependent circle was about 10 pt wide on Mac. Glassloom now paints 5.5 pt dots on 8 pt centers, using the same advance for clicks and range bounds.

The SwiftUI replay checks the field editor’s validation of Copy and Cut and transfers allowed selections through a private pasteboard. It uses editor insertion and deletion for Paste and Cut. GPUI dispatches shortcuts to a private board on Mac and uses the desktop clipboard inside isolated Linux compositors. Saved traces include the synthetic plain value, password length and clipboard classification. They omit password contents. This exercise does not establish system menu routing, OS secure input, screen reader privacy, autofill, live composition or Windows behavior.

At 2×, the second word in `lake lake` originally ended at 119.5 pt on Linux and 114 pt in SwiftUI. After [calibrating the fallback font](#linux-field-typography) it ends at 115 pt. Both selection directions and the externally requested caret still match the expected character positions.

The original Linux fields exposed roles and focus without a Text interface. The plain entry now uses AccessKit text runs. The [Linux replay](../ports/linux/fields.py) checks the name, caret and selection through AT-SPI at every step, even while Password has focus. After typing `lake lake`, an external client selects the first word and returns the caret to the end. The [grader](../scripts/verify-fields.py) checks both screenshots against the keyboard highlights and verifies both AT-SPI responses. The password node retains its label and role without a readable Text interface. This covers range reading and selection requests. Assistive text replacement, announcements, mixed direction text and actual screen reader sessions remain open.

Run `./scripts/compare-fields` on a 2× Mac. For Linux run `./scripts/compare-linux --fields` and `GLASS_APPEARANCE=dark ./scripts/compare-linux --fields` against the archived SwiftUI samples.

### Translucent field cards

The [field cards example](integration.md#style-a-field-inside-a-card) places 13 pt prompts on two tinted cards over blue and amber backgrounds. The [Mac check](../scripts/verify-field-cards.py) verifies the 40% and 50% blends from captured pixels. It measures sRGB contrast between the prompt’s strongest 10 square points of ink and the field face, then checks the focus stroke against both neighboring colors. Re-enabling the built-in ring supplies a double-outline comparison.

The [hosted Mac replay](https://github.com/cloakyard/glassloom/actions/runs/50968751911/job/157391057934) passed with simulated keyboard input on macOS 26.7.3 at 1× using Apple Paravirtual Metal. The lower of the two cards measured 9.69∶1 for prompt text and 5.52∶1 for focus in Light, and 12.82∶1 and 6.08∶1 in Dark. Reduce Transparency and Reduce Motion were on. Increase Contrast was off.

On the [built-in Retina display](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/fields/README.md#translucent-cards-on-retina) at 2× with transparency enabled, the two focus outlines started at different offsets within their rows. The grader now finds each card in its idle image, then checks every pixel across the straight sections of its 2 pt outline. The lowest ratios for prompt text and focus were 9.69∶1 and 5.53∶1 in Light and 12.82∶1 and 6.07∶1 in Dark.

On Debian 13 with Mesa 25.0.7 software Vulkan, simulated mouse and keyboard input passed on X11 and Wayland at 1× and 2×. The lowest observed prompt and focus ratios were 8.33∶1 and 5.52∶1. Run `./scripts/compare-linux --field-cards` to [check AT-SPI](../ports/linux/field_cards.py) alongside the visible outline. Select a draft, switch to Dark, undo, then return to Light. Both the selection during the switch and the restored prompt must match.

### Linked range controls

A [single example](../crates/glassloom/examples/ranges.rs) drives a slider, stepper, gauge and glass preview from one stepped range. The [Windows run](https://github.com/cloakyard/glassloom/actions/runs/49099783755) used the D3D11 software renderer in light and dark. The [X11 run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/ranges/x11/environment.json) used light appearance with Mesa software Vulkan. Both ran the [same gestures](../ports/linked_ranges.py). Each run kept the original accessibility objects through redraws.

Disabling the slider at 20% ended the drag once and transferred focus to the stepper. A release at the far end, a blocked accessibility write and a click on the disabled track left both the value and focus unchanged. Up moved the stepper to 25%. Pressing its upper arrow moved to 30%. Disabling it transferred focus back to the slider, and re-enabling it during the hold did not resume repeat. On Linux, the disabled spin button also lost the AT-SPI Editable flag. Escape ended a second drag at 80% even when the pointer moved back before release. With both controls disabled, Tab and Up left the value at 50%. The host shortcuts then restored the stepper and slider in turn. Keyboard actions moved to 55% and back to 50%.

The reversal went from 50% to 80% while held, then back to 20% on release. The upper arrow advanced to 25%, and a request for 48% through the stepper rounded to 50%. The [grader](../scripts/verify-ranges.py) checks each accessible value, focus, availability, the order of value and editing callbacks, the gauge fill and the end of the slider’s accent. It also samples the orange stripe behind the material and adjacent glass. Lower mean absolute RGB differences indicate a less visible stripe.

| Renderer at 125% | 50% start | 80% held | 20% released | 50% restored |
| --- | ---: | ---: | ---: | ---: |
| [Windows light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/ranges/windows/light/results.json) | 75.43 | 33.79 | 93.34 | 75.43 |
| [Windows dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/ranges/windows/dark/results.json) | 69.33 | 19.82 | 100.06 | 69.33 |
| [X11 light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/ranges/x11/1.25/results.json) | 76.36 | 34.66 | 93.01 | 76.36 |

The replay captured 102 frames and 138 accessibility observations. The measured fill, track and stripe contrast returned to their starting readings at all four scales. Two X11 passes produced identical PNGs, accessibility snapshots and callback logs. X11 started fresh at [100%](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/ranges/x11/1/results.json), 125%, [150%](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/ranges/x11/1.5/results.json) and [200%](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/ranges/x11/2/results.json). Windows received synthetic `WM_DPICHANGED` messages in the same window at 125%, 150%, 200% and back to 100%. The [desktop](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/ranges/windows/light/observations.json) stayed at 96 DPI. These measurements cover application scaling. Physical monitor transitions, GPU timing, spoken feedback and a matching SwiftUI interruption recording remain open. [Replay instructions](integration.md#replay-linked-range-input)

A separate [Windows touch run](https://github.com/cloakyard/glassloom/actions/runs/49776488230) on [Windows Server 2022](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/ranges/windows/touch/environment.json) used `InjectTouchInput` in the foreground window. The [three UI Automation elements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/ranges/windows/touch/ranges.json) stayed at 50% through contact down and a vertical swipe. A horizontal drag reached 80%, then a cancelled contact restored 50% before the edit ended. Tapping the upper stepper arrow advanced to 55% once. The slider retained focus and received the next Up key, reaching 60%. Clicking the lower arrow returned the value to 55%. During another drag, an automation write of 32 snapped to 30% and survived finger lift. Left Arrow took a 60% preview to 55%. Confirming an 80% preview through automation ended the edit without repeating the value. A late cancellation left both results intact. At a simulated 192 DPI, dragging left ended at 20%. The [host log](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/ranges/windows/touch/app.log) contains five editing intervals. The desktop stayed at 96 DPI. Physical touch, pen input and transitions between monitors still need separate runs.

The [synthetic pen run](https://github.com/cloakyard/glassloom/actions/runs/50054610226) used the same linked controls. Hover left all three at 50%. A drag advanced them to 80%. The [event log](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/ranges/windows/pen/app.log) shows the return to 50% and the end of editing before the first pen lift, after the test sent `WM_CANCELMODE`. The late release had no effect. On the next stroke, pressing the barrel button during a drag cancelled the 20% preview. All three controls returned to 50% before lift. Releasing the button and moving the tip again produced no further edits. A pen tap advanced the stepper once, then the keyboard and mouse updated the same [UI Automation elements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/ranges/windows/pen/ranges.json). A pen drag at simulated 192 DPI ended at 20%.

The last stroke requested a cancelled lift from `InjectSyntheticPointerInput`. Windows delivered an ordinary release. Neither [the pointer flags nor the high word of the message](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/ranges/windows/pen/pen.json) contained the cancellation bit. The application committed 80%. This verifies the ordinary release path. A device that delivers a flagged pen cancellation is still needed to check that path end to end.

### Windows layout and range controls

The [six public examples](../ports/windows/components.py) ran on [Windows Server 2022 at 96 DPI](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/windows-components/environment.json) in light and dark. Each sequence used one foreground window. The [grader](../scripts/verify-windows-components.py) checks the window, scale and pixel alignment before comparing the layout studies with the same 2× SwiftUI references used on Mac and Linux. The numeric controls retain the original UI Automation elements across redraws. All 98 screenshots and 12 measurement reports matched between the [first corrected render](https://github.com/cloakyard/glassloom/actions/runs/49092986003) and the [passing replay](https://github.com/cloakyard/glassloom/actions/runs/49093573219) after accounting for platform-specific focus. The first run failed the shared focus check, so its remaining reports were generated locally from the saved captures.

| Example | Observed in each appearance | Measurements |
| --- | --- | --- |
| Collections | 20 correct pointer targets in five positions. At most 56 visible cells across four collections of 1,250 items. No mismatched item pixels. | [Light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/collections/windows/light/results.json) · [Dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/collections/windows/dark/results.json) |
| Adaptive layout | Eight proposals, 28 hits and a one-pixel rule. All measured edges matched. | [Light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive/windows/light/results.json) · [Dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive/windows/dark/results.json) |
| Split views | 15 pointer states, seven keyboard states and two external edits. One-point dividers and at most 0.5 pt difference from SwiftUI. | [Light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/splits/windows/light/results.json) · [Dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/splits/windows/dark/results.json) |
| Paths | 32 matching probes across two fill rules and four drawings. Filled contours overlapped by at least 99.05%. | [Light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/paths/windows/light/results.json) · [Dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/paths/windows/dark/results.json) |
| Stepper | 14 reported values. A press changed 10 to 12, a hold reached 20, leaving the arrow stopped repeat, and only the blocked arrow dimmed at either limit. | [Light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/stepper/windows/light/results.json) · [Dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/stepper/windows/dark/results.json) |
| Slider | Requesting 68 snapped to 70. Left selected 65. Restoring 50 returned the track to its initial length. | [Light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/slider/windows/light/results.json) · [Dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/slider/windows/dark/results.json) |

In a [Windows Server 2022 follow-up](https://github.com/cloakyard/glassloom/actions/runs/51620692649) at 96 DPI, a mouse press raised the stepper to 12. Crossing the divider repeated down to 0. In separate holds, UI Automation set 6, the keyboard set 10 and Escape kept 12. The value survived mouse-up in light and dark mode.

Three issues appeared in the [original run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/windows-components/before/environment.json).

* The [divider ranges](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/windows-components/before/splits/light/ranges.json) reported read-only. The pinned AccessKit adapter maps a splitter to a separator. A writable slider with the role description `splitter` now accepts 156 pt for the column and 120 pt for the row. The [Windows focus](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/splits/windows/light/ranges.json) and the painted indicator follow the edited range. On Linux, AT-SPI leaves focus on the column after the Right key.
* The [narrow proposal](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/windows-components/before/adaptive/light/narrow.png) placed the first tile one pixel right of center. The parent and child both rounded a half pixel up. Resolving ties at the final absolute origin with round-to-even centered the [same tile](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive/windows/light/narrow.png). A fresh replay on X11 and Wayland at 1× and 2× kept all measured edges aligned.
* The [original 6 pt curve](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/windows-components/before/paths/dark/standard.png) scored 90.85% in light and 90.54% in dark. Finer stroke tessellation and [eight samples per pixel](../patches/gpui-0.2.2-windows-path-coverage.patch) brought these to 92.19% and 92.14%. The 1× binary mask ceilings are 92.57% and 92.58%. The original tolerance of 0.6 percentage points below each ceiling still applies. The extra samples apply only to the path surface. It stays at four samples if the eight-sample texture would exceed 64 MiB, the device lacks support or allocation fails.

On a [Windows 11 ARM64 adapter with four samples](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/canvas/guests/README.md), rendering small solid curves at double resolution in the existing path texture raised light stroke overlap from 90.82% to 92.28%. The dark appearance and frame cost of this fallback still need measurement.

The slider measures Windows input against the painted track. It has no new matched SwiftUI image comparison. Higher display scales, additional adapters, Narrator speech and live drag timing need separate runs. [Replay instructions](integration.md#replay-windows-layout-and-range-controls).

### Windows text ranges

The public fields example runs at 96 DPI on Windows Server 2022. The SwiftUI reference runs on macOS 27.2.1 at 2× in light appearance. The Windows client reads and selects text through `IUIAutomationTextPattern`. The native Mac replay uses the SwiftUI field editor, mouse and keyboard. The grader compares UTF-16 positions and rendered highlights in the captured windows.

After selecting and replacing the second word in “lake lake”, Undo restores the word and its selection. The Unicode sample combines a wave emoji with a decomposed accented e. The two visible characters occupy four UTF-16 units, starting at offset one. Across six nonempty selections, Windows reported both highlight edges within 1 pt of its own painted pixels. The right edge of the Unicode selection lay 3.5 pt left of SwiftUI’s, measured from the field’s left edge. The Windows provider builds character ranges from grapheme boundaries and places them using the shaped glyphs. A client that sets a new value should wait until its text pattern reports that value before acquiring a range into it. A range from the previous value can expire.

The Windows password control exposes its name and protected state with no text pattern, value pattern or descendant text nodes in the sample. Three dots remained on screen after Cut and Copy. Both commands preserved the previous plain text in the disposable Windows clipboard and the Mac fixture’s private pasteboard. The [mixed-text comparison](#wrapping-and-accessibility-in-mixed-text) covers single-line selections at 96 DPI. Autofill, IME input and higher Windows display scales remain open. [Range measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/fields/ranges/windows/light/results.json) · [SwiftUI states](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/fields/ranges/light/swiftui/states.txt)

The original .NET Framework UI Automation client exited while reading a range from the empty field on this runner. The native COM client exercises that same empty field and the nonempty selections. Compatibility with the managed reader remains open. [Managed-client test run](https://github.com/cloakyard/glassloom/actions/runs/48286737395)

A separate replay starts Narrator and requests its last spoken phrase after focusing the library field and list. The hosted runner had zero wave output devices even with its audio service running. Neither control produced a confirmed phrase. A Windows desktop with working audio is still needed to verify announcements. [Narrator readback](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/fields/ranges/windows/light/narrator.json) · [Microsoft’s Narrator commands](https://support.microsoft.com/en-us/accessibility/windows/narrator/chapter-2-narrator-basics)

### Pointer selection and undo

Type “lake lake” into a SwiftUI text field. One Undo clears all nine characters. Redo, double-click the second word and type “la”. Undo restores “lake” and selects that word. Type “k” now and Redo leaves “lake k” alone. Two consecutive Backspaces also undo together, with both restored letters selected.

The [37 steps](../reference/interaction/editing.steps) include drags in both directions inside the field, double and triple clicks, replacement, Cut and Paste. The SwiftUI fixture calls the field editor’s undo manager and uses a private pasteboard. The Mac GPUI fixture dispatches shortcuts. Linux sends pointer and keyboard input to isolated desktops and reads the text, selection and active caret through AT-SPI. These runs do not test the Mac menu command path.

All 12 runs agreed on text, selection ranges and clipboard tags across 444 frames. On [Mac](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/fields/editing/results.json), painted selection edges matched at 2× in both appearances. Text and focus edges differed by at most 0.5 pt. On software X11 and Wayland at 1× and 2×, the largest highlight difference was 1 pt in [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/fields/editing/linux/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/fields/editing/linux/dark/results.json) mode. The replay measures a plain field. Search shares the editor. Drag scrolling, live composition, undo across focus changes and Windows still need native comparisons.

### Linux field typography

The Linux fixture resolved GPUI’s default regular font to DejaVu Sans. In `lake lake` the highlight started at 62 pt in both systems. The original Linux advance was 57.5 pt against 52 pt in SwiftUI. The nearest whole-point size is 12 pt (`13 × 52 / 57.5`). Fields and search now shape that fallback at 12 pt. The same shaped line drives drawing, clicks, scrolling, caret and input-method geometry. Custom fonts retain the 13 pt size. Masked values use fixed dot spacing.

The [separate replay](../reference/interaction/typography.steps) selects ten ASCII strings in a regular field. SwiftUI inserts through its field editor, Metal uses the public Rust setters, and Linux types into disposable X11 and Wayland sessions. The [Mac captures](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/fields/typography/results.json) matched SwiftUI’s selection edges at 2× in both appearances. The table gives the mean absolute distance between right edges for each software Linux run. Both compositors produced the same distances at a given scale.

| Scale | Before, [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/fields/typography/before/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/fields/typography/before/dark/results.json) | Now, [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/fields/typography/linux/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/fields/typography/linux/dark/results.json) |
| --- | ---: | ---: |
| 1× | 4.9 pt | 1.5 pt |
| 2× | 4.7 pt | 1.45 pt |

Eight strings improved in every run. The largest absolute difference fell from 10.5 pt to 3 pt. At 2×, the email address went from 10.5 pt too wide to 1 pt too wide. Two samples regressed. `WWWM` went from 1 pt too wide to 3 pt too narrow. `AVATAR` went from 1.5 pt too wide to 2.5 pt too narrow. The maximum ink edge difference was 3.5 pt. These results cover a single fallback family and Latin samples. Other scripts, other fonts and native Windows remain unmeasured.

Run `./scripts/compare-fields --typography` on Mac, then `./scripts/compare-linux --typography` and `GLASS_APPEARANCE=dark ./scripts/compare-linux --typography`. The [grader](../scripts/verify-fields.py) checks painted highlights and text against the expected string and selection trace. It verifies AT-SPI ranges, requires matching adapters and font names, and compares each scale with the 13 pt baseline. The [preview check](../scripts/check-preview) regrades both sets of screenshots.

### Search and completion

The [SwiftUI scene](../reference/interaction/SearchReference.swift) uses the native window toolbar, `searchable`, `searchScopes`, `searchSuggestions`, `searchCompletion` and `ContentUnavailableView.search`. The [Rust scene](../crates/glassloom/examples/search/scene.rs) draws a toolbar in GPUI content and keeps its window size fixed. Both use the [same 19 steps](../reference/interaction/search.steps) in light and dark. Mac uses window-local AppKit events for SwiftUI and GPUI keystroke dispatch for the Rust input handler. X11 and Wayland use virtual input at 1× and 2× on llvmpipe.

Focusing search adds a 36 pt scope row. SwiftUI also grows the window from 412 to 448 pt. Glassloom keeps spare space at the bottom when the row is hidden. Typing `la` shows three suggestions. Down, Down, Up, Down moves the highlight between centers at y = 64 and 88 pt while the query stays unchanged. Return accepts Lagoon. Escape clears it and hides the scopes. Water narrows the list to two entries. Typing `laz` shows the empty state. Backspace restores both entries. A plain Return submits the text, the clear button empties the query and Escape dismisses the field while preserving Water.

| Largest difference from SwiftUI | [Mac](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/search/results.json) | [Linux light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/search/linux/light/results.json) | [Linux dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/search/linux/dark/results.json) |
| --- | ---: | ---: | ---: |
| Result marker center | 0 pt | 0 pt | 0 pt |
| Suggestion highlight center | 0 pt | 0 pt | 0 pt |
| Empty icon and text vertical bounds | 1 pt | 1.5 pt | 1.5 pt |

The [grader](../scripts/verify-search.py) checks logs separately from the painted focus ring, scope highlight, suggestion rows and result markers. All ten Glassloom runs reproduced the query, scope value, visible results and focus. Two differences remain. SwiftUI invoked the search handler twice on keyboard completion and once on plain Return. Glassloom intentionally emits one event per action. In seven native captures the selection binding and results switched to Water while All stayed highlighted. Glassloom highlights Water. These observations apply to this fixture on macOS 27.2.1.

Run `./scripts/compare-search` on a 2× Mac and `./scripts/compare-linux --search` in each appearance. The saved window heights are post-input samples. Timing, token editing, pointer completion, live IME composition, accessibility and Windows remain open. This search fixture does not establish standalone TextField parity.

#### Windows search and nested scrolling

On Windows Server 2022 at 96 DPI, the standalone search example replayed the same 19 steps as the SwiftUI window in light and dark. The result markers and suggestion highlight centers matched to the pixel. The empty-state icon and lettering differed by at most 1 pt vertically. Both filtered Water correctly. SwiftUI kept All highlighted through seven of the filtered frames and delivered three callbacks across the two Returns. Glassloom highlighted Water and delivered two callbacks. [Light search](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/search/windows/light/results.json) · [Dark search](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/search/windows/dark/results.json)

The original Windows window exposed only its Reset button to UI Automation, even while the search field showed a focus ring. The search editor now publishes its accessible name, value, text range and selection. The first provider replay then exposed a stale layout. Programmatic focus painted the ring while the scope strip remained hidden. The current action presents search in the same update as focus. The client replay focuses Find places, sets a query containing an emoji, selects the emoji, deletes it, undoes the edit, accepts a completion and regains focus after Escape. The [standalone UI Automation trace](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/search/windows/light/observations.json) follows Lake, Lagoon and the Water radio button. The original check expected focus to remain on the editor for every open frame. The current comparison checks the active control, selected row, filtered labels and painted scope independently. Narrator announcements, Windows IME composition and native toolbar placement remain open. [Original control tree](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/search/windows/before-focus/light/missing-editor/observations.json) · [Focus before the layout fix](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/search/windows/before-focus/light/collapsed-scopes/refocused.png) · [Windows input replay](../ports/windows/search_scroll.py)

The same desktop sent 17 single-detent Win32 wheel events, on vertical and horizontal pages in both appearances. Both Windows wheel settings read 3. The exposed color bands showed 78 pt travel on each axis, matching the 78 pt SwiftUI system event. A child with 2 pt left moved those last 2 pt alone. The next notch moved the parent 60 pt. All 68 settled positions matched across the four runs. Both glass capsules and the background returned to their initial pixels inside the sampled window area. [Vertical light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/windows/vertical/light/results.json) · [Horizontal dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/windows/horizontal/dark/results.json)

Regular glass still differs visibly on this 1× Windows desktop. At the same backdrop positions the mean absolute sRGB channel differences across the two capsule rims ranged from 8.89 to 18.42 out of 255. The largest difference occurred when scrolling the vertical parent over the horizontal child in dark appearance. The grader averages the four SwiftUI 2× samples covering each Windows pixel and grades the 2 pt rim separately from the interior. Precision touchpads, momentum, other DPI settings and hardware presentation timing remain open. Run `python3 scripts/verify-windows-search-scroll.py light --check-recorded` and repeat with `dark`. [Vertical dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/windows/vertical/dark/results.json) · [Horizontal light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/windows/horizontal/light/results.json)

### Searchable library windows

The [SwiftUI reference](../reference/interaction/LibraryReference.swift) opens a real `WindowGroup` containing a selectable list, a search field and two detail lines of `Text`. Its window toolbar uses a `ToolbarItemGroup` for Previous and Next, and a separate `ToolbarItem` for New Window. The [Rust scene](../crates/glassloom/examples/library/scene.rs) opens the same four places on Metal, X11 and Wayland.

| Action | Observed result |
| --- | --- |
| Choose Next, click Larch, press Down, choose Previous | The detail changed from Lake to Lagoon, Larch, Pine and back to Larch. |
| Narrow the window from 680 to 500 pt | Larch stayed selected. All three actions kept their distance from the right edge. |
| Focus Find, type “p”, press Tab, choose Next | The detail first read “Selected: No selection” and “1 place”, then showed Pine. |
| Open a second window and advance twice | The second window started at Lake with four places and moved to Larch. |
| Close the second window and widen the first | The original window still showed Pine and one place at both widths. |

The [first Metal capture](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library/before/gpui/wide.png) placed the toolbar buttons 32 pt below SwiftUI, and the search shortcut missed the field. Giving focus a target on open and drawing into the transparent titlebar corrected both outcomes. The three button centers are now 26 pt from the top in all 12 configurations. The largest horizontal difference from SwiftUI was 9.5 pt on Mac and 14.5 pt on Linux. On Mac, the visible selection text matched SwiftUI’s horizontal origin and height. Its vertical origin and width differed by at most 0.5 pt. The Linux text ran up to 26.5 pt wider. [SwiftUI and Metal measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library/results.json) · [Light Linux measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library/linux/light/results.json) · [Dark Linux measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library/linux/dark/results.json)

The 13-step replay in both appearances produced 156 settled window captures across SwiftUI, Metal, and X11 and Wayland at 1× and 2× on llvmpipe. Vision read the expected selection and count from all 312 screenshot lines independently of the accessibility tree. A fresh replay reproduced all three measurement reports. X11 returned a black first capture in each of its four runs. The archive retains those frames. SwiftUI reported focus moving from the text field to the outline after Tab. Linux reported entry then tree. Mac Glassloom reported the window for both, even though the field accepted typing. In this recording the disabled Linux buttons lost their click action but AT-SPI still exposed the enabled flag. The [adapter update](#linux-accessibility-cache-and-disabled-controls) corrected that flag. Screen-reader navigation, toolbar overflow and customization, hardware Vulkan and Windows runtime behavior remain open.

Run `./scripts/compare-library` on Mac, then `./scripts/compare-linux --library` and `GLASS_APPEARANCE=dark ./scripts/compare-linux --library` with Docker. The Mac host also runs Vision on the Linux captures. Use the measurement Python environment to run `python3 scripts/verify-library.py --check-recorded` or regrade all three reports with [the archived replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/scripts/check-preview).

On Windows Server 2022 at 96 DPI, the same 13 navigation states preserved each window’s search and selection. The selection label began at the same horizontal position as SwiftUI and ran up to 5 pt wider. UI Automation now reports the edit field after Find and the tree after Tab. The [original capture](https://github.com/cloakyard/glassloom/blob/c5a73a69/evidence/interaction/library/windows/light/results.json) reported the window in both states. [Windows readback](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library/windows/light/results.json)

### Dragging a toolbar button

Press Next, drag 8 pt inside, then drag 60 pt down and release outside. Lake stays selected. Repeat the outward drag, return inside and release. The selection advances once to Lagoon. Before the fix the Mac Glassloom window moved up to 119 pt vertically. Reserving the trailing actions in the transparent native titlebar kept the window stationary at all eight sampled states. Dragging blank titlebar space still moved the SwiftUI and Glassloom windows by 23 × 17 pt in both appearances.

In the first comparison, the settled pixels differed. At two patches either side of the chevron, the light SwiftUI face brightened by 13.5 luminance levels on press and Glassloom darkened by 33. In dark appearance both brightened, by 49 and 25 levels respectively. SwiftUI kept some highlight while held outside, whereas Glassloom returned to its resting shade. Both releases restored the face to within two levels of rest in both appearances. Those captures measured settled pointer states. [Before and after, with SwiftUI](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-toolbar-drag/results.json)

At 96 DPI on Windows the eight input states also held the client origin fixed. The outside release kept Lake selected and the re-entry release selected Lagoon. In that first implementation, the light pressed face darkened by 33 levels. [Windows toolbar drag](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-toolbar-drag/windows/light/results.json)

#### Toolbar press and recoil

The first press calibration paired two 32 pt navigation actions with a 4 pt gap. The [shared toolbar capsule](#shared-toolbar-capsule) below measures the outline and the active areas between the arrows. In the native SwiftUI toolbar the face and outer rim settle at different times. The pointer moves 8 pt right and then 16 pt left while held, leaves the control by 60 pt, re-enters and releases. The chevron stays near its original position through the reversal. All replays began with Lake selected and ended on Lagoon. The separate cancellation replay kept Lake selected after an outside release, including when the pointer moved back over Next. Dragging blank titlebar space still moved both Mac windows by 23 × 17 pt. [Cancellation and re-entry after calibration](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-toolbar-drag/calibrated/results.json) [Shared input](../reference/interaction/toolbar-motion.json) · [Initial Mac measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-toolbar-motion/before/mac/results.json) · [Windows baseline](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-toolbar-motion/before/windows/results.json)

| Mac measurement at 2× | SwiftUI light | Glassloom light | SwiftUI dark | Glassloom dark |
| --- | ---: | ---: | ---: | ---: |
| Outward travel of the darkest right-rim pixel on press | 1.5 pt | 1.5 pt | 1.5 pt | 1.5 pt |
| First presentation back at the resting rim pixel through release | 96 ms | 98 ms | 103 ms | 108 ms |
| First presentation halfway from the held face to the released face | 213 ms | 217 ms | 103 ms | 108 ms |

A second run put the resting rim back at 95 ms for both light windows. In dark appearance the rim returned at 98 ms in SwiftUI and 104 ms in Glassloom. Timing values refer to observed frames on this Mac. [Independent repeat](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-toolbar-motion/repeat/mac/results.json)

ScreenCaptureKit recorded the Mac windows at 2× in sRGB. Two patches either side of the chevron measure face brightness on a 0–255 scale. The mean absolute difference across the nine settled states fell from 19.83 to 2.22 in light appearance and from 19.07 to 0.66 in dark. At each timestamp the verifier uses the last presented frame. The comparison samples the first 250 ms of six input phases at fixed offsets. The mean differences there were 1.73 and 4.04 levels. The resting right edge is still 0.5 pt farther out in SwiftUI, and the earlier circular join curves farther inward. Its dark chevron also grows slightly on press. Glassloom paints a fixed chevron. [Mac frame measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-toolbar-motion/mac/results.json) · [Light release, quarter speed](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-toolbar-motion/mac/light/release.mp4) · [Dark release, quarter speed](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-toolbar-motion/mac/dark/release.mp4)

X11 and Wayland on software Vulkan reproduced the outward rim shift at both scales. The measured shift was one pixel at 1× and three pixels at 2×. Mean settled face error was 2.22 levels in light appearance and 0.44 in dark across all four Linux configurations. A transparent pointer theme kept the Sway software cursor out of the crops while preserving its input events. On the hosted Windows desktop at 96 DPI, UI Automation supplied the bounds for Next and the face error measured 2.22 levels in light appearance and 0.81 in dark. The light rim moved one pixel. In the separate Windows cancellation replay, the light face brightened by 13.5 levels on press and returned to its hovered value after release. Lake stayed selected after an outside release and Lagoon was selected after re-entry. [Calibrated Windows cancellation](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-toolbar-drag/calibrated/windows/light/results.json)

In dark appearance the held rim had no distinct trough at 1×. The recorder waited for a complete late sample at each pointer position. The longest gap between Windows samples was 283 ms in light appearance and 141 ms in dark. The Windows and Linux figures are window readbacks. Display presentation timing, touch input, trackpad pressure, reduced motion and larger toolbar groups need separate comparisons. [Light Linux frames](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-toolbar-motion/linux/light/results.json) · [Dark Linux frames](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-toolbar-motion/linux/dark/results.json) · [Windows frames](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-toolbar-motion/windows/results.json)

#### Adaptive toolbar commands

We resized a SwiftUI window with two `ControlGroup` items, flexible and fixed `ToolbarSpacer` items and a standalone Add button. The [recording](../reference/interaction/AdaptiveToolbar.swift) reads the installed toolbar's visible items and records the menu tree when AppKit sends an action. The [Rust example](../crates/glassloom/examples/adaptive_toolbar/scene.rs) reserves 232 pt for leading content and resizes a pane inside a fixed window. This lets the same input reach all twelve samples on tiling desktops. The results describe these widths and this title budget.

| Sampled width in points | Inline actions | More menu |
| --- | --- | --- |
| 640, 560, 540 and back to 640 | Previous, Next, Pin, Copy, Share, Add | Hidden |
| 520, 440, 400 | Previous, Next | Pin / Copy / Share submenu, Add |
| 360, 320, 280, 240, 200 | None | Previous / Next submenu, Pin / Copy / Share submenu, Add |

At 520 pt the two Down presses and Return invoked Add. At 360 pt Down, Right, Down and Return opened the second group, skipped disabled Copy and invoked Share. After expanding, six clicks delivered Previous, Next, Pin, Share and Add exactly once each. The [first Windows replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/before/windows/share.png) picked Next from the wrong submenu. A repeated mouse move at the same location cleared the initial highlight. Ignoring that duplicate preserved the selection in both appearances.

The [SwiftUI reference](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/swiftui/results.json) and the [Mac replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/mac/results.json) used macOS 26.7.3 at 1× with Reduce Motion and Reduce Transparency enabled. Maximum horizontal icon center differences were 2 pt on Mac, 2 pt on [Windows](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/windows/results.json) and 2.33 pt on [Linux](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/linux/results.json). We measured the visible ink, including the double chevron, inside each button. All twelve desktop runs matched the action sequence. Escape also cleared the menu at 200 pt.

These are partial results for icon placement, grouped overflow and input. The measurements leave live window drag, screen reader announcements, menu sizing, material contrast and motion open. The study covers automatic macOS toolbar overflow. It does not exercise a custom SwiftUI `ToolbarOverflowMenu` declaration. See the [recording notes](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/README.md) for the raw files and replay commands.

#### Focus during toolbar resizing

A 34-step keyboard replay changed pane width, reordered hidden commands, moved focus outside the bar and removed a focused button. All 408 settled observations passed across [Mac](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/focus/mac/results.json), [Windows](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/focus/windows/results.json) and [Linux](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/focus/linux/results.json). Each run invoked Next once and Share twice. Copy stayed disabled. We checked the painted focus ring and highlighted row independently of the accessibility tree.

Two regressions needed different checks. Removing Share [lost keyboard focus](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/focus/before/removal/tree.json) and prevented the next key from reaching the example. The shared button traversal now moves focus to Add. At 400 pt the [old submenu](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/focus/before/overlap/mac/same-items.png) covered the parent while still exposing the correct focused command. Scheduling another frame after layout moves the [child panel](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/focus/mac/light/focus/same-items.png) to the free side and keeps Share highlighted.

An external accessibility client asked [SwiftUI](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/focus/swiftui/results.json) to focus Next and Share. With Keyboard Navigation off, both requests succeeded in both appearances. Hiding the focused control moved accessibility focus to the window. It stayed there on expansion. Glassloom keeps the keyboard route through More and restores the selected command on expansion. The two experiments use different input paths. The [window resize study](#toolbar-resize-thresholds) repeats the reference with Keyboard Navigation on and tests a host-controlled focus destination.

One of 16 early Linux samples showed the first popup in AT-SPI before it appeared on screen. The settled sample matched without new input. A separate Mac Escape capture still showed the menu once. Both samples on the repeat showed dismissal. See the [recordings and protocol](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/focus/README.md) for the earlier failures and the display settings.

#### Toolbar resize thresholds

The twelve original widths missed a state where only Add moved into More. We stepped a SwiftUI Places window from 552 down to 350 pt and back in 1 pt increments. AppKit reported the same groups in light and dark appearances. At 540 pt the previous direction matters. Add is inline while shrinking and still hidden while expanding.

| Inline commands | Shrinking from 552 pt | Expanding from 350 pt |
| --- | --- | --- |
| All six | 537–552 | 549–552 |
| Previous, Next, Pin, Copy, Share | 529–536 | 529–548 |
| Previous, Next | 388–528 | 388–528 |
| None | 350–387 | 350–387 |

The [earlier X11 run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/resize/before/resize.log) differed from SwiftUI at 96 of 810 sampled widths across two focus targets. Glassloom now reserves less space next to More and waits for 12 extra points before returning the last group. With the same 232 pt leading budget, all 810 painted command lists on each of macOS, Windows, X11 and Wayland matched the native reference. The default keyboard route through More also preserved Next or Share throughout each sweep. The [results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/resize/results.json) isolate the focus route from the command list.

With Keyboard Navigation enabled, the [external AX client](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/resize/swiftui/light/focus/tree.json) again found that SwiftUI moved focus to the window when the focused command disappeared. We supplied a persistent window root via `.focus_on_collapse(&root)` and replayed eight corresponding states on each desktop. Glassloom focused the requested button, then the root on collapse, and kept the root focused through expansion. These 32 checks observed GPUI focus handles. External screen reader announcements remain open.

The [recording protocol](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/resize/README.md) covers programmatic client size changes at 1×. See the [window-edge replay](#dragging-the-window-edge) for the corresponding live resize. Custom spacers and transition timing still need separate comparisons.

#### Dragging the window edge

The same 540 pt window can show either Add or More. We dragged the right edge of a SwiftUI Places window, then repeated the widths with `NSWindow.setFrame`. During a drag AppKit restored Add at **537 pt**. The programmed resize restored it at **549 pt**. Direct jumps, one-point steps, and changes to the delay between steps preserved the programmed threshold. Turning Keyboard Navigation on and off preserved both thresholds.

| Expanding after a collapse | 536 pt | 537–548 pt | 549 pt |
| --- | --- | --- | --- |
| [Live border drag](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/edge/swiftui/fine/trace.json) | More | Add | Add |
| [Programmed resize](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/edge/swiftui/steps.json) | More | More | Add |

Glassloom used to wait the extra 12 pt for both paths. The [older Mac frame](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/edge/before/mac/held-8.png) shows More at 540 pt. The current toolbar uses the live threshold for width changes delivered by the window manager. It also holds the first five actions in place as space opens up before More. Compare [SwiftUI](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/edge/swiftui/edge/held-8.png) and [Glassloom](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/edge/mac/edge/held-8.png).

The [replay protocol](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/edge/README.md) checks the actual client width separately from the requested pointer endpoint. On headless Sway, a quick drag to 360 pt delivered a 408 pt window. Glassloom displayed Previous, Next and More at that width. The [early SwiftUI release](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/edge/swiftui/edge/release-2.png) also shows why the comparison keeps two observations after mouse-up. AppKit had reported six commands, yet only the navigation icons were visible. They all appeared in the [settled frame](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/edge/swiftui/edge/settled-2.png).

#### Right-to-left toolbars

We kept the English commands and physical chevron symbols fixed and changed the process layout direction on macOS 26. The SwiftUI window moved the title and traffic lights to the right. Both the groups and their members changed sides. Compare [left-to-right](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/direction/swiftui/ltr/frame-0.png) with [right-to-left](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/direction/swiftui/rtl/frame-0.png). The same groups fit at 388, 529 and 537 pt in both directions.

At 360 pt the [native action log](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/direction/swiftui/rtl/inputs.json) shows Share after Down, Left, Down and Return. Replacing Left with Right delivered Add. Tab from Next moved to Pin, then to Share. Shift-Tab returned to Pin. Disabled Copy stayed out of this route.

The [desktop replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/direction/README.md) checks 44 steps in 12 configurations. Across macOS, Windows, X11 and Wayland the largest difference in measured horizontal icon centers was 2 pt. Switching direction with [Share selected](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/direction/linux/x11/1/selected.png) moved [the menu](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/direction/linux/x11/1/ltr.png). Switching back [restored its position](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/direction/linux/x11/1/rtl.png). Expanding the pane restored focus to the inline Share button. The checks cover layout direction, keyboard navigation and action delivery. The next comparison uses real translated captions. Inline arrow behavior remains open.

#### Editing search during toolbar resizing

In a macOS 26 SwiftUI navigation item, a click activated the field editor even though the view’s focus binding stayed false. After typing `lake` and selecting the final two letters, the [live field editor](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/search/swiftui/search.json) kept the selection at 520 pt. At 360 pt the item disappeared. Widening the window restored the bound string but left keyboard focus outside the field. Typing `g` left `lake` unchanged.

Glassloom reserves the leading slot for an editor that stays mounted. After the same width changes, including a stop at 240 pt, typing `g` produces `lag`. This is a deliberate difference for content toolbars. The [49-step replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/search/README.md) follows the query, selected range and painted focus ring. In a 132 pt pane the 64 pt field still accepts the highlighted completion. Tab reaches More, Escape closes its menu and Shift-Tab returns to the editor. In a 240 pt high window the last two suggestions scroll into view. A pointer selection submits Lake under Water. Accessibility actions then select All and submit Lake once under that scope.

On Windows, a new field could draw its focus ring before receiving a focus notification. In [the earlier recording](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/search/before/light/highlight.png) pressing Down had no effect and Return submitted the prefix. The editor now checks its focus handle during presentation. [The same input](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/search/windows/light/search/highlight.png) highlights Lagoon and submits that completion once.

#### Search composition and accessibility

Across 588 [toolbar observations](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/search/README.md#search-across-three-desktops), Ctrl+Page Down narrowed eight matches for `l` to the two in Water. Ctrl+Page Up restored All. Up reached Lagoon or Lyon depending on the active scope. The replay checks the selection against the painted highlight and the accessibility tree on macOS, Windows and Linux.

The toolbar replay changes pane width inside a fixed window. A [separate composition study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/search/README.md#composition-during-window-resizing) resizes the window itself with Japanese text and an emoji still marked. In the 180 pt Mac window the text client originally reported the start of the marked range at −129.4 pt. Clipping the range to the editor viewport moved it to the visible underline at 46 pt. On Wayland the previously reported 56 pt position stayed stale after resizing. Notifying the input method when the painted position changes brought the committed position to 46 pt and back to 56 pt on restoration. The 30 AppKit and 44 Wayland observations use controlled input.

On X11, an early focus event could request an input context before XIM opened the connection. [The Linux adapter](../patches/zed-linux-xim.patch) now waits for the initial context. A second issue left the Fcitx Pinyin candidate window 69 pt from the visible mark at 1×. The adapter had been reporting the selection endpoint and ignoring layout changes during composition. [Both update paths](../patches/zed-linux-xim-position.patch) now use the same marked line and accept updates from the focused window during composition. Across [60 observations](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/search/README.md#x11-pinyin-candidates) at four scales, the candidate panel started within 1 pt of the underline. Undo restored the selected text after conversion. Continuous drag resizing and native candidate panels on the other desktops remain open.

[Orca on X11 and Wayland](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/search/README.md#orca-speech) requested the selected radio button, read the completion and returned to “Find places entry Lake”. One 2× X11 attempt missed three announcements during an AT-SPI timeout. An isolated retry passed, giving 36 matched focus and speech checkpoints across the four complete runs. The recordings leave VoiceOver and Narrator open.

#### Shared glass through toolbar overflow

[Five strength settings](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/search/README.md#shared-material) exposed a mismatch when opacity was enabled. The field and the inline capsule used the neutral toolbar color, while More used the material-specific solid tone. The three surfaces now resolve the same toolbar material. The popup keeps the menu profile. In 168 software-rendered observations, attempting to adjust the disabled slider preserved the saved strength. Restoring transparency returned every pixel in the top 126 pt to the previous Frosted frame at both widths.

The X11 and Wayland light-mode toolbar regions agreed across 40 paired frames after input at 1× and 2×. Before input, the mean absolute channel error was 5.643 and 5.702 respectively. The [activation study](#toolbar-activation) below explains that difference. Native optical calibration still needs a matched SwiftUI backdrop.

#### Toolbar activation

The original light X11 launch frames at 1× and 2× exactly match the inactive toolbar. Their Wayland counterparts match the active toolbar. In [eight focus transfers](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/search/README.md#toolbar-activation), the sampler reached its active appearance without a click or keypress. Focusing another window and returning reproduced both states. The field and grouped buttons changed together while the exposed stripes stayed fixed. Material sweeps now wait for an active render. The separate startup recording still captures the transition. In a fresh 168-frame sweep, the active light toolbars matched at 1× and 2× from the initial frame onward.

A separate 1.5× recording logged an inactive render while the window still showed the active rim throughout a 750 ms observation. The recorder now waits for a settled change before restoring focus. In four concurrent X11 replays, two first captured the inactive rim more than 950 ms after focus moved away. All four eventually matched the same inactive pixels. This leaves a first-use delay to investigate on hardware. Software readbacks cannot establish which frame a display presented first.

#### Mixed-script toolbar text

On Windows, [the original toolbar](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/bidi/before/light/ar-long.png) put the Arabic city on the left and the ellipsis on the right. The width was plausible. Measuring each word in isolation and locating it inside the mixed title caught the reversal. [Glassloom now uses the origin and direction supplied by DirectWrite](../patches/gpui-0.2.2-windows-bidi.patch). Compare the [corrected title](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/bidi/windows/light/bidi/ar-long.png) with [SwiftUI](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/bidi/swiftui/ar/0-360.png). Both keep Paris and the digits 24 together in reading order. The same check covers [Hebrew](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/bidi/windows/light/bidi/he-long.png).

At 360 pt the long Arabic title in SwiftUI spans x = 120–251 pt. Glassloom spans 126–251 pt on Mac, 119–251 pt on Windows and 119–251 pt on X11 at 1×. The fonts take different amounts of space. All ten SwiftUI title cases admitted groups at the same widths as the English control.

The [28-step replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/bidi/README.md) checks the full static title separately from the visible line. It follows Share through translation, skips disabled Copy, invokes two different actions and checks that returning from a submenu preserves the parent. The 336 observations cover macOS, Windows, X11 and Wayland. UI Automation exposes only the modal subtree while the menu is open, so the Windows title is checked with the menu closed.

[Orca on Linux](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/bidi/README.md#screen-reader-replay) requested the full Arabic and Hebrew command names and produced monitor audio at 36 checkpoints. The four final runs exited cleanly after we separated reader shutdown from app teardown. The audio excerpts cover four seconds per step. Voice selection, pronunciation, VoiceOver and Narrator remain open.

#### Localized toolbar titles and menus

We changed the SwiftUI window title independently of the command captions. Seven titles, including an empty string, Japanese text and two long German titles, ran with English and German commands. All 14 combinations admitted the same groups at 388, 529 and 537 pt when approached from 900 pt. The [long title](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/captions/swiftui/de/4-360.png) occupied x=109–242 at 360, 400 and 540 pt. It reached x=404 in the 840 pt window.

At 360 pt Glassloom previously let the title expand when the last inline group disappeared. The trailing layout now puts spare space before More. With 96 pt reserved for window controls inside the 232 pt leading slot, the title ends at x=242 on [Mac](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/captions/mac/light/captions/start.png), x=234 on [Windows](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/captions/windows/light/captions/start.png) and x=237–238 across the Linux scales. Matching ink bounds does not establish identical typography.

The [original German submenu](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/captions/before/share.png) covered the parent even with the right command focused. At 1× on X11 the [new Share selection](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/captions/linux/x11/1/share.png) ends at x=178. Its parent row starts at x=183. The shared menu measures direct children before opening, limits each side to the available space and shortens visible captions at grapheme boundaries.

Across [204 settled observations](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/captions/results.json), the keyboard selection and accessibility focus agreed. Switching to English and back preserved Share, and disabled Copy stayed out of the keyboard route. The [protocol](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/captions/README.md) separates these desktop replays from the native title measurements. Right-to-left placement, system menu geometry and speech output still need comparison.

#### Shared toolbar capsule

A macOS window toolbar draws Previous and Next inside one continuous outline. We measured the join separately from the individual button highlight. The library example now uses a 36 pt thick capsule behind two 34 pt buttons with a 5.5 pt gap. The SwiftUI AX centers were 40.5 pt apart and the Glassloom centers were 39.5 pt apart. Independent hit areas preserve cancellation and re-entry. An ordinary group of circular glass surfaces still uses its blending distance.

| Maximum distance from SwiftUI’s upper or lower edge | Earlier join, midpoint | Capsule, midpoint | Capsule, across sampled span |
| --- | ---: | ---: | ---: |
| Light, at rest | 6 pt | 0.5 pt | 0.5 pt |
| Light, held | 6 pt | 0.5 pt | 1 pt |
| Dark, at rest | 6 pt | 0 pt | 0 pt |
| Dark, held | 6 pt | 0 pt | 0.5 pt |

For each of eight pointer states, we scanned 65 equally spaced columns between 10% and 90% of the distance between the two accessible button centers. Starting 23 pt above and below the centerline, we took the first pixel whose luminance differed from the local exterior by 3 levels in light appearance or 12 in dark. The scans measure both edges of the join at 2×. Under press the native outline bows out by about half a point at the middle. Glassloom’s edge stays straight there. The centerline click replay below measures hit testing separately. The end caps still need an outline comparison. [Before and after](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-toolbar-capsule/results.json) · [Capture and analysis](../scripts/verify-toolbar-contour.py)

A centerline click replay found that the 32 pt buttons with an 8 pt gap missed the actions 3 pt to either side of the middle. We widened the buttons to 34 pt and set the gap to 5.5 pt. In a fresh replay all 17 whole-point positions from −8 through +8 matched SwiftUI in each appearance. Every trial began with Lagoon selected. Offsets −8 through −3 selected Lake, −2 through +2 kept Lagoon selected, and +3 through +8 selected Larch. This comparison covers mouse clicks at the vertical midpoint on Mac. Diagonal approaches, touch and the complete target outline remain open. [Original nine positions](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-toolbar-capsule/hit/before/results.json) · [Current 17 positions](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-toolbar-capsule/hit/results.json)

A separate nine-phase replay tracked the darkest pixel on the right rim. Both Mac apps moved it outward by 1.5 pt. After release it returned at 98 ms in SwiftUI and 104 ms in Glassloom in light appearance, and 95 ms and 113 ms in dark. The resting right rim in Glassloom was 0.5 pt farther from the accessible center. These are observations from one run. The separate drag replay kept Lake selected after releasing outside and selected Lagoon after re-entry on both apps. [Motion and release](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-toolbar-capsule/motion/mac/results.json) · [Action readback](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-toolbar-capsule/mac/results.json)

On software Vulkan, X11 and Wayland each completed the same gesture at 1× and 2× in both appearances. Before the press and after the pointer left, the largest edge difference from the 2× native reference was 0.5 pt across all eight configurations. The Linux capture locates both button centers through AT-SPI. [Linux edge profiles](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-toolbar-capsule/linux-contour.json) · [Light gesture](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-toolbar-capsule/motion/linux/light/results.json) · [Dark gesture](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-toolbar-capsule/motion/linux/dark/results.json)

On a hosted Windows desktop at 96 DPI, both outlines at rest and after release were within 0.25 pt of the 2× SwiftUI scan. UI Automation located both 34 × 34 pt buttons. Their centers were 40 pt apart on the 96 DPI pixel grid. The light right-rim trough moved one physical pixel. The held dark rim had insufficient contrast to measure its displacement at this scale. The separate light appearance replay kept Lake selected after release outside and selected Lagoon after re-entry. [Windows cancellation and re-entry](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-toolbar-capsule/windows/light/results.json) [Windows edge profiles](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-toolbar-capsule/windows-contour.json) · [Windows motion](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-toolbar-capsule/motion/windows/results.json) · [Capture environment](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-toolbar-capsule/motion/windows/environment.json)

### Actions on a library row

The SwiftUI library uses a row’s `contextMenu`, an `alert` to mark a place for review, and a `confirmationDialog` with a destructive Remove action. The Rust library uses the same four places. Each 16-step replay changes only the example window’s data. The study captured both appearances on macOS 27.2.1 at 2× and on X11 and Wayland at 1× and 2× using llvmpipe. [SwiftUI fixture](../reference/interaction/LibraryReference.swift) · [Integration](integration.md#act-on-a-library-row)

| Interaction | Measured result |
| --- | --- |
| Select Larch and secondary-click Lagoon | The alert asks to review Lagoon while Larch stays selected. Escape returns to Larch with zero reviews. |
| Secondary-click Larch and press Escape | Both menu commands disappear. Neither runs. Shift-F10 opens this menu in Glassloom. SwiftUI ignored that shortcut with Keyboard Navigation off. |
| Open the review alert and press Return | The default action records exactly one review. Escape in a separate presentation records none. |
| Open the removal confirmation | Clicking the adjacent row leaves the dialog open. Escape cancels. Return leaves the destructive action pending. |
| Click Remove, then press Down | Larch disappears, the count drops from four to three, and Down selects Lake in the surviving list. |

All 192 captured states passed the accessibility and screenshot checks. Vision read the selection, available actions and visible outcomes independently of the semantic tree. The verifier accepts a capital O for the final zero in the numeric receipt, a substitution Vision made on Mac. It also checks the actual capture hash and button bounds. On Mac, SwiftUI reported the outline after dismissal and a sheet during confirmation. Glassloom reported the window for both. Linux initially reported the window frame while commands and dialogs were open. Moving keyboard focus onto the named accessibility elements let AT-SPI report the menu, alert and dialog, then the original tree item on dismissal. Live VoiceOver and Orca announcements are still open. [Initial X11 focus readings](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-actions/before/linux/x11-1.json) · [Mac report](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-actions/results.json) · [Light Linux report](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-actions/linux/light/results.json) · [Dark Linux report](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-actions/linux/dark/results.json)

SwiftUI stacked the alert’s two buttons and placed the destructive confirmation’s actions side by side. Glassloom aligned all four centers within 0.5 pt and exposed hit bounds 2 pt smaller in each dimension. The first Rust panel showed a focus ring on Cancel before keyboard traversal and had no visible shadow. After moving initial focus to the panel and adding the shadow, mean error in shadow darkening across five positions below the Mac confirmation fell from 15.0 to 3.4 grayscale levels in light appearance and from 2.8 to 0.1 in dark. Native menu width, system-supplied commands, glass material, motion, long labels and Windows runtime behavior still need comparison. [First panel](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-actions/before/light/confirmation.png) · [Revised panel](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-actions/light/gpui/confirmation.png)

Run `./scripts/compare-library --actions` for the SwiftUI and Metal windows. Use `./scripts/compare-linux --library --actions` and repeat with `GLASS_APPEARANCE=dark` for the four Linux configurations. A Mac host runs Vision on the screenshots. With the measurement Python environment, [the archived replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/scripts/check-preview) regrades the archived captures on any host.

The 96 DPI Windows replay kept Larch selected when a secondary click targeted Lagoon. Return accepted one review, Escape cancelled, and clicking Remove deleted one place. Down then selected Lake from the three remaining rows. Shift-F10 opened the context menu on Windows. SwiftUI left the list open for the same shortcut. The confirmation shadow profile differed by 3.2 levels out of 255. The Windows accessibility tree exposes the menu and its commands, isolates the alert or confirmation while it is open, and returns focus to the list after dismissal. [Windows row-action results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-actions/windows/light/results.json)

#### When the visible receipt catches up

During the Settings regression run, two concurrent software-rendered 2× Wayland fixtures exposed a stale frame in both appearances. After Return the accessibility tree already reported one review, while the screenshot still displayed zero. Isolated repeats of the full 16-step replay passed in light and dark. With the container limited to one CPU, the review receipt still showed zero in a capture completed 638 ms after the input driver returned. Without further input, the captures completed at 1,062 and 2,059 ms both showed one review. In a fresh one-CPU run the receipt was still stale at 795 ms and correct at 1,061 ms. These are capture completion times, so they bound the observation without measuring an exact presentation time. The first run showed the correct removal count in every sample. In the repeat, the removal count was stale at 635 ms and correct at 1,051 ms. Both runs showed the correct count after keyboard navigation. [One-CPU samples](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-actions/settling/one-cpu/light/settling-results.json) · [Repeat](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-actions/settling/one-cpu-repeat/light/settling-results.json) · [Isolated light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-actions/settling/unrestricted/light/settling-results.json) · [Isolated dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-actions/settling/unrestricted/dark/settling-results.json)

Run `./scripts/compare-linux --library --actions --settling` to collect the first, one-second and two-second captures without intervening input. Use `GLASS_LIBRARY_CPUS=unrestricted` for the control. The original row-action verifier still requires the first capture to show the new count. Dismissal latency under load remains open.

### Windows assistive controls

On Windows Server 2022 at 96 DPI, an external UI Automation client read field values, selected rows and button bounds from the library. Focus in all 13 navigation states matched the corresponding SwiftUI control. Find reached the edit field and Tab reached the tree. Opening a second window focused its field. Closing it returned to the first window’s filtered list. The three toolbar buttons matched SwiftUI’s enabled states throughout. Their accessible rectangles differed by up to 4 pt in horizontal origin, 12 pt in vertical origin, 9 pt in width and 24 pt in height.

| Assistive action | Observed result |
| --- | --- |
| Set the search to “p”, undo, then redo | The field and the visible list moved from one result to four and back to one. Selecting Pine through its selection pattern updated the detail. |
| Open Larch’s menu while Pine is selected | Windows exposed the menu and its two commands. Invoking Remove opened a confirmation naming Larch. Cancel preserved Pine and returned focus to Places. |
| Invoke Mark reviewed, then explicitly remove Larch | The rendered receipts advanced to one review and one deletion. Three rows remained. Down selected Lake with focus on the list. |

The Windows review alert reports a text control and the confirmation reports a pane. Both expose their title and action buttons. SwiftUI reports a sheet. The direct invocation of Next left Windows focus on that button when it became disabled at the last place. In the pointer replay focus stayed on the list. The [Windows field comparison](#windows-text-ranges) covers text selection separately. Offscreen rows and higher display scales remain open. [Assistive actions and native comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-accessibility/windows/light/results.json) · [Windows screenshots](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-accessibility/windows/light)

### Navigation and restoration

The [SwiftUI window](../reference/interaction/NavigationReference.swift) and [Rust scene](../crates/glassloom/examples/navigation/scene.rs) share a 620 × 400 pt content area and [17 steps](../reference/interaction/navigation.steps). Each window starts at Library. A drag ending outside the link cancels activation. Opening the album and its photo adds two values to the path. Back removes one. Home saves the reopened path in memory and clears it. Restore returns to the photo. These three buttons are host actions in both implementations.

The second tab contains a 176 pt sidebar. Selecting Favorites replaces the orange card with a purple one. Hiding the sidebar moves its center from x = 398 to x = 310 pt. Showing the sidebar restores the original position. Reselecting Folders leaves the state unchanged. Returning to Library shows the restored photo, and switching back to Folders keeps Favorites selected.

The 2× Mac ran macOS 27.2.1 with active light and dark windows and standard accessibility settings. Each Linux appearance used llvmpipe on X11 and Wayland at 1× and 2×. All ten Glassloom runs reproduced the 17 settled states and 12 change callbacks, including no action on the disabled Back button or final link. The [grader](../scripts/verify-navigation.py) checks the full path even while hidden. It also checks the card color and bounds, tab selection and contrast of the sidebar labels in the captured pixels.

| Measurement | [Mac](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/navigation/results.json) | [Linux light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/navigation/linux/light/results.json) | [Linux dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/navigation/linux/dark/results.json) |
| --- | ---: | ---: | ---: |
| Largest card edge difference | 0.5 pt | 0 pt | 0 pt |
| Largest heading ink difference | 1 pt | 5 pt | 5.5 pt |
| Largest tab fill sample difference | 1/255 | 1/255 | 1/255 |
| Detail movement on collapse | 88 pt | 88 pt | 88 pt |

Tab samples use small areas clear of text. They do not measure the rim or animation. Linux fonts still differ. The trace uses explicit column visibility and an in-memory path. Interactive back gestures, transition timing, automatic resizing, keyboard traversal and restoration after relaunch remain open.

With `GLASS_NAVIGATION_MOTION=1 ./scripts/compare-navigation`, both Mac fixtures request additional frames 20, 100, 200 and 350 ms after posting release for Open album, Back, Hide sidebar and Show sidebar. In all [32 paired samples](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/navigation/motion/motion.json), the card was already at its destination within 0.5 pt of SwiftUI. The log records request and return time. A screenshot can arrive after the requested instant. These sparse observations cannot rule out motion between samples or establish presentation latency.

#### Windows navigation and keyboard focus

On Windows Server 2022 at 96 DPI, the [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/navigation/windows/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/navigation/windows/dark/results.json) pointer runs matched all 17 SwiftUI destinations and all 12 callbacks. Releasing outside the link cancelled the push. Restoring the two-level path reopened Alpine lake. Hiding the sidebar moved Favorites 88 pt and reopening it restored the previous detail position. The largest card-edge difference was 1 pt and the largest heading-edge difference was 4 pt. Two flat strips above and below the navigation-link label differed from SwiftUI by up to 3 RGB levels in light appearance and 1.5 in dark appearance. These samples cover the resting face on a neutral background. The [first Windows replay](https://github.com/cloakyard/glassloom/actions/runs/48309190649) and the [repeat with tab container readback](https://github.com/cloakyard/glassloom/actions/runs/48310501829) produced identical PNGs at all 30 steps in each appearance before the focus fix.

A separate 13-step replay starts in a fresh window. With macOS Keyboard Navigation off, SwiftUI kept focus on the window and Space left the path unchanged. With it on, Space opened the album and transferred focus to View photo. A second push transferred focus to Back because End of album was disabled. At the root, the disabled Back button retained its ring. Selecting a different tab through the accessibility API preserved Favorites, and reselecting the current tab produced no callback.

The [original Windows frames](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/navigation/windows/before-focus/light/focus/rings-keyboard-on.json) show focus returning to the window on both pushes. Glassloom now schedules focus recovery when an activated navigation link leaves the page. The [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/navigation/windows/light/focus/rings-keyboard-on.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/navigation/windows/dark/focus/rings-keyboard-on.json) comparisons check all 13 focused targets and destinations against SwiftUI. All eight navigation callbacks matched in both appearances. Each of the seven visible focus rings was within 1.5 pt of the SwiftUI edges. Comparing all 30 Windows PNGs per appearance with the pre-fix capture found changes only in the two pushes that previously lost focus. A [second Windows run](https://github.com/cloakyard/glassloom/actions/runs/48313477675) reproduced all 60 corrected PNGs and both focus reports. The app exposes the button role, enabled state and selected tab on each route. Physical arrow-key tab traversal, system back gestures and restoration across launches remain open.

Run `./scripts/compare-navigation-focus` on Mac to replay the public accessibility actions with the current Keyboard Navigation setting. The optional `--keyboard-navigation` flag enables the system setting for both appearances and restores it on exit. The Windows workflow runs `ports/windows/navigation.py` with the same input. Regrade routes and tab selection with `scripts/verify-windows-navigation.py`. Compare the focus rings against the Keyboard Navigation on reference with `scripts/verify-navigation-focus.py light --require-match --check-recorded` and repeat for dark.

Run `./scripts/compare-navigation` on a 2× Mac. Run `./scripts/compare-linux --navigation` with `GLASS_APPEARANCE=light` and again with `GLASS_APPEARANCE=dark`. Use [the archived replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/scripts/check-preview) to regrade the archive.

### Settings forms

The [SwiftUI reference](../reference/interaction/FormReference.swift) and [Glassloom example](../crates/glassloom/examples/forms/scene.rs) put the same marker views in nested boxes, a horizontal group, a column form and a standalone pair. They also mount a Notifications panel with real text and a switch. The seven captures cover wide, compact, mirrored, sound on, sound off, sound on again and restoration. The reference ran on a 2× Mac in both active appearances with standard accessibility settings. Linux ran under X11 and Wayland at 1× and 2× using Mesa software Vulkan.

The 472 pt form starts at x = 24 pt. Its widest label is 96 pt, followed by an 8 pt gap. All three values start at x = 128 pt. In the compact case the host narrows to 256 pt and the longest label shortens to 68 pt. This moves all values to x = 100 pt. The two inputs change together, so this comparison does not establish automatic wrapping. The mirrored wide form shares a right edge at x = 392 pt. The standalone pair remains centered within its own frame.

The nested boxes have 5 pt content insets and 10 pt heading insets. On the separate sibling row, SwiftUI distributes a 4 pt horizontal padding modifier to each member of a Group. With a 6 pt parent gap the first two markers are 14 pt apart. The last grouped marker sits 10 pt from the unpadded sibling. Glassloom applies the modifier to each member and passes the resulting children directly to the parent.

| Largest measured difference from SwiftUI | [Mac](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/forms/results.json) | [Linux light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/forms/linux/light/results.json) | [Linux dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/forms/linux/dark/results.json) |
| --- | ---: | ---: | ---: |
| Marker and straight box edges | 0 pt | 0 pt | 0 pt |
| Nested fill channel levels | 1/255 | 1/255 | 0/255 |
| Text ink bounds | 1 pt | 12.5 pt | 13 pt |
| Switch position | 0 pt | 5 pt | 5 pt |
| Thumb travel difference | 0 pt | 0 pt | 0 pt |

The [grader](../scripts/verify-forms.py) locates the 14 colored rectangles by channel separation and row order. It checks the straight box edges on vertical and horizontal scanlines. These samples exclude corner curvature. Text bounds use a separate foreground threshold for each appearance. Font metrics affect the column width. The Linux switch moved 5 pt to the right even though the same geometry with fixed-size markers matched exactly.

Each window reproduced both switch changes and all 15 marker callbacks at [17 pointer locations](../reference/interaction/forms.points), including two gaps that produced no callback. The thumb moved 18 pt and returned. All ten GPUI windows restored both the settings pixels and the marker layout. The marker test compares SwiftUI tap targets with GPUI pointer-down targets. Press cancellation, accessible label associations, long labels and grouped form styling remain open.

Windows matched all 14 marker rectangles, the straight box edges and the 17 pointer locations in the light 96 DPI form. The switch sat 5 pt left of SwiftUI. The largest text ink edge difference was 9.5 pt. A Windows pointer move at the press coordinate had been treated as a drag, so clicking the on half of an enabled switch could leave it on. After the fix the same click turned it off and a second click restored it. Tab focused Play sounds and two Space presses toggled it twice. Dragging left and back right kept the previous bound value while held and committed once per release. UI Automation agreed with the painted state after each release. [Earlier Windows pointer callbacks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/forms/windows/before/results.json) · [Windows form frames and callbacks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/forms/windows/light/results.json)

In two earlier runs, the first Off frame after a click was 1 pt left and 1.5 pt right of the keyboard endpoint. The new replay takes a second capture after another second without input. On that run the initial and later captures both matched the keyboard endpoint, and click, keyboard and drag each traveled 18 pt. How often a click settles late remains open. On both drag directions, the held rim spanned 51 pt on Windows and 50.5 pt in the native Mac switch recordings. The white face returned to 32 pt after release on both. These widths measure the held and released poses. Windows recoil timing and physical touch still need recordings. [Earlier Off frames](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/forms/windows/first-click/results.json) · [Held and released widths](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/forms/windows/light/drag-width.json)

Run `./scripts/compare-forms` on Mac and `./scripts/compare-linux --forms` with `GLASS_APPEARANCE=light` and `GLASS_APPEARANCE=dark`. Regrade the saved results with [the archived replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/scripts/check-preview).

### Grouped settings

The [Preferences example](../crates/glassloom/examples/preferences/scene.rs) uses two sections, a switch, a stepper, a segmented picker and a stepped slider. The [SwiftUI reference](../reference/interaction/GroupedFormReference.swift) uses the grouped form style. We measured the six colored rectangles in the content area, excluding the Mac title bar. Both Mac windows were active at 1× in light mode with Reduce Transparency enabled.

The first Glassloom layout placed content 18 pt too close to the outer edges. The revised form uses a 20 pt outer inset and a 10 pt inner inset. At 500 pt all six marker rectangles matched SwiftUI in both directions on Mac, Windows at 96 DPI and software X11 and Wayland at 1× and 2×. The markers test layout independently of font metrics and control styles.

| At 274 pt | SwiftUI | Glassloom |
| --- | ---: | ---: |
| Visible width of second fixed label | 118 pt | 186 pt |
| Top of its value | 165 pt | 189 pt |
| Top of the next section's value | 311 pt | 335 pt |

Glassloom preserves the full fixed label and places the value below it with an 8 pt gap. The next section starts 24 pt lower. For an inline switch the text wraps beside the control. The Glassloom switch is 54 × 24 pt and the grouped SwiftUI switch is 36 × 16 pt. They can wrap the same text at different words.

The [61-step recording](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/preferences/README.md) checks keyboard edits, pointer changes, material restoration and mirrored layout. The Linux accessibility tree retained control names, values and focus during reflow. Tab moved the focus ring from switch to stepper on Windows and Linux. Shift-Tab brought it back. On the hosted Mac those three frames were identical. The SwiftUI comparisons cover layout only.

In a 500 × 192 pt pane the second marker label moved from y = 165 pt to y = 78 pt. At both scroll limits the visible label and value bounds matched SwiftUI on all six configurations. We measured intermediate positions separately because the first wheel step moved 60 pt on Mac and 48 pt on Windows and Linux.

With the switch focused, Page Down revealed Sound without moving focus. Page Up returned to the top. With the slider focused, Page Up instead increased its value from 50% to 100%. The slider stayed visible as the width fell from 500 to 274 pt, the text grew from 13 to 17 pt and the height dropped from 192 to 108 pt. After mirroring the form and applying the Thin material, two clicks on the scrolled switch changed and restored its value.

#### Keyboard and assistive focus in Preferences

In a [separate 28-step replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/preferences-focus/README.md), the Mac runner enabled Keyboard Navigation and restored it on exit. An external client first found a mismatch. The switch reported focus while the application reported the Preferences window. GPUI now asks its visible control peers for the focused element while keeping the view as first responder for keyboard input.

Mac accessibility, Windows UI Automation and Linux AT-SPI agreed on all 16 moves. Tab and Shift-Tab wrapped between the switch and slider. Assistive clients then focused both controls directly and set the slider to 0.8. Making the pane shorter, narrower and mirrored preserved focus. Mac and Linux reported exactly one focus gain per move and none during reflow. Windows exposed the focused control inside the pane even at 108 pt high.

| Action | Earlier Orca output on X11 | Current output on X11 |
| --- | --- | --- |
| Tab to the sound picker | Notification sound | Bell selected radio button |
| Right | No announcement | Drop not selected radio button |
| Space | Key echo only | selected |
| Raise the volume by one step | 0.6000000000000001 | 0.6 |

The table omits key echoes and repeated group names. At 1× and 2×, Wayland also exposed the radio cursor separately from selection and read the shorter decimal. On Space, AT-SPI reported Bell unchecked and Drop checked. Orca was silent until later navigation and read “Drop selected radio button” on return. The reader used a separate X display for its keymap. Check immediate feedback on a physical Wayland session. These are Orca debug utterances. VoiceOver, Narrator and audible output still need checking.

#### Unavailable choices and interrupted edits

In the [42-step Preferences replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/preferences-availability/README.md), the same controls stayed mounted while individual options and whole rows became unavailable. The [Mac AX observer](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/preferences-availability/mac/results.json), [Windows UI Automation at 96 DPI](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/preferences-availability/windows/results.json) and Linux AT-SPI on X11 and Wayland at 1× and 2× agreed on all 30 focus moves and both selection changes. Escape cancelled an arrow preview and a held press. Disabling the selected sound left its dimmed face visible while the ring moved to an available sound.

Blurring a control before finding its successor produced an extra AT-SPI focus gain on the window on all four runs. Orca also announced “Preferences frame” twice on X11 at 1×. Glassloom now uses the previous tab order to focus the next control during rendering, then checks after layout that the destination still exists. Locking both notification controls moved directly to the selected sound. The [recorded observations](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/preferences-availability/linux/results.json) distinguish keyboard focus, committed selection and Orca feedback.

### Stack spacing and layer order

The [SwiftUI reference](../reference/interaction/StackReference.swift) and [Rust scene](../crates/glassloom/examples/stacks/scene.rs) display the same 520 × 352 pt layout. We recorded a wide row, a narrow mirrored row and the restored wide layout in each appearance. The second row changes from bottom to top alignment and the column from trailing to leading. The [grader](../scripts/verify-stacks.py) measures 14 colored tile bounds and visible areas, three one-point dividers and two flexible spaces in every frame. It excludes the window controls and the Mac window’s extra bottom border.

| Window | Maximum tile edge error | Maximum divider center error |
| --- | ---: | ---: |
| [macOS Metal at 2×](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/stacks/results.json) | 0 pt | 0 pt |
| [X11 and Wayland at 2×](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/stacks/linux/light/results.json) | 0 pt | 0 pt |
| [X11 and Wayland at 1×](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/stacks/linux/dark/results.json) | 0.5 pt | 0.5 pt |

The two spaces measured 92 pt each in a 320 pt row. At 172 pt they shrank to their 12 and 24 pt minimums and reversed order. Centering a one-point divider can place an edge between pixels at 1×. Across both appearances and all ten GPUI windows the maximum difference in divider contrast relative to its local background was 1.33 levels on a 0–255 scale. Every GPUI window restored the measured region exactly.

The lower stack places a rule over Regular glass and clips a cross to 80 × 72 pt. Five pointer presses at the same coordinates selected green, blue, red, no tile and green again. Each GPUI host recorded mouse-down callbacks and SwiftUI recorded completed taps. The hit sequence verifies the targets, with no inference about cancellation or action timing. The explicit SwiftUI content shape matches the clip.

On Windows Server 2022 at 96 DPI, both appearances reproduced the areas of all 14 visible tiles. The wide row left 92 pt for each spacer and the compact mirrored row left 24 and 12 pt. Tile edges and divider centers differed from SwiftUI by at most 0.5 pt. The three rules were one point thick. Divider contrast differed by at most one sRGB level in light appearance and matched in dark. All five pointer targets matched, including the click outside the clip. Restoring the wide arrangement reproduced every pixel in the measured area. [Light Windows stacks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/stacks/windows/light/results.json) · [Dark Windows stacks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/stacks/windows/dark/results.json)

Linux used llvmpipe. These samples leave automatic direction changes, baseline layout, conflicting priorities, unbounded sizing, assistive navigation, other materials, hardware Vulkan and Windows open.

### Adaptive layout and coordinates

The [SwiftUI reference](../reference/interaction/AdaptiveReference.swift) and the [GPUI scene](../crates/glassloom/examples/adaptive/scene.rs) use the same [eight proposals](../reference/interaction/adaptive.steps) in a 584 × 364 pt window. The first tile measures 240 × 52 pt, the second 144 × 32 pt and the last 72 × 20 pt. For the width test, the slot is always 40 pt tall. For the height test, it is always 96 pt wide. Each accepts overflow on the untested axis.

| Proposed size | Width only | Height only | Both axes |
| --- | --- | --- | --- |
| 264 × 64, start and return | Large | Large | Large |
| 240 × 52 | Large | Large | Large |
| 239 × 52 | Medium | Large | Medium |
| 240 × 51 | Large | Medium | Medium |
| 144 × 32 | Medium | Medium | Medium |
| 143 × 31 | Small | Small | Small |
| 60 × 16 | Small | Small | Small |

Three probes hit the tile centers. A fourth sits 104 pt to the right of the first center, inside only the widest choice. SwiftUI recorded 28 taps from 32 attempts. GPUI delivered the same ordered targets on mouse down. The four misses check that rejected children leave no stale target at that location. Release cancellation and focus transfer need their own tests.

A second panel moves inside a stage at (32, 208). The green bar takes half the local width. The red and blue widths encode horizontal distance from the stage and window origins. Vertical offsets also affect where those bars start. A line near the bottom uses the reciprocal display scale. The [grader](../scripts/verify-adaptive.py) checks solid areas, coordinates, a one-device-pixel line and restoration after the last resize.

On Linux at 1×, rounding both the parent and a centered offset toward zero initially moved odd proposals one pixel left or up. Snapping the final absolute origin fixed the shift. All measured positions matched SwiftUI in the [Mac captures](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive/results.json) and on X11 and Wayland at 1× and 2× in [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive/linux/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive/linux/dark/results.json) appearances. The Linux runs use software Vulkan. These results cover fixed alternatives and translated rectangles. The [Windows replay](#windows-layout-and-range-controls) also covers these proposals at 96 DPI. Flexible content, safe areas, transforms, accessibility, motion, hardware Linux and fractional Windows scaling remain open.

Run `./scripts/compare-adaptive` on a 2× Mac and `./scripts/compare-linux --adaptive` with `GLASS_APPEARANCE=light` and `dark`. Use [the archived replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/scripts/check-preview) to regrade the saved captures.

### Anchored popovers and live color

The [SwiftUI reference](../reference/interaction/PalettePopover.swift) records an 88 × 36 pt button slot and a 264 × 216 pt popover in a 760 × 540 pt window. With the anchor centered at (380, 90), AppKit placed the content at (248, 121). The 13 pt gap persisted on the other three sides. Moving the button 90 pt right moved the panel by the same amount. Both Mac recordings used macOS 26.7.3 at 1× with Reduce Transparency enabled.

The [Glassloom example](../crates/glassloom/examples/palette/scene.rs) adds a strength control inside the panel. It uses a shorter swatch to make room. We measure the swatch edges in the image, account for the different insets and check that it follows the expected content origin. The fallback cases exercise a bottom-edge flip and an 8 pt left inset. The anchor can disappear while open. All eight Linux traces moved focus to Tint in that case, and restored Details after Escape or an outside press with the trigger still visible.

SwiftUI’s ColorPicker opened the system color panel. Changing its sRGB value updated the bound sample. Glassloom’s editor stays in the window. At RGBA (255, 126, 146, 128), all fourteen previews had the same median bytes over white (255, 190, 200) and black (128, 63, 73). Individual pixels varied by up to one code value. The Glassloom sequence then tested Escape, Done, Cancel, a press over Reset, a separate Reset click and an RGB-only editor. Linux also reported slider values and focus across both ends of the Tab order.

The [recordings and verifier](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/palette/README.md) cover 480 Glassloom states and 18 SwiftUI host states. They leave the arrow material, motion, cross-window dismissal, screen-reader speech, wider gamuts and normal-transparency rendering open.

### Pinned bars and inspector resizing

The [SwiftUI palette](../reference/interaction/ScrollBars.swift) and the [Glassloom example](../crates/glassloom/examples/scroll_bars/scene.rs) each contain 48 rows of 40 pt. Two bars reserve 56 and 44 pt in a 400 pt viewport. At the start, the first row begins at 56 pt. A centered jump puts Sample 17 at 186–226 pt. At the end, the last row ends at 356 pt. The [recordings](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-bars/README.md) pair the native geometry callbacks with pixels from both appearances.

A divider grab used to select the covered row on Mac, Windows and 1.5× X11. Painting the seven-point hit area after both panes keeps the selection on Sample 17 as the inspector grows from 200 to 240 pt. The mirrored drag narrows the left pane from 280 to 228 pt. The Linux recordings also check the accessible separator against its painted position and follow focus from Details to Done and back.

The macOS 26.7.3 reference had Reduce Transparency and Reduce Motion enabled. In both appearances the soft, hard and hidden backgrounds looked identical over the sampled rows. Glassloom now suppresses the automatic edge background under that setting. The Linux and Windows recordings exercise the regular treatments. Comparing their blur and fade profiles with SwiftUI still requires a Mac with transparency enabled.

Run `./scripts/compare-scroll-bars-linux` for fresh X11 and Wayland recordings. Run `python3 scripts/verify-scroll-bars.py` to repeat the measurements from the saved frames.

#### Web scroll indicator clearance

On December 31 we flashed the scroll indicators of a 300 × 96 pt SwiftUI scroll view with 300 × 600 pt content, without a pointer. On macOS 27.3.1 (26C91), the overlay scroller was 17 pt wide and the resting thumb was 6 pt wide, inset 3 pt. The iPhone 17 and iPad A16 simulators on 27.3 (24C64) showed 3 pt thumbs inset 3 pt. These are observations for this layout. Glassloom reserves 14 CSS px for desktop expansion or 8 for a coarse pointer. Browser settings control native scrollbar rendering.

Run `node site/scripts/test-scroll-clearance.mjs <module>` and `node site/scripts/test-lazy-scroll.mjs <module>` with the versioned module directory. On Chromium 161, Firefox 162 and WebKit 27.2, `glassloom-371898b94e60f4b1` passed 576 first and last target checks across 12 layouts, two directions, pointer profiles and text sizes. The previous build met the new clearance threshold in 36 cases. A shortfall measures available space, not a count of visible collisions. All 140 collection cases passed. With a forced classic scrollbar in Chromium, filtering to eight items restored both columns and reduced the scroll extent from 408 to 200 px. Fixed tracks retain their specified dimensions.

With the [archived inputs](integration.md#recheck-the-archived-comparisons) and built site, run `SITE_URL=http://localhost:4321 node site/scripts/test-scroll-parity.mjs target/scroll/results.json` in a fresh run directory. Across both appearances the three browsers passed 186 rendered states and 72 keyboard steps. The first, centered and last row boundaries matched the saved SwiftUI positions exactly. This replay uses WebGPU for light Chromium and opaque fallback elsewhere. Firefox and WebKit headless checks measured layout without visible native thumb pixels.

For simulator touch and software keyboard input run `scripts/check-webkit-table-scroll <package> <out>/table` and `scripts/check-webkit-lazy-grid <package> <out>/grid`. Both simulators left 10 pt between the row grip and the 17 pt indicator hit area during stationary and edge drops. All 12 edits kept both fields visible and left 8 pt after the last lane in vertical and horizontal grids. Physical touch and trackpad timing remain open.

**Timing during touch replay.** Two busy Chromium runs took 170.5 and 171.5 ms to cross 10 px. Waiting for each browser acknowledgement could delay the next move. `node site/scripts/test-touch-scroll.mjs --load <package>` schedules moves independently, applies 4× CPU throttling and stalls the first move for 100 ms.

On macOS 27.3.1 with Chromium 161 and CDP touch input, the extracted 0.3.0 package (`glassloom-61f3d92c4bac9481`) passed all 20 loaded cases. Short vertical gestures crossed 10 px at 117.0–129.6 ms (`panMs`) and reached the controls at 237–244 ms (`handledMs`). The 150 ms hold threshold stayed unchanged. The switch, picker and both slider rails allowed 133–137 px of scrolling without activation. The thumb retained its grip and all raised faces settled. The ordinary 20 cases, 16 `--origins` and 16 `--distance` trials passed. Physical touch and frame pacing under device load remain open.

For `glassloom-7e11bc7863c76c22`, run the same command with and without `--load` for each of the three studies. Save stdout as `tracking.json`, `origins.json` (add `--origins`) and `distance.json` (add `--distance`) in a separate directory for each load. Restore the archived iPhone 17 and iPad A16 SwiftUI 27.3 scroll studies and run `python3 scripts/verify-scroll-parity.py --touch-only --web DIR`. Mixed load conditions fail. Both completed runs matched all 176 outcomes with a maximum travel difference of 6 pt. One loaded distance attempt crossed 10 px at 164.3 ms and was rejected. The isolated repeat passed the same 150 ms limit. On 15 short loaded moves, crossings took 115–138.3 ms and handlers ran at 207–245 ms.

One Firefox run flagged a tab jump during a synthetic burst, then passed unchanged. [The consumer test](../site/scripts/test-editor-consumer.mjs) now checks the lens at contact and fixes pointer timestamps for 30 px of travel. The previous and current packages gave the same displacements of 18, 15.30 and 9.53 px over 0, 8 and 16 ms in all three browsers. These check the spring response against earlier behavior. They do not measure hardware latency.

### Resizable split views

The [SwiftUI reference](../reference/interaction/SplitReference.swift) uses an HSplitView measuring 400 × 88 pt and a VSplitView measuring 400 × 208 pt. The [same pane layout](../crates/glassloom/examples/splits/scene.rs) runs through the public GlassSplitView. Both axes start with equal panes around a 1 pt divider. That leaves 199.5 pt for each column and 103.5 pt for each row.

The [15 pointer states](../reference/interaction/splits.steps) include a miss 6 pt from each divider and a successful drag starting 2 pt off center. A 30 pt horizontal movement increased the left pane by 30 pt. An 18 pt vertical movement increased the top pane by 18 pt. Reversing each drag restored the initial widths and heights. Dragging past each boundary left 88 pt on the left, 112 pt on the right, 48 pt at the top or 64 pt at the bottom. After grabbing the edge of a clamped divider and returning to the center coordinate, SwiftUI kept the half-point grab offset. The leading panes finished at 200 and 104 pt.

| Largest divider position difference | Columns | Rows |
| --- | ---: | ---: |
| [Mac at 2×](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/splits/results.json) | 0 pt | 0 pt |
| X11 and Wayland at 2×, [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/splits/linux/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/splits/linux/dark/results.json) | 0 pt | 0 pt |
| X11 and Wayland at 1×, both appearances | 0.5 pt | 0.5 pt |

On [macOS 26.7.3](https://github.com/cloakyard/glassloom/actions/runs/50077964395), a separate Accessibility client operated the public examples. In the [nested layout](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/splits/macos/accessibility/splits.json), setting the outer width to 201 pt left focus on the row divider. Mirroring placed the leading pane on the right. An accessibility increment grew it to 209 pt and Left Arrow grew it to 217 pt. The inner divider moved with its parent and still accepted Down Arrow.

The [inspector](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/splits/macos/accessibility/scroll_bars.json) narrowed from 280 to 199 pt in a 360 pt window. Restoring the window to 720 pt recovered the 280 pt preference. Escape returned focus to Details. Reopening restored the saved 219 pt width and focused Done. Across 40 observations the client checked focus and value notifications, both axes and the seven-point grip positions to within half a point. Screen reader speech requires a separate run.

The same client drove [Waypoints](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/splits/macos/accessibility/waypoints.json) through 21 more states. It pressed Highlands and Juniper pass in compact mode, then observed focus on Pages for Juniper pass. The button kept focus through expansion to a pair of columns. Focusing and adjusting the divider, then narrowing to one column, returned focus to the same button. Run `scripts/compare-split-access` on a Mac with Accessibility access. Use `python3 scripts/compare-split-access --check-recorded` on any platform to check the saved observations.

The [Wayland](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/splits/linux/wayland-touch.json) and [X11](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/splits/linux/x11-touch.json) contact replays include a nested, mirrored split. Changing direction during a 248 pt preview restored the committed 208 pt width. A fresh leftward drag grew the leading pane on the right to 240 pt. Right reduced it to 232 pt. Changing the trailing minimum temporarily constrained the pane to 231 pt. Restoring the previous limit recovered the 232 pt preference. Moving the container during a subsequent drag also discarded the preview. The app received six committed sizes across all 67 steps in each run.

The [grader](../scripts/verify-splits.py) measures each pane boundary and checks that the rule is continuous and one point thick. It excludes the Mac window buttons from the solid panel check. The 252 images include 180 shared pointer frames and 72 additional Linux frames. Linux used llvmpipe. Across all eight Linux runs, AT-SPI exposed two named separators with distinct limits. Up changed the row height by 8 pt, Right left that height alone, Home and End reached the limits, and Tab moved focus to the column divider. Two AT-SPI value changes resized the left pane to 156 pt and the top pane to 120 pt. Both changes appeared in the captured pixels.

Run `./scripts/compare-splits` on a 2× Mac and `./scripts/compare-linux --splits` with `GLASS_APPEARANCE=light` and `dark`. These image comparisons measure settled positions. Keyboard parity with SwiftUI, spoken output and higher Windows display scales remain open.

#### Pane preferences across six launches

Each [X11](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/splits/x11-panes.json) scale (1, 1.25, 1.5 and 2) and [Wayland](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/splits/wayland-panes.json) scale (1 and 2) used a fresh directory. Three launches of the nested example committed a width and height, restored them in a constrained window and switched back to automatic sizes. Three launches of the palette checked the inspector independently in the same directory. The grader compared the saved files with the actual resize callbacks, checked AT-SPI ranges and focus, and measured 372 divider centers across 300 states. The largest error was one physical pixel.

In the mirrored inspector a drag previewed 236 pt. Shrinking to 320 pt removed the divider and focused Done. Releasing and widening the window recovered 200 pt. A second narrow presentation followed by Escape returned focus to Details after the main view reappeared.

The [Windows replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/splits/windows-panes.json) used simulated Win32 contacts, keyboard input and UI Automation at 96 DPI. The [six launches](https://github.com/cloakyard/glassloom/actions/runs/50108050250) checked 50 states and 62 divider centers. The largest error was half a pixel. With a contact still down, a 320 pt window gave the inspector the full region. Release and expansion restored the saved width. Dismissing in compact mode returned focus to Details.

The [macOS Accessibility replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/splits/macos/accessibility/panes.json) checked 34 states in six fresh processes on [macOS 26](https://github.com/cloakyard/glassloom/actions/runs/50108050338). A client set the library width to 226 pt and preview height to 271.5 pt, relaunched the app and restored equal sharing. In the inspector, a 224 pt preference contracted to 165 pt at a window width of 326 pt. At 320 pt the divider disappeared and Done gained focus. Escape focused Details, and reopening and expanding restored 224 pt. This run checked accessible values, notifications and focus. It did not measure display pixels or speech.

For 48 scripted movements, the time from moving the pointer to reading back the first image with the final geometry had a median of 188 ms on X11 and 153 ms on Wayland. The slowest took 1,235 ms. These intervals include input dispatch, software rendering and screenshot capture. They cannot establish physical display latency or frame pacing. The recorder waits for two matching samples and keeps early observations.

With the Linux study tools installed, set `run` to a fresh output directory. Run the following from the repository root. Omit the recording arguments to grade existing captures offline.

```sh
cargo build --locked --manifest-path ports/linux/Cargo.toml --example splits --example scroll_bars --example fixture_pointer
bin=ports/linux/target/debug/examples
for backend in x11 wayland
do
  python3 scripts/record-pane-layout.py "$run/$backend" --record "$backend" --examples "$bin"
  python3 scripts/record-pane-layout.py "$run/$backend"
done
```

#### Divider motion and spoken sizes

The [X11](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/splits/x11-motion.json) and [Wayland](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/splits/wayland-motion.json) runs used isolated software-rendered desktops at 1× and 2×. Each grab grew the library, preview or inspector by 72 pt and reversed to finish 24 pt above the starting size. One screenshot followed each of 15 input moves. Later moves proceeded even when a screenshot still showed an earlier position.

All 12 traces showed a reversal before release. The 180 moving frames contained 300 measured divider centers. The grader checked them against positions already requested in the same stroke, allowing coalesced moves while preserving input order. Each trace showed 8 to 10 distinct offsets. The largest error relative to a matched position was half a physical pixel. That measures geometry. Some captures lagged several moves behind the pointer. Readback overhead affects the input cadence, so these results cannot establish hardware frame rates or input latency.

Across 108 settled states the grader checked 144 centers and compared focused elements, numeric ranges, callbacks and saved sizes. Orca 48.1 generated the expected target names in 32 focus checks. Each of 20 commits produced one correct numeric announcement. The other 88 actions produced no numeric announcements. Orca also generated 178 bare splitter role utterances across the runs, including repeats during movement. The focused separator exposes its changing value to AT-SPI throughout the drag. Preserve that interface when investigating repeated speech.

With the same binaries as above and Orca on the search path, run the following in a fresh directory. Each recording creates private graphical sessions and stores generated speech text. No audio is recorded. Set `GLASS_PANE_ORCA` to select a different reader executable.

```sh
for backend in x11 wayland
do
  python3 scripts/record-pane-layout.py "$run/$backend-motion" --interaction --record "$backend" --examples "$bin"
  python3 scripts/record-pane-layout.py "$run/$backend-motion" --interaction
done
```

On the [Web inspector](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/inspector-access.json), Chromium, Firefox and WebKitGTK exposed 208, 164 and 172 px through the focused separator. Orca announced each size once in Chromium and Firefox. It generated the splitter orientation without the number in WebKitGTK. All three announced Done on compact presentation and Details on dismissal.

#### Editing an exact pane size

The inspector replay also checks an explicit way to hear and change the current size. Enter on the divider selects the number in the labelled width field. Orca 48.1 generated 172 on selection, 173 after Up and 172 after Down in each engine. Escape returned focus to Resize inspector. At each step the grader also compared the field, the accessible separator value and the visible width. This measures generated speech under Xvfb. VoiceOver, Narrator and physical touch devices still need separate runs.

The Chromium event trace showed why some automatic announcements disappeared after adding the number field. Orca discarded a second text insertion within 100 ms from the same application, including a status bar update. A separate generic section with explicit polite live semantics takes Orca’s live region path. It delivered 208, 164 and 172 px in Chromium and Firefox. The field handles its own numeric feedback while focused. WebKitGTK still gives orientation alone when adjusting the separator directly.

### Desktop glass button

The SwiftUI reference uses a `Button("Soundings")` with `.buttonStyle(.glass)` and `.controlSize(.large)`. A GPUI window draws the same label over the same backdrop. Both received the same down, move, up and keyboard events on macOS 27.2.1 (26B131), M2 Max at 2×, with standard contrast, motion and transparency. An independent accessibility client queried and operated the button in each app. [SwiftUI fixture](../reference/interaction/ButtonReference.swift) · [Shared input replay](../reference/interaction/ButtonReplay.swift) · [Apple’s glass button style](https://developer.apple.com/documentation/swiftui/glassbuttonstyle)

| Measurement across the sampled pointer phases | Aqua | Dark Aqua |
| --- | ---: | ---: |
| SwiftUI width on the scanline 8 pt above center | 87 pt | 87 pt |
| Largest width difference between GPUI and SwiftUI | 0 pt | 0 pt |
| Pressed face brightness change, both implementations | About −20/255 per RGB channel | About +20/255 per RGB channel |
| Largest mean channel error between median face colors, both backdrops | 5.33/255 | 1.83/255 |

Both faces returned to resting brightness when the pointer crossed outside, resumed the pressed brightness on re-entry and fired once on release inside. A second release outside canceled. The plum backdrop tests the face away from its teal calibration scene. Its pressed-face error was 5.33/255 in Aqua and 1.67/255 in Dark Aqua. The face metric samples two patches clear of the text. We measured the [focus ring separately](#glass-button-sizes). The face metric excludes glyphs and motion between samples. [Aqua sequence](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/light.png) · [Dark Aqua sequence](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/dark.png) · [Measured phases and action counts](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/results.json)

With Keyboard Navigation on and the ordinary button focused, SwiftUI and GPUI each fired on Space key-down and the repeated key-down. Key-up and Return added no action. An external client found an `AXButton` named “Soundings”, requested focus, invoked `AXPress`, read its disabled state and confirmed its removal. Both buttons suppressed disabled pointer and accessibility presses. When the fixture disabled the already-focused SwiftUI button, Space still fired once on this OS build. GPUI deliberately suppresses that disabled keyboard action as well. VoiceOver announcement order and physical assistive devices remain open checks. [SwiftUI event record](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/light/swiftui/input.json) · [GPUI event record](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/light/gpui/input.json) · [AppKit accessible buttons](https://developer.apple.com/documentation/appkit/nsaccessibilitybutton)

The earlier one-button recording also shows a difference in initial focus. With Keyboard Navigation on, SwiftUI showed a ring as soon as its one-button window opened. GPUI first showed its ring after interaction. The [corner study](#button-corners-and-drag-tracking) below changed pointer focus behavior and used Keyboard Navigation off. With Keyboard Navigation off, the SwiftUI fixture reported no keyboard focus after the explicit focus request. GPUI honored the host's focus handle and continued to accept Space. Both still accepted the external accessibility press. [SwiftUI with navigation off](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/keyboard-navigation-off/swiftui.json) · [GPUI with navigation off](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/keyboard-navigation-off/gpui.json)

The same Rust example also ran in X11/Openbox and Wayland/Sway windows on Linux ARM64 with Mesa software Vulkan. An AT-SPI client found the push button by role and name, invoked its click action and read the action count change from zero to one in each window. The size study below adds Tab and Space coverage. Screen-reader navigation and hardware rendering still need independent checks. [X11 and Wayland action receipts](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/linux-atspi.json) · [AT-SPI verifier](../ports/linux/verify-button.py)

### Links and labels

We paired SwiftUI `Link` and three `Label` styles with Glassloom on macOS 27.2.1 at 2×. Each window used the same 13 pt type, 14 pt orange circle and neutral background. Both apps intercepted URL opens. The first destination adds one to a counter and its replacement adds 100 only when the query and fragment survive. Each of the 20 steps has an expected count and focus state.

- [Keyboard Navigation off](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/links/results.json) kept the link unfocused. Dragging outside cancelled activation. Dragging back in and releasing opened the link once. Clicking just beyond the text or on a label did nothing.
- [Keyboard Navigation on](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/links/navigation/results.json) allowed focus. Space opened the destination once and Return did nothing. Disabling the focused link removed its ring and blocked the pointer, Space and AXPress. After enabling it with the same ID, AXPress and a click both used the new destination.
- The strongest sampled text strokes matched SwiftUI at rest and while held in both appearances. Disabled ink differed by at most two levels per sRGB channel. Label and focus bounds differed by at most 0.5 pt. The two apps exposed the link as AXLink with its URL. SwiftUI gave the custom icon-only circle the name Favorites and role AXUnknown. Glassloom uses named static text for that circle. Spoken output remains unverified.

On [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/links/linux/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/links/linux/dark/results.json) software Vulkan windows, X11 and Wayland passed 18 steps at 1× and 2×. AT-SPI exposed one link with its URL as the description and three named labels. The disabled link lost its click action. The largest label edge difference was 3.5 pt and the focus ring differed by up to 3 pt. Wayland link ink at the first sample after 170 ms matched the sample 450 ms later for held and disabled states. This does not establish first-frame latency or resolve earlier misses on other controls.

The Windows replay uses the same 360 × 340 pt fixture at 96 DPI. UI Automation originally exposed Field notes as a Hyperlink with no URL value. Glassloom now publishes the destination as a read-only value and keeps the same accessible identity when the host changes the URL. With a retained Invoke pattern, the disabled link rejected activation with `UIA_E_ELEMENTNOTENABLED`. After re-enabling, the same pattern opened the new destination with its query and fragment intact. Windows exposed Bookmarks, Downloads and Favorites as named Text controls in both appearances. [Original Windows snapshots](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/links/windows/before) · [Microsoft’s hyperlink control patterns](https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-supporthyperlinkcontroltype)

The Windows client has its own automatic-focus setting. With it off, all 20 action counts, focus states and visible rings agreed with the SwiftUI Keyboard Navigation recording in each appearance. The initial address opened three times and its replacement twice. With automatic focus restored to its default, a further Invoke opened the replacement address and moved focus to Field notes. Label ink edges differed by at most 2.5 pt and focus ring edges by 2 pt. At 96 DPI the largest measured ink color difference across resting, held and disabled text was two sRGB levels per channel. [Light Windows measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/links/windows/light/results.json) · [Dark Windows measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/links/windows/dark/results.json) · [UI Automation client focus behavior](https://learn.microsoft.com/en-us/windows/win32/api/uiautomationclient/nf-uiautomationclient-iuiautomation2-put_autosetfocus)

Run `./scripts/compare-button --links` on a standard 2× Mac. The optional `--keyboard-navigation` flag temporarily changes a system setting and restores it on exit. Run `GLASS_APPEARANCE=light ./scripts/compare-linux --button-links target/links-light` and repeat with `dark` and a fresh directory. Use `ports/windows/links.py` on the button_sizes example for the Windows replay and `scripts/verify-windows-links.py` to compare it with the focused native recordings. Other accents, display scales, bidirectional layouts and spoken screen-reader announcements remain open.

### Button variants

The four Large buttons share one window. Browse uses SwiftUI’s bordered style and Details uses plain. Remove is a destructive action with glass. Save uses glass with the default keyboard shortcut. Each button increments a separate bit weight so an activation can be attributed to the exact control at each checkpoint. No files are removed.

The [Mac comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/variants/results.json) recorded 41 checkpoints per appearance with Keyboard Navigation off on macOS 27.2.1. The [focused replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/variants/navigation/results.json) recorded 53 with it on. SwiftUI and GPUI matched every action count. Return worked before a pointer click, Shift-Return fired once and a repeated key-down fired again. Space followed focus while Return kept activating Save. Disabling the group blocked the shortcut, pointer presses and external AXPress. Re-enabling on plum restored the shortcut. Focus bounds differed by at most half a point in width. All four heights matched.

The borderless label rejected probes 26 pt to the right and 11 pt above center and accepted one 18 pt to the right. Browse rejected the outer corner and accepted the inset point. On press, Browse changed its translucent fill and Details softened its ink. For these two controls the largest mean absolute channel errors across both appearances were 1.67 for the face and 2.33 for label strokes on a 0–255 scale. Measurements compare an upper strip and dense strokes in the left half after conversion to sRGB. They do not grade glyph alignment or animation.

In this window SwiftUI gave Remove and Save the ordinary glass treatment and exposed both as buttons with AXPress. Glassloom uses an ordinary action for Remove. The host defines its consequences. Destructive styling in menus, confirmation dialogs and other contexts remains unverified.

[Light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/variants/linux/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/variants/linux/dark/results.json) X11 and Wayland sessions use software Vulkan at 1× and 2×. Each replay follows 47 checkpoints, including real Tab traversal, activation through AT-SPI and disabled click availability. The Linux font produces wider labels. The Linux run omits Mac-specific hit probes and synthetic Return repeat.

On the first light Wayland run the accessibility tree already reported disabled while both scales still displayed the enabled frame. The 2× first press also showed the previous face. The [first captures](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/variants/first) preserve those misses. The replay now saves both the early image and another after a 450 ms wait for these two transitions. The report scores the later image and records early differences separately. Settled agreement does not establish reliable first-frame delivery.

### Prominent glass button

The fixture uses SwiftUI’s `.buttonStyle(.glassProminent)` and Glassloom’s `.prominent(true)` on the same Large action. The [2× Mac replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/prominent/results.json) on macOS 27.2.1 records 21 checkpoints in each appearance. The visible outline stayed at 93 × 29 pt in light mode and 93 × 28 pt in dark mode through the inside drag, exit, re-entry and release. The button did not stretch in these captures. A held press changed green by −20 levels in light mode and +21 in dark mode in both renderers. Sliding out restored the resting shade. Sliding back in restored the held shade. Release inside and AXPress each fired once.

The [focused replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/prominent/navigation/results.json) shows Space firing on key-down and repeat, with no extra action on key-up or Return. The focus ring remained visible when disabled. SwiftUI still accepted one Space after disablement in both appearances. Glassloom blocked it. With Keyboard Navigation off the programmatic GPUI focus request still succeeded while the SwiftUI button stayed unfocused.

The [size grid](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/prominent/sizes/results.json) pairs Route and Soundings at five sizes. All ten stops received focus and activated in order. Mean focus ring intersection over union was 0.948 in both appearances. On a 0–255 scale the mean absolute channel error in the teal rim band was 14.02 in light mode and 9.93 in dark mode. On plum it was 14.14 and 10.32. The rim metric uses the existing size study’s capture color space.

For the [four backdrops](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/prominent/tones/results.json) we converted embedded display profiles to sRGB and compared small patches inside each left cap. Across the 40 enabled samples per appearance, mean absolute channel error averaged 8.42 in light mode and 2.52 in dark mode. The brightest backdrop exposes a remaining mismatch. SwiftUI’s blue adapts more strongly than our translucent overlay. These are settled samples of the default blue accent. Other accents, moving backgrounds, inactive windows and reduced transparency still need separate comparisons.

[Light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/prominent/linux/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/prominent/linux/dark/results.json) Linux replays used X11 and Wayland at 1× and 2× with software Vulkan. Each run checked ten named buttons, click availability on all eight grids, drag cancellation and re-entry, Tab, Space, AT-SPI activation and disabled input. Linux face samples use the same SwiftUI references. Font metrics and the disabled accessibility state still need independent review. Windows execution remains open.

### Opaque button presses

On macOS 27.2.1 at 2× we replayed a Large SwiftUI button with `.glass(.clear)` and `.glass(.regular)` in both appearances. Both the SwiftUI environment and the workspace reported Reduce Transparency on. We restored it to off, then ran the same input with Glassloom’s app-local `.opaque(true)` at 0%, 10%, 15%, 50% and 100%. The intermediate strengths bracket the light-mode foreground change. Frosted is a Glassloom preset in this test.

The desktop SwiftUI face stayed the same width at rest, during the drag and on release. The GPUI scanline stayed within 2 pt of SwiftUI. Moving outside restored the face, returning inside restored the press, and releasing outside cancelled the action. This comparison covers settled pointer states. It cannot establish touch elasticity between frames.

| Across Clear and Regular on teal and plum | Light | Dark |
| --- | ---: | ---: |
| Glassloom press change per channel | −20 | +20 |
| Largest mean channel error in the press change, out of 255 | 2.50 | 0.67 |
| Largest mean channel error at rest, out of 255 | 23.17 | 19.83 |
| Lowest enabled label contrast across all five Glassloom strengths | 4.56:1 | 9.15:1 |

SwiftUI keeps some backdrop color even with transparency reduced. Glassloom uses the same neutral on both backgrounds. At 15% in light mode it darkens from 130 to 117, keeping black text above 4.5:1. At 10% the label stays white throughout the press. Disabled labels dim separately. With Keyboard Navigation off, GPUI took focus and SwiftUI did not. Both accepted the external accessibility press and blocked disabled pointer and accessibility actions.

Linux repeated the five strengths in real X11 and Wayland windows at 1× and 2× in both appearances with Mesa software Vulkan. Each press changed only its own row. A Clear drag tested reentry and cancellation. The AT-SPI client invoked the first button after five distinct pointer activations. The 1× text uses subpixel antialiasing, so the check verifies glyph polarity and computes contrast from the intended ink and measured face. Hardware Vulkan and Windows remain open.

Run `./scripts/compare-opaque-button` on a matching Mac for an app-local comparison. Only `--change-system-settings` records new SwiftUI references and temporarily switches on desktop Reduce Transparency. Pass that run’s directory to `--reference` on the subsequent app-local run. Run `./scripts/compare-linux --opaque-button` with `GLASS_APPEARANCE=light` and `dark`. The [Mac report](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/opaque/results.json) and [Linux captures](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/opaque/linux) are checked offline by [the archived replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/scripts/check-preview).

### Inactive button faces

The [continuous-window study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/inactive/results.json) keeps a Large button mounted while a sibling Mac window takes focus. It measures idle glass and the held face at 180 ms and about 700 ms after focus leaves. The larger transient in the [reinsertion study](#interrupted-button-presses) did not recur in this sequence. Its cause remains open.

A four-level lift on the default inactive translucent button reduced mean absolute RGB error on teal, graphite, ivory and plum from 4.56 to 2.53 in light mode and 4.75 to 3.67 in dark mode. On gray, gold and blue the face changed from 5.59 to 3.04 and 4.26 to 1.56 respectively. The outer 2 pt rim changed from 5.66 to 3.28 and 4.27 to 1.71. Individual colors can still regress, especially dark graphite. All active GPUI frames were byte-identical after RGB conversion. The fit excludes custom strengths, shared surfaces, disabled buttons, opaque glass and macOS Increase Contrast.

Run `./scripts/compare-button --inactive` for the same seven backgrounds at 2×. The grader checks the key window and callback count at each capture. It compares the current run with the archived GPUI baseline and the fresh SwiftUI reference.

### Interrupted button presses

A SwiftUI glass button can finish a press after a short interruption. We sent the same mouse and keyboard events to the native Large button and `GlassButton` on macOS 27.2.1 at 2×. Each sequence ends with a separate click that must fire exactly once. The [original light-mode GPUI run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/interruptions/before/interruptions.json) missed four actions. The [updated runs](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/interruptions/results.json) matched the ten release decisions in each appearance and passed 69 checkpoints per appearance.

| What happened between press and release | Release inside | Release outside |
| --- | --- | --- |
| Escape, then a small drag | Fires | Untested here |
| Button remained disabled or absent | Cancels | Untested here |
| Same button re-enabled, with or without further movement | Fires | Cancels |
| Button removed and a replacement inserted | Cancels | Untested here |
| Another window of the same app took focus and returned it, with or without further movement | Fires | Cancels |

Disabling removes the pressed shade. Re-enabling without moving leaves the face near its resting shade until release. A drag back inside restores the pressed shade. The button still needs the original pointer down to fire. A blocked sheet opener discards the press. The window comparison covers a second window of the same Mac app. Switching applications and losing input capture need separate tests.

The largest mean channel error in the face sample occurred while another window was key, at 22.67 out of 255 in light mode and 53.67 in dark mode. SwiftUI also changed its highlights briefly after reinsertion. The grader checks release decisions, label availability, press direction and return to rest. These results leave color and timing differences open.

On Linux, keyboard input suppressed hover until the next pointer movement. In the [first keyboard replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/interruptions/linux/light/x11-1/before.json), releasing without another movement lost the action. The Linux handler now checks the actual position against the visible hitbox when hover is suppressed. The Regular Route button passed seven cases in X11 and Wayland windows at 1× and 2× in [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/interruptions/linux/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/interruptions/linux/dark/results.json) appearances. Across the eight software Vulkan runs, the 384 checkpoints include action counts, AT-SPI availability and visible state. Same-app window changes were only tested on macOS.

Use `./scripts/compare-button --interrupts` on a 2× Mac and `./scripts/compare-linux --button-interrupts` with `GLASS_APPEARANCE=light` and `dark` on the Linux fixture. The runs use standard display accessibility settings. The [offline verifier](../scripts/verify-button-interruptions.py) reads the lossless captures and action receipts through [the archived replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/scripts/check-preview).

### Glass button sizes

SwiftUI changes the shape of a glass button as it grows. Mini, Small and Regular have rounded corners. Large and Extra Large have capsule ends. We measured “Route” and “Soundings” at each size on macOS 27.2.1 (26B131), M2 Max at 2×, with Keyboard Navigation on and standard contrast, motion and transparency. Both apps focused each button in turn and fired its action once on Space. The previous GPUI implementation drew all ten buttons at Large.

| Mean over the two labels and five sizes | Aqua, before → after | Dark Aqua, before → after |
| --- | ---: | ---: |
| Focus ring intersection over union | 25.7% → 94.9% | 25.7% → 94.3% |
| Focus color change error, out of 255 | 18.53 → 3.44 | 17.01 → 2.84 |
| Resting rim error on teal, out of 255 | 41.72 → 7.07 | 21.83 → 6.50 |
| Resting rim error on plum, nine buttons | 45.19 → 8.70 | 26.45 → 7.64 |

To isolate the ring, we subtracted the same button at rest with focus in the opposite column. A pixel belongs to the ring if any channel changes by more than 15 out of 255. We divided the shared area by the union for each button, then averaged the ten ratios. Ring heights matched and widths differed by at most 0.5 pt. The lowest overlap was 88.9% for Extra Large Route in Dark Aqua. These percentages measure keyboard focus geometry alone.

Color errors are mean absolute differences per RGB channel. We compared focus changes across the union and sampled the resting rim within 1.05 pt of the native face edge along the middle of each side, away from the label. The held-out plum capture excludes Extra Large Soundings because it retained focus. The baseline combines size and lighting differences. At unchanged Large size, the Soundings rim error on teal fell from 19.35 to 4.63 in Aqua and 13.67 to 4.76 in Dark Aqua. Label weight and corner highlights still differ.

[Light comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/sizes/light.png) · [Dark comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/sizes/dark.png) · [Measurements by size](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/sizes/results.json) · [SwiftUI fixture](../reference/interaction/ButtonReference.swift) · [GPUI fixture](../crates/glassloom/examples/button/grid.rs) · [Verifier](../scripts/verify-button-sizes.py)

On Linux ARM64 with Mesa software Vulkan, X11 and Wayland produced identical crops for each resting and focused button at the same scale and appearance. Each run started at Mini Route, tabbed through the other nine buttons and activated all ten with Space. AT-SPI checked roles, labels and the action counter. This covers 1× and 2× in both appearances. Text widths vary by platform font. Windows and hardware Vulkan remain unmeasured. [Linux light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/sizes/linux/light/results.json) · [Linux dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/sizes/linux/dark/results.json)

### Disabled labels and button rims

On macOS 27.2.1 (26B131) at 2×, we captured the same SwiftUI and GPUI buttons enabled and disabled in an active window. Keyboard Navigation, Increase Contrast, Reduce Motion and Reduce Transparency were off. Each appearance has 40 pairs across five sizes, two labels and four solid backgrounds. We calibrated on teal, graphite and ivory and reserved plum for validation.

| Mean absolute RGB error against SwiftUI, out of 255 | Light, before → after | Dark, before → after |
| --- | ---: | ---: |
| Disabled text | 13.35 → 4.37 | 17.04 → 1.82 |
| Glass behind the label | 7.22 → 2.57 | 2.80 → 1.37 |
| Straight sections of the rim | 9.04 → 7.71 | 8.44 → 4.88 |
| Top and bottom reflections alone | 6.66 → 5.19 | 7.18 → 2.90 |

SwiftUI kept a roughly constant brightness difference between the disabled strokes and the glass beneath them. Blending a fixed translucent black or white changed that difference with the background. In this first fit a fully covered monochrome glyph subtracted 72 levels per channel in light mode or added 51 in dark mode. The [scrolling comparison](#continuous-scrolling-behind-a-button) refined the light value. Glyph coverage and element opacity scale that change. Both renderers preserve destination alpha. We also adjusted the glass on near-neutral backgrounds and narrowed the dark reflections along the top and bottom.

For each renderer, we selected the 4% of pixels with the strongest ink in a central 24 × 8 pt sample of each enabled label and measured the same pixels after disabling. We compared the mean RGB values of those samples and took the median of unchanged pixels for the face. The rim measurement uses the straight sections within 1.05 pt of the native edge, excluding the corners. Each button contributes equally. These measurements isolate color. They do not score type weight, letter shape or the full outline.

On plum, disabled text error fell from 12.41 to 2.51 in light mode and from 9.54 to 2.42 in dark mode. The dark rim went from 7.24 to 5.87. The thin line along the sides still looks darker in GPUI on some backgrounds. A second Mac replay reproduced the four-background averages. The [moving backdrop study](#button-refraction-over-photographs-and-lines) follows below.

[Light comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/tones/light.png) · [Dark comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/tones/dark.png) · [Per-button measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/tones/results.json) · [Verifier](../scripts/verify-button-tones.py)

On Linux ARM64 with Mesa software Vulkan, we sampled 320 enabled and disabled pairs across X11 and Wayland at 1× and 2× in both appearances. The aligned button crops were identical across desktops at each scale. Mean stroke offsets were 71.77 darker in light mode and 50.05 lighter in dark mode. AT-SPI exposed a click action only on enabled buttons. This checks the action separately from the known discrepancy in the reported enabled state. Hardware Vulkan and Windows remain unmeasured. [Linux light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/tones/linux/light/results.json) · [Linux dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/tones/linux/dark/results.json)

### Button refraction over photographs and lines

We shifted the backdrop left by 0, 17, 43, 17 and 0 pt beneath ten stationary buttons, first enabled and then disabled. The comparison uses the coffee photograph and alternating black and white lines 1, 2 and 4 pt wide for calibration. We reserved the launch photograph for validation. Each of the [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/detail/light.mp4) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/detail/dark.mp4) clips shows Extra Large Soundings and holds each settled capture for one second. The clips show how the image changes with position. They do not measure animation timing or dropped frames.

GPUI used the same maximum bend for the small button as for a much larger surface. The new bend follows half the button height, with a sharper sample at the default glass strength. This brings the second image of a line closer to its position in SwiftUI. In light mode, the shader also lifts saturated colors in shadow and softens the dark outline on bright backgrounds. GPUI rounds the text layout up to whole points. For a single-line label, the painted face now follows the text advance rounded up to a device pixel. On this 2× Mac that moved some left edges inward by half a point. Hit targets, layout and keyboard rings are unchanged.

| Mean absolute RGB error against SwiftUI, out of 255 | Light, before → after | Dark, before → after |
| --- | ---: | ---: |
| Disabled text | 21.32 → 12.16 | 12.92 → 3.53 |
| Side outlines | 19.53 → 6.60 | 14.08 → 5.49 |
| Change at the sides between stops | 13.01 → 6.63 | 11.21 → 6.05 |
| Glass just inside the sides | 10.95 → 6.69 | 8.25 → 4.22 |
| Interior away from the letters | 10.09 → 6.20 | 6.11 → 3.93 |

We captured macOS 27.2.1 (26B131) at 2× with Keyboard Navigation, Increase Contrast, Reduce Motion and Reduce Transparency off. The [verifier](../scripts/verify-button-detail.py) registers every frame against an exposed strip and checks the two return positions separately. Each of the three distinct positions, ten buttons and three backgrounds has equal weight. We measure each renderer’s 30 strongest enabled-to-disabled stroke changes in the central 24 × 8 pt area, then compare the average disabled color at those locations. This differs from the earlier solid-color study because the background itself can contain bright and dark lines. The side strips extend 1.05 pt either side of the native edge in the middle third of the button height. We compare the signed RGB changes between successive outward positions as well as the colors at rest.

The [per-button results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/detail/results.json) reproduced on a second Mac replay. On the launch photograph, side error fell from 16.99 to 5.18 in light mode and 10.36 to 3.69 in dark mode. The original light launch label score was 16.90. The [stroke sampling check](#how-we-sampled-the-letters) below shows how partial coverage affected that number. The solid-background replay kept label errors at 4.37 and 1.82 while rim error fell to 5.00 and 2.89.

On Linux ARM64 with Mesa software Vulkan, X11 and Wayland agreed pixel for pixel on the ten crops and registration strip at all 30 stops per appearance and scale. AT-SPI exposed click actions only for enabled buttons. The [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/detail/linux/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/detail/linux/dark/results.json) checks compare the two desktops at 1× and 2×. Hardware Vulkan and Windows remain untested.

### Continuous scrolling behind a button

We moved three photographs behind a disabled Large Soundings button on macOS 27.2.1 (26B131) at 2×. Each photo travels 48 pt left in 1 pt steps, pauses for 100 ms, then returns. The [Swift replay](../reference/interaction/ButtonReplay.swift) requests a step about every 16 ms in a key window with Keyboard Navigation, Increase Contrast, Reduce Motion and Reduce Transparency off. The [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/light.mp4) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/dark.mp4) clips replay the recorded presentations at half speed, including holds. The SwiftUI reference uses `.buttonStyle(.glass)`.

Light GPUI buttons lost some of the color in deep shadows. An early correction helped the launch photo but raised label error on Chelsea from 2.41 to 5.43. We revised it using all three photos. The Metal and WGSL shaders now sample a wider area on either side of the refracted point to estimate local color. The correction fades near the rim. A light disabled stroke at full coverage subtracts 76.5 levels per channel. The dark treatment still adds 51. We measured differences of 75.74 and 51.94 on SwiftUI's flat teal control. This fit applies to the active standalone button. These three photos all count as calibration data.

The [verifier](../scripts/verify-button-scroll.py) identifies each position from exposed pixels outside the button, keeping the outward and return trips separate. It compares only steps captured by every renderer. It scores changes only between consecutive shared steps. The clips preserve timing, so pausing them can show slightly different positions in each column.

| Light appearance, mean absolute RGB error out of 255 | Disabled strokes | Interior | Change at the sides | Change in the interior |
| --- | ---: | ---: | ---: | ---: |
| Coffee, 96 shared steps | 4.50 → 1.62 | 7.37 → 5.08 | 1.06 → 0.97 | 1.96 → 2.03 |
| Launch, 93 | 6.01 → 2.73 | 4.16 → 3.96 | 1.04 → 0.97 | 0.67 → 0.61 |
| Chelsea, 96 | 2.41 → 1.15 | 7.77 → 5.11 | 0.92 → 0.88 | 1.19 → 1.19 |

Giving each photo equal weight, light label error fell from 4.31 to 1.83 and interior error from 6.43 to 4.72. Average error in how the interior changed between frames increased slightly, from 1.271 to 1.276. Dark label error held at 1.42. Both label averages reproduced to two decimal places in the [second run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/repeat/results.json). The final streamed interior matched the starting one in every recording. A separate still after the return differed from the last light SwiftUI frame by up to 1.60 levels.

The [first run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/results.json) captured 574 of 576 requested steps for each of SwiftUI and the updated GPUI, with 571 steps common to all three builds. The repeat captured 571 each, with 566 in common. Across both runs, median time from request to first captured change ranged from 13.8 to 16.2 ms in SwiftUI and 15.9 to 21.5 ms in GPUI. These times include capture scheduling. They cannot establish physical input latency or whether a missing position reached the display.

#### How we sampled the letters

In light mode a partially covered enabled stroke can already be black. Ranking by the darkest enabled pixels or the largest change on disablement can therefore select different amounts of coverage in the two renderers. For motion we locate each renderer's strokes once on a flat disabled control, retaining pixels within 4% of peak contrast in the middle 56 × 10 pt. We compare average RGB on those fixed pixels at each shared position. This measures color separately from font shape.

For the settled ten-button grid we select the 30 densest disabled pixels per label on teal. Regrading the [earlier launch captures](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/settled-before.json) with the original teal controls gave 8.91. The [updated renderer](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/settled.json) scored 6.06. The original method instead went from 16.90 to 19.18, above its limit of 19. On [flat graphite](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/tones.json) the older method also exceeded its limit, scoring 9.03 against 7, while the disabled sample scored 0.42. Both reports retain the earlier score as `legacy_ink`. The original archived studies still reproduce with their original methods. These ten-button results and the continuous single-button scores cover different pixels and positions.

The settled photo and solid-color checks passed again on X11 and Wayland at 1× and 2× in both appearances using software Vulkan. The [independent study](#an-unseen-photo-and-view-timing) below adds continuous Linux playback and separates view timing from capture delivery.

### An unseen photo and view timing

We froze the renderer and the five error limits from the three-photo study before trying the [astronaut photograph](../THIRD_PARTY.md). A dark edge and a pale background cross the same disabled Large button during the 48 pt trip out and back. The [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/validation/light.mp4) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/validation/dark.mp4) clips show the SwiftUI and GPUI recordings at half speed. Both runs used a key 2× window on macOS 27.2.1 (26B131), with Keyboard Navigation, Increase Contrast, Reduce Motion and Reduce Transparency off.

| Mean absolute RGB error out of 255 | Light, first / repeat | Light limit | Dark, first / repeat | Dark limit |
| --- | ---: | ---: | ---: | ---: |
| Disabled strokes | **6.64 / 6.64** | 4 | **3.64 / 3.61** | 3 |
| Interior | **8.39 / 8.39** | 7 | 5.19 / 5.19 | 7 |
| Sides | 4.06 / 4.06 | 8 | 4.14 / 4.09 | 8 |
| Interior change between steps | 2.61 / 2.61 | 2.7 | 2.18 / 2.19 | 2.7 |
| Side change between steps | 0.73 / 0.73 | 1.5 | 1.05 / 1.01 | 1.5 |

The [first comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/validation/results.json) and [repeat](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/validation/repeat/results.json) missed the same three limits in bold. Both matched 96 light steps. Dark matched 93 and 95 respectively. In the first run the GPUI interior averaged 7.52 levels darker than SwiftUI in light mode and 4.39 lighter in dark mode. These are signed differences across the face away from the letters. A label-only change would leave that discrepancy in place.

To locate the largest differences, we grouped interior pixels by the mean of the three SwiftUI channels in bands 64 levels wide. In light mode the 64–127 band had the largest error at 11.64. In dark mode the 128–191 band had the largest error at 7.76. Next, test how the glass responds to nearby dark and bright regions together. Reserve a different photograph for the next independent check if the astronaut image informs the fit.

#### Where the time went

The [replay](../reference/interaction/ButtonReplay.swift) records each request and the first SwiftUI body or GPUI grid evaluation for its step on the same host clock. The [recorder](../reference/interaction/ControlRecording.swift) also keeps the stream presentation timestamp and the time the sample callback began. The [verifier](../scripts/verify-button-scroll.py) matches the depicted position and direction before attributing a frame to a request. Each interval below is the range of four separate medians across both runs and appearances.

| Interval in milliseconds | SwiftUI | GPUI |
| --- | ---: | ---: |
| Request to first view evaluation | 0.36–0.46 | 4.04–6.24 |
| View evaluation to stream timestamp | 13.78–15.11 | 14.63–15.73 |
| Stream timestamp to callback entry | 0.56–0.61 | 0.46–0.53 |
| Request to stream timestamp | 14.34–15.40 | 20.57–20.84 |

The clearest separation occurs before the view evaluates. GPUI normally redraws a dirty window on its frame callback. A comparison synchronized with that callback would help isolate scheduling cost. The view hooks mark different framework entry points. These timings include compositor work and do not isolate GPU cost or physical display latency. Medians of separate stages need not add up to the median total.

#### Continuous Linux window check

The same photograph moved beneath live GPUI buttons on X11 with Xvfb and Wayland with headless Sway. We ran Mesa llvmpipe on ARM64. The app requested a 32 ms timer and a 120 ms pause before turning. Median intervals between actual requests ranged from 33.22 to 64.05 ms. An [independent sampler](../ports/linux/scroll.py) captured the moving window without waiting for the app to finish each step. Its sample intervals and application timestamps have separate origins. These are slower playback conditions than the Mac test.

The [Linux verifier](../scripts/verify-linux-scroll.py) locates the photo using the strips above and below the button. In both [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/validation/linux/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/validation/linux/dark/results.json), the two desktops captured all 96 changes at 1× and 2×. Every matched crop agreed pixel for pixel at its own scale. The return matched the initial crop. AT-SPI showed no focused button or click action and the action counter stayed at zero at both ends. This covers Linux consistency on one software driver. Hardware Vulkan, Windows and Linux presentation timing remain open.

### Contrast across a button and redraw timing

Astronaut became a calibration image after the [independent test](#an-unseen-photo-and-view-timing) exposed a bias in the glass behind the letters. We reserved the grayscale [Camera photograph](../THIRD_PARTY.md) for the next independent comparison. The [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/contrast/light.mp4) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/contrast/dark.mp4) clips show the same Large disabled button over both photos at half speed. The columns show SwiftUI, the earlier GPUI shader and the updated shader under default scheduling.

The [Metal patch](../patches/gpui-0.2.2-glass-button-contrast.patch) and [WGSL shader](../shaders/glass.wgsl) sample the center and two points 70% of the way toward the ends. A broad difference in brightness across neutral samples lifts dark regions in light mode and lowers bright regions in dark mode. The correction fades before the rim and follows the Regular part of the strength blend. Clear, fully Frosted, increased contrast and inactive glass retain their existing response. The label blend did not change.

| Photo and appearance | Label error before → after | Interior error before → after | Side error after |
| --- | ---: | ---: | ---: |
| Astronaut, light | 6.66 → 2.14 | 8.39 → 5.32 | 4.07 |
| Astronaut, dark | 3.60 → 1.81 | 5.19 → 4.26 | 4.08 |
| Camera, light | 7.64 → 3.74 | 11.00 → 9.43 | 9.74 |
| Camera, dark | 7.51 → 6.02 | 8.79 → 7.93 | 9.24 |

The [first run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/contrast/results.json) compares mean absolute RGB errors out of 255 at 94–95 shared positions per row, including the previous build. Exposed backdrop error stayed below 0.45. Astronaut passed all five limits in both appearances. On Camera only the light label passed. The light interior changed less like SwiftUI from step to step, with error increasing from 2.54 to 2.77. Dark interior change improved from 2.80 to 2.72, still above 2.7. The side errors were unchanged at matched positions. The [reverse-order repeat](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/contrast/repeat/results.json) produced the same pass and fail pattern.

The launch photo exposed another issue. Blue and warm regions averaged to gray, raising light label error from the earlier 2.73 to [3.45](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/contrast/before-chroma.json). The [final adjustment](../patches/gpui-0.2.2-glass-button-chroma.patch) checks the color range of each sample before allowing the correction. Launch returned to [2.72](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/contrast/calibration.json). In a [separate comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/contrast/chroma.json), only Launch changed. Astronaut and Camera were pixel-identical at all 382 shared steps in both appearances combined. The paired timing recordings predate this last adjustment.

#### Asking AppKit to display the next update

We compared GPUI’s default redraw with [request_glass_frame](../crates/glassloom/src/frame.rs) after the same state change and notification. The [AppKit helper](../crates/glassloom/src/frame.m) asks the key window’s layer to display on its next pass. It leaves GPUI in charge of rendering. On macOS 27.2.1 (26B131) at 2×, the same replay ran with the usual display settings, then with the two GPUI runs in reverse order. The request clock starts before the update for both paths.

| Method | Request to view evaluation | Request to stream timestamp | Steps captured |
| --- | ---: | ---: | ---: |
| SwiftUI | 0.31 ms | 13.80 ms | 760 / 768 |
| GPUI default | 4.70 ms | 21.07 ms | 768 / 768 |
| GPUI with layer request | 0.18 ms | 13.45 ms | 766 / 768 |

Each time is the median of eight per-run medians, giving both photos, both appearances and both orders equal weight. The two GPUI paths produced identical crops at all 766 common steps. The optional path missed one dark Astronaut step in each run. Capture timing varies with scheduling. This experiment cannot establish physical input latency, power use or a speed advantage over SwiftUI. The [separate Metal benchmark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/contrast/gpu.txt) times whole command buffers for the standard glass scene. It does not isolate the layer request.

The [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/contrast/linux/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/contrast/linux/dark/results.json) Linux recordings use the astronaut image and normal GPUI scheduling. X11 and Wayland matched at all 96 positions at 1× and 2× on software Vulkan. The [next comparison](#drag-and-wheel-events-behind-a-button) isolates thin grayscale edges and measures the optional request inside event handlers.

### Drag and wheel events behind a button

The [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/input/light.mp4) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/input/dark.mp4) clips show the Large disabled Soundings button in SwiftUI and GPUI at half speed. The pointer moves the backdrop between rows. It never presses the button. See [corner tracking](#button-corners-and-drag-tracking) for a press on the button itself.

We used Camera to calibrate grayscale detail and kept [Brick](../THIRD_PARTY.md) independent. The [Metal patch](../patches/gpui-0.2.2-glass-button-gray.patch) and [WGSL](../shaders/glass.wgsl) shorten the distance over which a standalone button bends its backdrop from 53% to 49% of the half-height. In the Regular blend, the shader checks the color range at three points across the face. On nearly neutral, contrasting fields it lifts dark detail in light mode, darkens bright midtones in dark mode and blends a wider sample at the sides. Flat fields and opposing saturated colors stay outside this tonal adjustment. The label blend is unchanged.

| First run, default GPUI versus SwiftUI | Matched steps | Label | Interior | Side | Interior change | Side change |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Light Camera drag | 96 | 1.96 | 4.17 | 7.57 | 2.21 | 1.31 |
| Light Camera wheel | 96 | 1.96 | 4.17 | 7.57 | 2.21 | 1.31 |
| Light Brick wheel | 95 | 1.00 | 3.54 | 3.84 | 1.36 | 0.83 |
| Dark Camera drag | 96 | 2.80 | 4.76 | 7.78 | 1.82 | **1.64** |
| Dark Camera wheel | 95 | 2.80 | 4.75 | 7.78 | 1.83 | **1.64** |
| Dark Brick wheel | 96 | 1.80 | 3.11 | 3.89 | 1.29 | 1.08 |

The [first run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/input/results.json) and [reverse-order repeat](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/input/repeat/results.json) use the existing mean absolute RGB error limits out of 255. The table uses `default_vs_swiftui`. Each change score compares successive steps without bridging gaps. In the repeat, dark Camera wheel motion scored 1.43 on the 89 positions shared by all three runs. Including the five other positions shared by SwiftUI and default GPUI raised that score to 1.58, above the 1.50 limit. Both dark Camera gestures missed that limit in both orders. All other paired checks passed.

The [programmatic replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/input/programmatic.json) isolates the optical change using the earlier update path. Compared with the [previous shader](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/contrast/results.json), Camera interior error fell from 9.43 to 4.18 in light mode and from 7.93 to 4.76 in dark mode. The dark side change still measured 1.64. Astronaut and the [three original photographs](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/input/calibration.json) passed all five limits in both appearances.

#### Timing through the input handlers

On macOS 27.2.1 (26B131) at 2×, the [driver](../reference/interaction/ButtonReplay.swift) sent local AppKit mouse and precise horizontal wheel events directly to the [SwiftUI fixture’s transparent input view](../reference/interaction/ButtonReference.swift) and GPUI’s host view. The [Rust handlers](../src/control_study.rs) and SwiftUI fixture each computed the offset from an anchor or wheel delta. Each run moved 48 pt out and back in 1 pt steps, pausing for 100 ms at the turn. Every handler received all 96 updates per run. No button gained focus or fired. The clock starts just before constructing each event and excludes physical input, OS event routing and display scanout.

| Path | Start to handler | Handler to view evaluation | Start to stream timestamp | Captured steps |
| --- | ---: | ---: | ---: | ---: |
| SwiftUI fixture | 0.052 ms | 0.356 ms | 14.32 ms | 1,146 / 1,152 |
| GPUI default | 0.061 ms | 2.484 ms | 29.66 ms | 1,151 / 1,152 |
| GPUI with layer request | 0.058 ms | 0.163 ms | 14.37 ms | 1,115 / 1,152 |

Each column reports the median of 12 run medians across both appearances, three sequences and both orders. The [optional request](../crates/glassloom/src/frame.rs) itself took 4.74 µs by the same measure, excluding deferred work. The two GPUI schedules produced identical crops at all 1,114 shared steps. The earlier timestamps came with more missing positions in the stream. Capture alone cannot identify where those positions were lost. Keep the default schedule until sustained device tests cover other displays and power use. The [Metal benchmark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/input/gpu.txt) measures full command buffers in a separate scene.

The [offscreen WGSL check](../scripts/check_wgsl.py) compares both settled grayscale return frames against both Mac apps, excluding label strokes. Across both appearances, the largest interior and side errors were 0.32 and 1.13 against Metal, and 5.19 and 6.88 against SwiftUI. The [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/input/linux/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/input/linux/dark/results.json) Linux runs use the scripted Astronaut scroll on Mesa llvmpipe Vulkan. X11 and Wayland agreed at all 96 positions at 1× and 2×. Physical input and Windows remain untested here.

### Moving grayscale stripes and display cadence

The [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/stripes/light.mp4) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/stripes/dark.mp4) clips compare SwiftUI, the preceding GPUI shader and the new one. A [nonrepeating chart](../reference/groups/stripes.png) mixes vertical bars 1, 2, 4, 8 and 16 pt wide. The input strip moves the chart 1 pt per wheel event under the disabled Large button. Each clip plays the 60 Hz request at half speed and the 120 Hz request at quarter speed. The movies use recorded timestamps, so columns can drift apart. Measurements use the exposed stripes to identify the same position independently in each recording.

Near the silhouette, GPUI and SwiftUI displaced the stripes by similar amounts but differed in how strongly they reflected fine detail. The [Metal change](../patches/gpui-0.2.2-glass-button-flank.patch) and [WGSL shader](../shaders/glass.wgsl) vary the mix of sharp and broad samples over the first 1.25 pt of the neutral side and let a little more backdrop through at the boundary. Keeping 35% of the prior correction helped the settled Camera edge stay inside its target. The change adds no texture samples and leaves the Clear and fully Frosted endpoints alone.

| First run, requested rate | Shared positions | Side error before → after | Side change error before → after |
| --- | ---: | ---: | ---: |
| Light, 60 Hz | 382 | 8.70 → 6.26 | 2.78 → 2.14 |
| Light, 120 Hz | 265 | 8.67 → 6.21 | 2.74 → 2.06 |
| Dark, 60 Hz | 379 | 8.03 → 6.18 | 2.60 → 2.11 |
| Dark, 120 Hz | 260 | 7.97 → 6.17 | 2.76 → 2.26 |

These mean absolute RGB errors out of 255 use the [first recording](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/stripes/results.json), including the earlier GPUI build at the same offsets. Change scores use consecutive offsets only. Side error passed the limit of 8. The 1.50 side change limit still failed, along with label, interior and interior change. The [repeat](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/stripes/repeat/results.json) reversed both the rate and GPUI schedule order. The separate default-versus-SwiftUI comparison had the same misses in both orders. In light mode the final SwiftUI streamed interior differed from the independently captured still by 4.80–4.89, above the limit of 3. The exposed stripes agreed. This discrepancy was absent from the dark SwiftUI and both GPUI recordings. Keep the light interior scores provisional.

On the [photo regression](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/stripes/photos/results.json), default GPUI passed all five checks against SwiftUI for both Camera gestures and the independent Brick wheel replay in both appearances. Dark Camera side change dropped from 1.64 to 1.33 for both gestures. One separate dark Brick run with the optional layer request received and evaluated all the way back to offset zero, yet the last stream frame and independent screenshot both showed offset one. The [retained trace and frames](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/stripes/stale-layer/brick/) cover 1.31 seconds past the final request. Only the dark optional-schedule series was repeated for the completed photo report. The repeat ended at zero. The cause remains open.

#### Sustained wheel input

The [driver](../reference/interaction/ButtonReplay.swift) requests a fixed cadence from the test window’s display link, skips 12 warmup callbacks and sends 384 local precise wheel events on the main thread. It records the display link’s target interval, actual event spacing, handler receipt, view evaluation and stream timestamp separately. The built-in 2× variable-refresh display reported a 120 fps maximum on macOS 27.2.1 (26B131). No desktop display setting changed. These rates describe the app’s callbacks and events. Physical device latency, scanout and power remain unmeasured.

| Request | Path | Delivered events per second | Captured positions | Start to stream timestamp |
| --- | --- | ---: | ---: | ---: |
| 60 Hz | SwiftUI | 60.00 | 1,535 / 1,536 | 20.70 ms |
| 60 Hz | GPUI default | 59.82–60.00 | 1,534 / 1,536 | 27.82 ms |
| 60 Hz | GPUI layer request | 60.00 | 1,535 / 1,536 | 20.92 ms |
| 120 Hz | SwiftUI | 119.98–119.99 | 1,384 / 1,536 | 15.82 ms |
| 120 Hz | GPUI default | 110.45–120.00 | 1,406 / 1,536 | 30.06 ms |
| 120 Hz | GPUI layer request | 119.89 | 1,380 / 1,536 | 20.57 ms |

Each row combines both appearances and both orders. Rates use elapsed time from the first event to the last. Times are medians of four run medians over observed positions. All 9,216 handler updates arrived across these six rows. The two GPUI schedules agreed pixel for pixel at 1,533 shared positions with 60 Hz requested and 1,264 with 120 Hz requested. Default GPUI sometimes ran at a lower event rate, so the counts alone cannot rank the two paths. The optional layer request remains opt-in. The [separate benchmark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/stripes/gpu.txt) times complete Metal command buffers.

The [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/stripes/linux/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/stripes/linux/dark/results.json) Linux recordings use the same bars with a 48 pt out-and-back scripted scroll. X11 and Wayland matched at all 96 steps at each scale on Mesa llvmpipe Vulkan. The text-sized control measured 96 pt wide on Linux and 92 pt on Mac. The [offscreen WGSL test](../scripts/check_wgsl.py) checks each silhouette before comparing its rim over the first 48 moving positions at 2×. With those widths, mean side differences from WGSL were 0.053 in light and 0.099 in dark on Metal, and 0.172 and 0.233 respectively on each Linux desktop. The largest single-step average was 0.662 out of 255. Linux still needs a hardware display cadence test.

### Button exposure under moving stripes

As a dark stripe passed under the disabled Soundings button, GPUI made the label harder to read than SwiftUI did. The previous shader underestimated the brightness of the glass over dark bars in Aqua and over midtones in Dark Aqua. We compared the moving label, uncovered interior and two sides separately using the [same position and motion masks](../scripts/verify-button-scroll.py) as the preceding study.

The [Metal patch](../patches/gpui-0.2.2-glass-button-exposure.patch) and [portable shader](../shaders/glass.wgsl) add two samples between the three existing samples across the button. The five samples estimate the brightness and contrast behind the face. A smooth blend adjusts the tone curve on bright, contrasting neutral backgrounds. The sharp sample contributes more to the reflection just inside the sides. Flat fills, deep shadows and strongly colored backgrounds retain the earlier response. This changes the Regular part of the active button material at standard contrast. It leaves the foreground text, event handling and refraction geometry alone.

We used the earlier stripe recording to calibrate the response. Both new sweeps use the same pattern. They test repeatability. Camera and Brick are separate regression checks. The [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/exposure/light.mp4) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/exposure/dark.mp4) clips play the real recordings side by side. Each column has its own presentation clock.

| First sweep | Shared positions | Label | Interior | Interior motion | Side | Side motion |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Light 60 Hz | 381 | 8.46 → 2.56 | 8.41 → 3.74 | 3.37 → 2.07 | 6.27 → 6.19 | 2.12 → 1.89 |
| Light 120 Hz | 267 | 8.53 → 2.60 | 8.45 → 3.75 | 3.43 → 2.02 | 6.22 → 6.17 | 2.10 → 1.91 |
| Dark 60 Hz | 382 | 9.80 → 2.43 | 9.81 → 3.23 | 4.67 → 1.85 | 6.19 → 5.75 | 2.12 → 1.57 |
| Dark 120 Hz | 260 | 9.78 → 2.42 | 9.85 → 3.24 | 4.79 → 1.81 | 6.10 → 5.74 | 2.12 → 1.57 |

Errors are mean absolute channel differences out of 255. Rates are display-link requests. The [first run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/exposure/results.json) and [reverse-order repeat](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/exposure/repeat/results.json) each requested 384 steps per rate, appearance and app. We registered observed positions by the exposed pattern. The table uses the intersection of observed positions from SwiftUI, the previous default GPUI build and both new GPUI schedules. Motion uses consecutive positions only. The default schedule also passed four of five limits when paired directly with SwiftUI in all eight comparisons. Side motion still exceeds 1.50. The light SwiftUI stream and independent final still differed by 4.885 out of 255 against a limit of 3. The dark pair agreed. Treat the light interior comparison as provisional.

On the [photo recheck](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/exposure/photos/results.json), both Camera gestures and the Brick wheel replay passed all five optical limits in both appearances. The initial dark Brick run using the optional layer request showed steps 59, 58 and 59 in that order on the return leg. It settled at zero. We retained the [out-of-order recording](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/exposure/reordered) separately and repeated the entire dark optional series. The grader rejects nonmonotonic travel for optical comparisons. The cause of the reversal remains open.

Linux X11 and Wayland matched all 96 observed steps in [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/exposure/linux/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/exposure/linux/dark/results.json) at 1× and 2× on Mesa llvmpipe. The [offscreen comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/exposure/portable.txt) used 48 positions at 2×, matching the 92 pt Mac and 96 pt Linux buttons independently. With Pillow’s box filter, the worst mean face difference against Linux was 1.017 in light and 1.220 in dark. Using nearest-even rounding at each mip level for the vertical bars brought these to 0.944 and 0.979. This change affects only the replay. The CPU model approximates GPU rounding. WGSL and HLSL translated to SPIR-V ran on M2 Max Metal and agreed at the printed precision. Hardware Vulkan and native D3D11 remain unverified.

Run `python3 scripts/verify-button-exposure.py` to reproduce the archive checks, including the earlier misses and out-of-order return. [Live replay instructions](integration.md#measure-moving-button-exposure)

### Button rim motion on the display

We recorded the moving stripes simultaneously through a window stream and a filtered display stream on macOS 27.2.1 at 2×. SwiftUI ran first, then GPUI with the layer request, then default GPUI. Each ran at 120 Hz requested followed by 60 Hz. The completed run delivered 119.89–119.99 and 59.99–60.00 events per second respectively. Two earlier attempts lost the active fixture before completing the first sweep. [Paired stripe recordings and results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/paired/stripes/results.json)

We registered the exposed stripes independently in all six streams per condition. The same app’s side pixels matched exactly between capture paths at the shared positions. The table shows the mean absolute difference between GPUI and SwiftUI in the change from one position to its immediate neighbor, out of 255. The four columns sample both edges at signed distances from the nominal button width. Positive distances point inward.

| Appearance and request | Shared positions | Adjacent pairs | −1.5 px | −0.5 px | +0.5 px | +1.5 px | Side motion |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Light 60 Hz | 377 | 369 | 0.155 | 1.850 | 2.791 | 2.754 | 1.888 |
| Light 120 Hz | 249 | 156 | 0.164 | 1.925 | 2.949 | 2.837 | 1.969 |
| Dark 60 Hz | 377 | 369 | 0.208 | 1.034 | 2.284 | 2.784 | 1.578 |
| Dark 120 Hz | 238 | 143 | 0.236 | 1.240 | 2.369 | 2.711 | 1.639 |

The largest errors sit in the first two pixels inside the rim. All four conditions exceeded the 1.50 side-motion limit. Both capture paths also missed that limit when comparing default GPUI directly with SwiftUI. The other four optical checks passed. Both light SwiftUI streams differed from the independent still by 4.885 against the 3.00 limit, so the light interior comparison remains provisional. Both dark streams matched the still.

### Reflection at the button edge

A narrow stripe used to modulate the side shadow and the highlight together. The new shadow estimates transmission from one logical point of the backdrop, then adjusts the opacity over the sharp image. The highlight just inside the edge samples a broader patch outside the button as well as the inward ray. Its outward reach stays within the existing snapshot margin. On the same WGSL renderer, changing only the backdrop 10 pt beyond the left side affected the near edge alone. Doubling `highlight.scale` doubled that response within two RGB levels at 1×, 1.5× and 2×.

We compared [earlier WGSL](https://github.com/cloakyard/glassloom/commit/b3ac18cf42378ee0bc82464ba7299e8742a20e99), [revised WGSL](https://github.com/cloakyard/glassloom/commit/64c0c9ec) and [native Windows D3D11 WARP](https://github.com/cloakyard/glassloom/actions/runs/49071182258) against the same 2× SwiftUI display streams. Each replay renders all 385 offsets of a 92 × 28 pt button. Match by the visible backdrop, keep the first presentation of each new position and measure motion only across adjacent positions. Both WGSL runs used Mesa software OpenGL. The rates are requests for the SwiftUI recordings. None of these replays measures presentation speed.

| Appearance and request | Adjacent pairs | Side error, earlier → revised WGSL | Side motion, earlier → revised WGSL | WARP side motion |
| --- | ---: | ---: | ---: | ---: |
| Light 60 Hz | 381 | 6.190 → 2.986 | 1.897 → 1.335 | 1.332 |
| Light 120 Hz | 301 | 6.177 → 2.967 | 1.912 → 1.331 | 1.329 |
| Dark 60 Hz | 377 | 5.720 → 3.350 | 1.572 → 1.270 | 1.266 |
| Dark 120 Hz | 301 | 5.717 → 3.368 | 1.594 → 1.283 | 1.278 |

Across the 1,360 pairs, worst side motion fell 30% and all four runs passed the 1.50 limit. The WGSL face and face motion scores stayed the same to three decimals. These scores exclude label strokes using enabled and disabled captures of both apps. The light interior still needs an independent reference. The earlier live comparison above had fewer pairs because it required both apps to show the same step.

On Camera wheel and drag and Brick wheel recordings, the worst side motion was 0.889 in WGSL and 0.802 in WARP. All ten comparisons passed the four material limits in each renderer. The [archive](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/reflection/) includes the [WARP scores](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/reflection/warp/results.json) and Linux desktop replays. X11 and Wayland on software Vulkan produced identical 96 pt button crops at all 383 shared steps out of 384. The 2× light Wayland stream missed step 15 on the outward trip. Both backends returned to their starting pixels. We still need a fresh Metal recording with the label, moving text and physical GPU timings.

### Replaying the Metal shader on moving backdrops

The [Metal replay](../scripts/replay-metal) uses the build's generated GPUI quad layout, vertex and fragment functions, BGRA8 blending and GPU-generated mipmaps. A macOS 26.7.3 runner with an Apple Paravirtual device drew the 2× inputs without displaying a window. The reference is the earlier SwiftUI recording on macOS 27.2.1. Both use the same backdrop positions. Host-drawn labels and symbols are excluded from the material scores.

In the [first run](https://github.com/cloakyard/glassloom/actions/runs/49075852370), all 966 button samples registered to the expected offsets. The worst average side motion error was **1.338** for the stripes and **0.886** for the photographs. Both are below 1.50. The light-mode interior comparison remains provisional because the independent still and recorded window disagree on the face.

We also moved a page of rasterized text and a photograph under a toolbar of two 44 pt circles. Both appearances use the same 8 pt gap and 32 pt joining distance. Each pass renders 129 positions including the starting image. Each of the 64 returning crops must equal the corresponding outgoing crop. Two uncovered strips identify the source position independently. The reference records 506 of 512 requested steps and provides 500 adjacent pairs including the initial transitions. Scores use sRGB mean absolute channel error out of 255.

| Backdrop | Adjacent pairs | Face | Previous frame face | Rim | Upper reflection | Lower shadow |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Light text | 126 | 2.856 | 6.228 | 8.401 | 4.797 | 1.191 |
| Dark text | 122 | 4.036 | 8.580 | 8.515 | 11.981 | 0.535 |
| Light photo | 124 | 5.782 | 8.594 | 10.153 | 13.192 | 0.543 |
| Dark photo | 128 | 7.555 | 9.470 | 9.254 | 13.234 | 0.542 |

The previous frame column compares each SwiftUI position with the preceding Metal position for adjacent pairs only. All four face errors improved when the positions matched. The face limits are 6 for text and 12 for photos. The rim limit is 14. The reflection and shadow columns isolate the outer arcs above and below the circles so the rest of the image cannot hide changes there. They are diagnostic measurements. These offscreen runs cannot establish presentation timing, text rendering or performance on a physical Mac.

The [cropped run](https://github.com/cloakyard/glassloom/actions/runs/49076098544) repeated the [button](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/metal-motion/results.json) and [toolbar](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/metal-motion/toolbar.json) comparisons. Every button pixel matched the full-copy build. The maximum toolbar difference was 2/255 over text and 1/255 over the photograph. Of the rounded scores, only light text rim motion changed, from 3.094 to 3.093.

The second run reproduced every button and toolbar pixel from the cropped run. Enabling `group.shadow=1` on the isolated toolbar [reduced the lower shadow error](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/metal-motion/shadow.json) from 1.191 to 0.400 over light text and from 0.535 to 0.320 over dark text. Over the photo, both errors fell from about 0.54 to 0.263. Frame-to-frame shadow error improved in all four cases. The face and upper reflection stayed pixel-identical. The shadow remains opt-in because [overlapping groups](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/README.md#group-shadow) can pick up an earlier shadow.

### Reflections on grouped controls

The [earlier Metal shader](https://github.com/cloakyard/glassloom/actions/runs/49078827114) sampled the inside of a toolbar to color its rim. On the outside of a curve the error was often largest in the first half point. The difference followed the color beyond the curve, especially as a photograph moved behind the glass.

The [revised shader](https://github.com/cloakyard/glassloom/actions/runs/49080368263) adds one filtered sample in the outward direction, up to 70% of the local circle radius. The displacement never exceeds the existing snapshot allowance. The reflection uses the difference between that sample and the refracted detail, so flat fills keep their existing color. It fades out 1.1 pt inside a standard rim. The same [portable calculation](../shaders/glass.wgsl) runs on Linux and generates the Windows shader. Both [group controls](integration.md#measure-group-refraction) compose with the shared profile.

The table compares [earlier](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/metal-motion/toolbar.json) and [current](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/metal-motion/reflection/toolbar.json) Metal readbacks with the same SwiftUI positions. Values are mean absolute RGB errors out of 255. The upper arc excludes the join and symbols. Motion compares the changes at adjacent positions in both directions, 500 pairs in total.

| Moving backdrop | Upper arc | Upper arc motion | Whole outer rim |
| --- | ---: | ---: | ---: |
| Light text | 4.797 → 4.668 | 3.469 → 3.294 | 8.401 → 8.256 |
| Dark text | 11.981 → 9.022 | 6.631 → 5.585 | 8.515 → 6.715 |
| Light photo | 13.192 → 11.103 | 3.799 → 3.475 | 10.153 → 9.349 |
| Dark photo | 13.234 → 10.584 | 4.510 → 4.316 | 9.254 → 8.245 |

All isolated face pixels and all 966 standalone button samples matched the previous shader. The four moving scenes informed the tuning. Independent moving content and a physical display run remain open. The [side-by-side viewer](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/site/src/components/ToolbarReflection.astro) uses the first SwiftUI presentation at each of 65 positions, including the return when the outbound step was missing.

We also rendered Coffee, Chelsea and Rocket at 0, 32 and 64 pt in both appearances. Each [before](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/metal-motion/layers.json) and [after](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/metal-motion/reflection/layers.json) run contains 144 crops. The host places the first pair’s symbols before the next glass draw and adds the center mark last. The order score compares the RGB change from swapping the layers at their crossing. A rear rim can also influence the foreground away from that crossing.

| Default profile | Crossing error | Order error | Interior overlap error |
| --- | ---: | ---: | ---: |
| Light | 8.072 → 7.632 | 10.167 → 9.318 | 8.130 → 8.128 |
| Dark | 8.040 → 7.454 | 7.445 → 6.890 | 7.781 → 7.783 |

The new reflection reduced the error at crossings and when reversing the paint order. Inside the overlap, light error fell by 0.002 and dark error rose by 0.002. Enabling the separate shadow reduced lower arc error from 0.427 to 0.129 in each appearance. It raised dark overlap error from 7.783 to 7.795. The shadow remains opt-in.

The [first experiment](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/group-reflection/stripes.json) reduced color error but created a second edge where opposing colors met. On WGSL the worst stripe displacement error against SwiftUI climbed from 2.375 to 3.875 pt. The revised shader measures color variance in the existing blur samples. As variance rises it softens the refracted color and reduces the reflection. The peak fell to 2.367 pt. Rim color and motion errors improved over the original shader for all 16 combinations of pattern, orientation and appearance. On [Metal](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/metal-motion/reflection/stripes.json) the peak measured 2.373 pt. The replay now checks mean error below 0.31 pt, mean error in the outer 2 pt below 0.8 pt and peak error below 3 pt.

The [Linux software Vulkan run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/group-reflection/regions/summary.json) matched all 372 offscreen comparisons, including 36 with custom finishes. The Mac used an Apple paravirtual GPU. Neither run measures presentation on physical hardware.

### Color through overlapping toolbars

When the front toolbar sampled the glass behind it, warm highlights on a launch tower faded toward gray. The SwiftUI overlap retained more of the bright colors in Aqua and more of the dark colors in Dark Aqua. Increasing blur alone made the light result worse.

The [Metal](../patches/gpui-0.2.2-glass-group-color.patch) and [portable](../shaders/glass.wgsl) shaders measure how brightness and color vary together across the nine existing blur samples. This lets the glass favor the brighter or darker colors of the backdrop without another texture read. The adjustment fades on vivid fields and where opposing colors meet. It is limited to 0.08 per channel. The interior also filters detail over at least one logical point. Both adjustments start 2 pt inside a Regular group and reach full strength at 3 pt. The outer rim of the isolated toolbar and all 966 standalone button samples stayed pixel-identical.

We compared the [previous](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/metal-motion/reflection/layers.json) and [revised](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/metal-motion/color/layers.json) Metal renders against the same SwiftUI captures at 0, 32 and 64 pt. Each entry is mean absolute RGB error out of 255 inside the overlap, averaged over both paint orders. The green foreground square is excluded. The photos informed the tuning.

| Background | Light before → after | Dark before → after |
| --- | ---: | ---: |
| Coffee | 5.776 → 5.710 | 6.298 → 6.215 |
| Cat | 4.797 → 4.783 | 5.304 → 5.328 |
| Launch | 13.810 → 9.568 | 11.747 → 8.003 |
| All three | 8.128 → 6.687 | 7.783 → 6.516 |

Launch improved at each position in both orders. On that photo the error in the *difference* between paint orders rose from 11.213 to 11.388 in light mode and 6.910 to 6.993 in dark mode. Across all three photos it fell from 9.318 to 9.245 and 6.890 to 6.771. On the [moving single toolbar](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/metal-motion/color/toolbar.json), face motion error over the coffee photo fell from 2.956 to 2.783 and 3.573 to 3.384. Text motion error rose from 2.395 to 2.403 and 3.343 to 3.348. The [peak stripe error](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/metal-motion/color/stripes.json) held at 2.373 pt.

#### Both paint orders in motion

The [Mac replay](https://github.com/cloakyard/glassloom/actions/runs/49081974746) used GPUI’s glass and solid quad shaders in a single Metal command buffer per view. Each scene moved by 2 pt per step through 33 positions. The gap inside each toolbar went from 8 pt to −8 pt, then to 32 pt and back to 8 pt. We rendered the launch tower, Camera and raster text in both appearances. At each position we drew the two isolated groups and both orders, with and without shadows.

On the return trip we read each group back separately and painted its symbols on the CPU before drawing the next. All 1,584 views matched exactly. The [stored crossings](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/metal-motion/color/travel.json) show a mean change of 0.028–0.038 inside the overlap when enabling shadows. The largest change was seven channel levels over light text. The shadow remains opt-in. These are offscreen samples on an Apple paravirtual GPU. Only the three fixed photo positions have corresponding SwiftUI captures.

The [portable replay](../scripts/check_wgsl.py) checks the 792 stacked views per shader against Metal, including the return-tested symbols and shadow settings. On [Mesa software Vulkan](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/group-color/travel.txt) the largest mean pixel errors in any one view were 2.151 at the crossing and 2.584 inside the overlap for both WGSL and translated HLSL. The separate [Linux GPUI run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/group-color/regions/summary.json) matched all 372 comparisons of rendering paths. Physical hardware and a matched display recording of the moving stack remain open.

### Diffusion at the group edge

The [shared profile](integration.md#measure-group-refraction) can soften fine detail on the inward ray and spread the reflected color up to 2 pt inside the silhouette. The shader compares the broad reflected and refracted colors. It suppresses the spread where opposing hues meet and keeps a narrower highlight over neutral text. The setting requires refraction and leaves standalone buttons alone.

We compared `group.edge.diffusion=0` and `1` in the [2× Metal replay](https://github.com/cloakyard/glassloom/actions/runs/49471606712) on an Apple Paravirtual device. The default matched the previous Metal readbacks pixel for pixel. The [results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/metal-motion/diffusion/results.json) use mean absolute sRGB error out of 255 against SwiftUI. The change columns compare the RGB differences between consecutive presented steps. We exclude gaps in the reference recording. These scenes informed the tuning.

| Moving backdrop | Adjacent pairs | Outer rim | Rim change | Upper highlight | Highlight change |
| --- | ---: | ---: | ---: | ---: | ---: |
| Light text | 126 | 8.256 → 8.181 | 2.963 → 2.894 | 4.668 → 4.666 | 3.294 → 3.183 |
| Light photo | 124 | 9.349 → 8.759 | 3.143 → 2.958 | 11.103 → 9.892 | 3.475 → 3.166 |
| Dark text | 122 | 6.715 → 5.718 | 3.837 → 3.664 | 9.022 → 7.241 | 5.585 → 5.232 |
| Dark photo | 128 | 8.245 → 8.062 | 3.122 → 3.000 | 10.584 → 9.972 | 4.316 → 4.072 |

The measured face and exterior shadow stayed identical. The [portable replays](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/README.md#group-edge-diffusion) agreed on the direction of both rim measurements. Light text highlights barely changed. On the separate horizontal and vertical stripe patterns the mean displacement error fell in both appearances, while the worst individual error grew from 2.373 to 2.408 pt.

For the three stacked photos above, mean error in the difference between paint orders rose from 9.245 to 9.403 in light mode and fell from 6.771 to 6.559 in dark mode. Average overlap error moved from 6.687 to 6.711 and 6.516 to 6.496 respectively. Diffusion stays opt-in. A new moving stack on a physical Mac would test whether this tradeoff persists on unseen content and a real display.

### Input and animation on the Mac display queue

In the [Mac 27.3.1 replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/mac-0.3/button/order.json), the same two regressions appeared in the window pixels and in the Metal presentation times. A newer transaction reached the display first and an older command buffer followed it. Tracking just the first appearance of each position missed the backward step. We now check adjacent observations as well. Distinct steps at one Metal timestamp leave their order unresolved.

The [new input path](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/ordered-input/README.md) wakes the existing GPUI queue after a change. Further input can replace the pending state until the draw starts. A successful input draw installs a receipt for the scene in that window. While it is outstanding, three-drawable windows can hold up to two animation-only ticks. New dirty state, required presentation and explicit application callbacks still run. A late receipt cannot complete the next scene or another window.

The [wheel study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/ordered-input/README.md) illustrates why this distinction matters. Deferring explicit callbacks delivered every requested position but limited three of four runs to 40 changes per second. The application used the callback to enqueue the next wheel event. Letting it run restored 119–120 distinct changes per second at 120 Hz. The update-to-display p95 was still about 40 ms.

The [next comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/ordered-repeats/README.md) kept the receipt across retries of an unchanged scene. A positive Metal timestamp stopped 1,846 of 1,853 redundant submissions after wheel input. Both builds displayed every measured position. This change leaves the active delay largely intact. At 120 Hz the median trial p95 was 8.02 ms waiting for a drawable and 30.29 ms from GPU completion to display. An event could spend another refresh period waiting for the handler to run. Include that wait when testing alternatives.

In the [idle comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/confirmed-input/README.md) Metal skipped the first attempt at 12 of 36 final positions. Every one of those recovered on the second submission. Retrying at the first available tick after a zero timestamp reduced the median delay for that subset, but raised the median for the whole set and increased work by 55 submissions. The experimental change stays out of the preview.

### Brick redraw order on the display

The [original dark Brick recording](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/exposure/reordered/) contains 96 ordered wheel events, handler receipts and view updates. The window stream captured 93 distinct steps. At 1,130.453, 1,139.263 and 1,149.005 ms it showed steps 59, 58 and 59. Each entire 224 × 80 crop matched the same position on the outward leg byte for byte. That run recorded only the window, so the presentation order on Metal remains unknown for that incident.

We repeated four 48 pt reversals in each appearance per schedule on macOS 27.2.1 at 2×. Two ScreenCaptureKit streams recorded the same button simultaneously, one from the window and one from a display filter limited to the fixture. The GPUI probe also traced scene offsets, transaction flags and Metal presentation timestamps. Each row counts distinct steps across eight trials, with 768 requested. Latency uses the first observation of each step. [Paired results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/paired/brick/results.json)

| Schedule | Window | Filtered display | Metal | Median input to display stream | Returns to zero |
| --- | ---: | ---: | ---: | ---: | ---: |
| SwiftUI | 744 | 762 | — | 17.08 ms | 8/8 |
| GPUI default | 765 | 766 | 768 | 25.11 ms | 8/8 |
| GPUI with layer request | 762 | 758 | 764 | 16.58 ms | 8/8 |

In the [fourth dark layer trial](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/paired/brick/dark/layer/brick-4/timeline.json), GPUI encoded all 96 steps in order. Metal and the filtered display showed two backward jumps. The window stream caught only the first. In both cases a new AppKit transaction presented before an older display-link repeat. Metal then presented that older frame about one refresh later.

| Steps in presentation order | Drawable IDs | Time between encodes | Time until older frame appeared |
| --- | --- | ---: | ---: |
| 52 → 51 | 1237 → 1236 | 2.069 ms | 8.337 ms |
| 71 → 70 | 1281 → 1280 | 1.648 ms | 8.335 ms |

Every independent final screenshot showed zero. The default schedule and SwiftUI kept their observed steps in order. Keep the layer request opt-in. A candidate fix needs to preserve ordering across both presentation paths and still reach the final position after idle.

### One Metal presentation path

Can we keep the extra layer request without showing an old frame after a new one? The [fixed-window probe](../patches/gpui-0.2.2-glass-queued.patch) keeps the same wheel events, layer invalidations and display-link repeats. For the queued schedule only, GPUI submits both kinds of draws through Metal command buffers. The existing layer schedule presents AppKit updates inside transactions and uses command buffers for repeats. The probe leaves the live resize path alone.

We replayed the 48 pt Brick reversal on the same M2 Max Mac with macOS 27.2.1 at 2×. SwiftUI ran first in each appearance. GPUI ran in [reverse order](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/queued/reverse/results.json) with the queued schedule first, then in [forward order](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/queued/forward/results.json) with the default first. Two earlier attempts lost the key window and were excluded. A background Cargo build overlapped part of the reverse run. Treat these timings as observations under the recorded conditions. Each schedule received 768 events per order across four trials in each appearance. The times below measure the first observation of each distinct step from local wheel dispatch.

| GPUI launch order | Schedule | Window steps | Display steps | Metal steps | Median to display | Median to Metal |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Default first | SwiftUI | 760 | 758 | — | 16.99 ms | — |
| Default first | GPUI default | 768 | 768 | 768 | 27.21 ms | 34.57 ms |
| Default first | Layer request | 757 | 750 | 757 | 16.92 ms | 24.36 ms |
| Default first | Queued | 766 | 768 | 768 | 24.40 ms | 31.65 ms |
| Queued first | SwiftUI | 762 | 763 | — | 16.76 ms | — |
| Queued first | GPUI default | 768 | 768 | 768 | 29.27 ms | 36.48 ms |
| Queued first | Layer request | 754 | 746 | 754 | 17.02 ms | 24.41 ms |
| Queued first | Queued | 764 | 767 | 768 | 24.87 ms | 32.40 ms |

All 64 trials ended at zero. With the existing layer request, Metal and the window recording showed four backward steps. Two occurred on the outward leg in [dark mode](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/queued/forward/dark/layer/brick-3/timeline.json) (34 → 33 and 42 → 41). The other two occurred on the return in light mode ([93 → 92](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/queued/forward/light/layer/brick-4/timeline.json) and [58 → 57](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/queued/reverse/light/layer/brick-2/timeline.json)). The display capture missed the last inversion. In every case, a transaction overtook an older display-link frame by 8.33–8.34 ms. The issue can occur before a direction change.

The queued probe made all 1,536 layer requests with zero transaction draws. Metal presented every requested step in order. The filtered display captured 1,535 steps and the window captured 1,530. Default GPUI and SwiftUI also preserved the observed order. Display capture timestamps and Metal presentation callbacks are separate measurements. The queued probe’s median display delay was 2.8–4.4 ms below default GPUI and 7.4–8.1 ms above SwiftUI. Keep the default unchanged. The next study tests sustained motion and the first event after idle. Resize synchronization and window recovery still need testing. The original single-stream incident still has no Metal trace.

### Queued scrolling after idle

Does the first reverse step appear after two seconds without input? We opened 32 fresh windows on the same 2× M2 Max Mac. Each received 384 one-point wheel events over stripes, held for two seconds, returned 48 points and stayed open for two more seconds. We recorded the window and the filtered display simultaneously. SwiftUI ran first in every group. In [forward order](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/queued/restart/forward/results.json) GPUI started with its default at 60 Hz requested. In [reverse order](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/queued/restart/reverse/results.json) the queued probe ran first among GPUI schedules at 120 Hz requested. Both orders covered both rates and appearances. Attempts that lost focus were excluded. Background build and Linux test activity overlapped parts of the experiment.

Each row combines four windows. The last column gives the two run medians from local event dispatch to the first filtered display sample for each observed step. Missing samples can reflect capture cadence. They do not establish a dropped frame.

| Requested rate | Schedule | Window steps / 1,728 | Display steps / 1,728 | Positive Metal steps / 1,728 | Display delay, forward / reverse |
| --- | --- | ---: | ---: | ---: | ---: |
| 60 Hz | SwiftUI | 1,724 | 1,716 | — | 24.90 / 24.89 ms |
| 60 Hz | GPUI default | 1,728 | 1,728 | 1,720 | 24.93 / 24.90 ms |
| 60 Hz | Layer request | 1,727 | 1,694 | 1,711 | 24.91 / 24.90 ms |
| 60 Hz | Queued | 1,728 | 1,728 | 1,720 | 24.90 / 24.90 ms |
| 120 Hz | SwiftUI | 1,577 | 1,536 | — | 24.52 / 24.27 ms |
| 120 Hz | GPUI default | 1,581 | 1,581 | 1,716 | 30.55 / 24.93 ms |
| 120 Hz | Layer request | 1,583 | 1,580 | 1,711 | 21.93 / 21.92 ms |
| 120 Hz | Queued | 1,592 | 1,590 | 1,716 | 31.48 / 31.12 ms |

All windows reached 384 pt before restarting and 336 pt at rest. No stream reversed step order. Both captures showed the first return step in all eight queued trials. The first positive Metal timestamp corresponded to step three at 60 Hz and step four at 120 Hz. Relying on Metal alone would miss visible movement. At 120 Hz, the queued display medians exceeded SwiftUI’s by 6.8–7.0 ms.

The live checks still flagged late submissions in 10 of 24 GPUI windows, including four of eight queued windows. The latest encoding finished 1,008.006 ms after the last event. Across GPUI schedules, rates and capture streams, 12 appearance and offset pairs in the forward run and six in the reverse run had unequal crops. The maximum difference was one level per RGB channel. The largest affected area was 1,738 pixels in a 224 × 80 crop. Both light SwiftUI streams differed from the final still by 4.933/255 in every light trial, above the 3/255 limit. Both dark streams matched. Keep the current scheduler and treat optical comparisons in light mode as provisional.

### Button settling and capture differences

The [first run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/settle/results.json) and [repeat](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/settle/repeat/results.json) held the same disabled Large button still before and after 384 local wheel events at a requested 60 Hz. The [driver](../reference/interaction/ButtonReplay.swift) sampled the latest complete ScreenCaptureKit frame alongside an independent screenshot. It then stopped the stream, took another screenshot, started a new stream and requested a redraw without changing the model. The comparison uses a common interior mask that excludes text in all three fixtures. Values are mean absolute RGB differences out of 255.

| Window capture | Before scrolling | At 80, 300 and 1,000 ms or later | Restarted stream | After redraw request |
| --- | ---: | ---: | ---: | ---: |
| SwiftUI, light | 4.112 | 4.885 | 4.885 | 4.885 |
| SwiftUI, dark | 0 | 0 | 0 | 0 |
| GPUI, both appearances and schedules | 0 | 0 | 0 | 0 |

Both runs gave the same scores. The light SwiftUI stream was brighter even before motion. Its last complete frame arrived at a presentation timestamp about 20 ms after input. The new stream produced a fresh frame at the correct 384 pt offset with the same difference. Requesting another SwiftUI update produced no additional complete frame. The exposed chart agreed exactly and the independent stills matched the still after stopping capture. Waiting longer or restarting the stream did not resolve the difference.

The repeat also used a display filter that included only the fixture window and cropped the button. The stream and screenshot differed by 4.798 in light SwiftUI, 0.228 in dark SwiftUI and zero in GPUI. Changing filters altered the light stream by 0.006 and the still by 0.126. This isolates a difference between capture paths on this Mac. Neither path establishes what the physical display showed. Keep the limit below 3 and the light interior calibration provisional.

#### Short scroll reversals

Each run also compared 12 Brick reversals per appearance and schedule. Each burst moves 8 pt out and back in 1 pt steps, with 8, 12 or 16 ms requested between inputs. After 300 ms the driver takes a stream sample and an independent still, requests a redraw, then samples the stream again. The final view, stream and still all reached zero in 144 of 144 bursts across both runs, including 48 using the optional layer request. This shorter test did not reproduce the [earlier one-point miss](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/stripes/stale-layer/brick/). The [verifier](../scripts/verify-button-settle.py) also replays that failure as a control. Both retained images must still register at one while the view and handler report zero.

Run `./scripts/compare-button --settle` with a key 2× window and standard display settings. The additional filtered display sample runs only with existing screen capture access. A fresh run writes its measurements before returning a failure for any miss. Regrade both archived runs with `python3 scripts/verify-button-settle.py evidence/interaction/button/scroll/settle --check-recorded` and the same command with `/repeat` appended to the directory. Each lossless image strip stores the stream crops in timeline order, then the independent stills. The [long reversal](#metal-presentation-after-a-scroll-reversal) adds Metal timestamps.

### Metal presentation after a scroll reversal

The [first run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/presentation/results.json) and [reverse-order repeat](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/presentation/repeat/results.json) used the same 48 pt Brick excursion as the earlier miss. Each appearance and schedule ran four times per order on the same 2× M2 Max Mac. The driver sent 96 local wheel events per trial, waited 100 ms at the turn and kept recording for at least 1.35 s after returning to zero. The repeat swapped the GPUI schedules. SwiftUI ran first both times.

The opt-in [observer](../patches/gpui-0.2.2-glass-presentation.patch) reads the position of the single image sprite in the encoded GPUI scene. Before submission the [driver](../reference/interaction/ButtonReplay.swift) registers Metal command completion and drawable presentation callbacks. It records transaction mode, drawable ID, GPU completion and presentation time. A zero presentation time means Metal skipped that drawable. An absent callback is counted separately. The [verifier](../scripts/verify-button-presentation.py) independently registers the exposed Brick pixels in every complete window frame and the final screenshot. It counts each outward and return step separately, collapsing repeats of the same position.

| Schedule | Stream positions out of 768 | Median to stream | Metal positions out of 768 | Median to Metal | p95 to Metal |
| --- | ---: | ---: | ---: | ---: | ---: |
| SwiftUI | 761 / 764 | 15.2 / 14.7 ms | — | — | — |
| GPUI default | 768 / 768 | 27.5 / 29.8 ms | 768 / 768 | 36.6 / 38.6 ms | 43.7 / 44.8 ms |
| GPUI layer request | 732 / 740 | 14.7 / 15.1 ms | 732 / 740 | 24.4 / 24.4 ms | 35.3 / 35.3 ms |

Each pair gives the first run followed by the repeat. Delays start at local event dispatch and include only observed steps. The SwiftUI fixture exposes window capture timestamps only. The Metal column uses each drawable’s reported presentation time. These measurements exclude hardware input latency and do not establish physical scanout time. They are separate from the release benchmark for frame duration.

Both GPUI schedules evaluated and encoded every requested step. Every traced command buffer completed and every presentation handler returned. Default GPUI lost one redundant drawable across both orders and presented all 1,536 distinct steps. The layer request lost 559 drawables and 64 distinct steps. In the first order three steps appeared only in the capture and three only in the Metal trace, despite equal totals. Capture alone cannot identify every presented position.

All 48 trials ended at zero in the last view, stream and still, including all 32 GPUI trials in the encoded scene and on Metal. The [earlier one-point miss](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/stripes/stale-layer/brick/) predates the observer. Its cause remains unknown. Leave the normal scheduler in place. The [repeat scheduling experiment](#deferring-repeated-presentations) compares both speed and position coverage.

### When to retry a skipped input

On macOS 27.3.1 (26C91), M2 Max, 2×, use `scripts/compare-button --isolated --pulses --ordered` with a foreground window. Compare the layer probes at `c46aff138` and `67c3edb94` on stripes with ordered wheel input. We ran Dark 120 Hz with the original first and Light 60 Hz in reverse order. Each launch recorded 384 continuous moves followed by nine pauses with 17 input positions.

Moving the retry one tick earlier shortened median time to re-encoding from 31.11 to 21.97 ms at 120 Hz and from 30.98 to 21.97 ms at 60 Hz. First retries reaching the display fell from 17/18 to 9/18. Submissions during the pauses rose from 70 to 79. All 18 final positions appeared in both builds. Recovery p95 was 57.48 → 57.47 ms at 120 Hz and 57.73 → 65.76 ms at 60 Hz. With nine pauses per condition this percentile is the slowest pause.

Continuous input-to-presentation p95 was 24.16 → 24.16 ms at 120 Hz and 24.40 → 24.14 ms at 60 Hz. All 315 and 384 common crops matched exactly. Keep the original retry timing. This targeted comparison leaves the full-window performance budgets open.

### Deferring repeated presentations

GPUI normally resubmits a clean scene for one second after input to keep the display active. The [experimental patch](../patches/gpui-0.2.2-glass-repeats.patch) defers only these speculative repeats for the first 32 ms after each input. A new wheel event restarts the interval. Dirty scenes and explicit presentation requests still run immediately. Only the instrumented Mac probe opts in. The ordinary library and the public layer request keep their current behavior.

The [first run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/deferred/results.json) and [reverse-order run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/deferred/repeat/results.json) used the same 48 pt Brick reversal, 96 local wheel events and two appearances. SwiftUI ran first. The three GPUI schedules then ran in opposite orders. Each value below covers eight trials per order. Times start at local dispatch and cover observed steps only.

| Schedule | Stream positions out of 768 | Median to stream | Metal positions out of 768 | Median to Metal | p95 to Metal |
| --- | ---: | ---: | ---: | ---: | ---: |
| SwiftUI | 759 / 761 | 15.0 / 15.3 ms | — | — | — |
| GPUI default | 767 / 768 | 28.5 / 29.6 ms | 768 / 768 | 37.5 / 38.5 ms | 45.4 / 45.1 ms |
| Layer request | 728 / 750 | 14.4 / 15.1 ms | 736 / 750 | 24.4 / 24.4 ms | 35.3 / 35.4 ms |
| Layer request with deferred repeats | 765 / 762 | 14.5 / 13.8 ms | 767 / 763 | 24.9 / 24.4 ms | 29.5 / 29.4 ms |

The [verifier](../scripts/verify-button-presentation.py) found 831 and 876 repeat submissions within 32 ms of an event under the existing layer request. The experimental schedule eliminated those early repeats in both orders. Missed Metal positions fell from 50 to six across 1,536 requested steps per schedule. The default still delivered every position. All 64 trials returned to zero, including the independent stills. These results apply to this input cadence and this Mac. They do not explain the older one-point miss. The [longer sweeps](#sustained-input-and-idle-redraws) exposed a failure that these short reversals missed.

### Sustained input and idle redraws

**Keep the standard scheduler.** The 32 ms delay improved short reversals but left a frozen image in six of eight longer trials. Removing speculative repeats altogether froze five of eight. Both experiments use the optional layer request and are confined to the instrumented Mac probe.

The [first recording](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/sustained/results.json) requested 60 then 120 Hz. The [repeat](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/sustained/repeat/results.json) reversed both the rates and the GPUI schedules. SwiftUI ran first in each appearance. Each schedule used one key window per appearance on the 2× M2 Max Mac running macOS 27.2.1 (26B131). The [driver](../reference/interaction/ButtonReplay.swift) sent 384 local wheel events per sweep. Each requested a 1 pt shift of the grayscale chart behind a disabled Large button. We observed two seconds without input, stopped the stream and took a separate window screenshot. The [verifier](../scripts/verify-button-presentation.py) identified the chart position from pixels outside the glass.

Each rate column counts distinct positions across four sweeps, out of 1,536. The final column counts sweeps that reached 384 pt at every observed stage. SwiftUI exposes view, stream and still measurements. GPUI adds encoded scenes and Metal presentation timestamps.

| Schedule | 60 Hz stream | 60 Hz Metal | 120 Hz stream | 120 Hz Metal | Correct stops |
| --- | ---: | ---: | ---: | ---: | ---: |
| SwiftUI | 1,531 | — | 1,391 | — | 8/8 |
| GPUI default | 1,528 | 1,530 | 1,433 | 1,532 | 8/8 |
| Layer request | 1,536 | 1,510 | 1,373 | 1,476 | 8/8 |
| Layer with 32 ms delay | 117 | 117 | 689 | 752 | 2/8 |
| Layer without repeats | 696 | 697 | 689 | 741 | 3/8 |

Seven of the eight experimental 60 Hz sweeps stopped between 15 and 181 pt. All seven averaged 51.87 events/s. The final view and encoded scene reached 384 pt. Every command buffer completed, but subsequent drawables returned zero presentation time. The stream and independent still agreed with the last presented position. Compare the [dark SwiftUI stop](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/sustained/dark/swiftui/60/return.crop.png) with the [15 pt stop](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/sustained/dark/deferred/60/return.crop.png). The measurements locate the failure after encoding. They do not establish why presentation stopped.

All four experimental 120 Hz sweeps that ran **after** a freeze began on the stale chart and presented no new drawable. All four that ran **first** reached 384 pt. The table includes these carryovers. They cannot establish an independent 120 Hz failure. The [fresh window comparison](#fresh-windows-and-layer-requests) separates those two factors.

At 120 Hz requested, SwiftUI received 119.93–119.98 events/s and default GPUI received 108.62–111.96. Default GPUI presented 3,062 of 3,072 steps overall. The layer request presented 2,986 and cut median dispatch-to-Metal delay from about 40 to 30–33 ms for observed positions. Capture timing and Metal presentation measure different stages. Neither establishes physical input latency or panel refresh rate.

In the first second after the last event, default GPUI encoded the endpoint another 109–119 times per sweep. The layer request added 108–118 repeats, the delay added 111–116 and disabling repeats added zero. Across 32 GPUI sweeps, 13 had one extra submission just past one second. The last was at 1,014.34 ms. The verifier flags these boundary crossings separately from incorrect stops. The keep-alive decision precedes encoding.

Registered GPUI crops were identical at shared positions within each rate, order and appearance. There were no shared moving positions across all four GPUI schedules in the contaminated 120 Hz sweeps. The light SwiftUI stream still differed from its independent screenshot by 4.885/255 inside the button, above the 3/255 limit. Dark SwiftUI and both GPUI appearances matched their stills. Offline reproduction includes these failures.

### Fresh windows and layer requests

In the [isolated replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/isolated/results.json), every requested rate, redraw schedule and appearance started in a fresh process. The [verifier](../scripts/verify-button-presentation.py) checked 28 distinct process IDs, sequential host-clock intervals and a zero starting position in each window. Each trial received 384 local wheel events on the same 2× M2 Max Mac running macOS 27.2.1 (26B131), followed by two seconds without input. Every layer trial recorded 384 accepted requests. The other trials recorded none. This run used one order, 60 then 120 Hz, with SwiftUI first and each GPUI policy tested without the layer hint before testing it with the hint.

Each position count covers both appearances, out of 768 requested steps. The final column checks 384 pt at all measured stages in each of four trials. SwiftUI exposes capture timestamps only.

| Schedule | 60 Hz stream | 60 Hz Metal | 120 Hz stream | 120 Hz Metal | Correct stops |
| --- | ---: | ---: | ---: | ---: | ---: |
| SwiftUI | 765 | — | 698 | — | 4/4 |
| GPUI default | 765 | 767 | 711 | 765 | 4/4 |
| Layer request | 767 | 765 | 689 | 736 | 4/4 |
| 32 ms delay alone | 768 | 768 | 707 | 765 | 4/4 |
| 32 ms delay with layer request | 76 | 76 | 690 | 743 | 2/4 |
| No repeats alone | 768 | 768 | 710 | 766 | 4/4 |
| No repeats with layer request | 558 | 559 | 693 | 734 | 3/4 |

**The three freezes occurred at 60 Hz requested, only when altered repeats coincided with layer requests.** The delayed pair stopped at [61 pt in light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/isolated/light/deferred/60/return.crop.png) and [15 pt in dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/isolated/dark/deferred/60/return.crop.png). Disabling repeats with a layer request stopped at [175 pt in light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/isolated/light/updates/60/return.crop.png). The last 439, 485 and 209 submissions respectively had zero presentation timestamps. All command buffers completed, all callbacks returned, and the final independent still agreed with the last presented position in each case. The three affected runs averaged 51.87 events/s. Every independently launched 120 Hz trial reached 384 pt.

Without a layer request, disabling speculative repeats eliminated idle submissions and presented 1,534 of 1,536 positions. Median dispatch to Metal presentation was 32.7–32.8 ms across the two requested rates, compared with 40.1–40.2 ms by default. At 120 Hz requested, the no-repeat trials actually averaged 114.58 and 117.25 events/s, default GPUI averaged 110.72 and SwiftUI averaged 119.99. These times describe the observed positions on one Mac. The rates differ and the order was fixed.

The verifier also flagged six trials with one submission just beyond one second, the latest at 1,008.15 ms. The light SwiftUI capture discrepancy remained 4.885/255 at both rates. Keep the standard scheduler. [Scrolling after idle](#scrolling-after-idle) tests the reverse schedule order and the first frames of a second scroll. The observation narrows the failure conditions without identifying a compositor cause.

### Scrolling after idle

The [reverse-order replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/restart/results.json) launched 28 fresh processes on the 2× M2 Max Mac. SwiftUI ran first, followed by the six GPUI schedules in reverse order. Each appearance ran at 120 Hz requested before 60 Hz. Each trial moved the chart 384 pt, waited at least two seconds without input and moved back 48 pt. The [driver](../reference/interaction/ButtonReplay.swift) stopped the input display link during the pause and dispatched the first reverse event on the first callback of a fresh link. Window recording continued throughout. We took the independent screenshot after two more seconds at rest.

The [verifier](../scripts/verify-button-presentation.py) uses the first reverse event to distinguish positions visited twice. Repeated images of the stationary chart earn no movement credit. Each count below covers 96 requested return positions across two appearances. The first Metal step is numbered from one for the first event after idle, in light / dark order. A dash means no presentation was observed or the SwiftUI fixture exposed no Metal trace.

| Schedule | 60 Hz capture | 60 Hz Metal | First step | 120 Hz capture | 120 Hz Metal | First step |
| --- | ---: | ---: | --- | ---: | ---: | --- |
| SwiftUI | 96 | — | — | 83 | — | — |
| GPUI default | 95 | 92 | 3 / 3 | 91 | 90 | 4 / 4 |
| Layer request | 96 | 89 | 3 / 3 | 84 | 83 | 5 / 5 |
| 32 ms delay alone | 96 | 92 | 3 / 3 | 89 | 89 | 4 / 4 |
| 32 ms delay with layer request | 0 | 0 | — / — | 85 | 84 | 4 / 5 |
| No repeats alone | 96 | 92 | 3 / 3 | 90 | 90 | 4 / 4 |
| No repeats with layer request | 0 | 0 | — / — | 87 | 88 | 5 / 4 |

**All 24 GPUI trials encoded the first reverse step. None presented it in the Metal trace.** Window recordings included that step in 20 of 24 GPUI trials and three of four SwiftUI trials. The SwiftUI window first changed 22.5–29.6 ms after the first event, compared with 21.0–25.8 ms for default GPUI. The wait for the new display link to dispatch that event is separate. These window timestamps cannot establish physical display latency.

Without the layer request, disabling repeats removed 108–119 idle submissions per window. Across the four runs, both that schedule and default GPUI presented 22 of the first 32 steps and 182 of 192 return positions. Both reached 336 pt every time. The first changed Metal frame arrived after 57.7–66.0 ms with repeats disabled and 66.0–82.7 ms by default. The delivered event rates differed between trials. One run per condition cannot establish a speedup.

**Four windows froze before the pause and stayed frozen through all 48 reverse events.** All four combined altered repeats with a layer request at 60 Hz requested. With the delay, the final screenshots showed [14 pt in light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/restart/light/deferred/60/return.crop.png) and [123 pt in dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/restart/dark/deferred/60/return.crop.png). With repeats disabled they showed [244 pt in light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/restart/light/updates/60/return.crop.png) and [26 pt in dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/restart/dark/updates/60/return.crop.png). Each matched its last Metal presentation even though the app encoded 336 pt and all command buffers completed. Across both launch orders, seven of eight trials with these combinations froze. The other 24 windows in this replay reached 336 pt.

The verifier also flagged 11 trials with a submission just beyond one second after the reverse scroll, the latest at 1,009.76 ms. The light SwiftUI window capture differed from the independent still by 4.933/255 at both rates. Keep the default redraw behavior. The [single-event study](#single-wheel-events) tests how much of the loss persists when the next input is delayed.

### Single wheel events

We replayed [108 bursts in 12 fresh windows](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/pulses/results.json) on the same 2× M2 Max Mac running macOS 27.2.1. Each appearance and requested rate (60 and 120 Hz) had one SwiftUI window, one default GPUI window and one GPUI window with repeat submissions disabled. Neither GPUI schedule requested an extra layer redraw.

The [driver](../reference/interaction/ButtonReplay.swift) scrolled 384 pt, then started each burst after at least two seconds without input. Each event moved the chart back one point. Pairs used the next available display callback or waited at least 25, 50 or 100 ms before dispatching the second event. After a single unpaired event, the same four gaps ran in reverse order. The final target was 367 pt. The nine bursts in each window shared a process and a continuous recording.

Each table entry counts **before / late / missing** across eight pairs. Before means the first position appeared before the second event. Late means it appeared at or after that event. Missing means the trace skipped that position during the observation interval. Actual spacing comes from the local AppKit event times across all three schedules. A single event can appear in the window capture even when its drawable returns a zero Metal timestamp.

| Minimum gap | Actual spacing | SwiftUI capture | GPUI capture | No repeats capture | GPUI Metal | No repeats Metal |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Next callback | 8.3–16.7 ms | 0 / 5 / 3 | 0 / 8 / 0 | 0 / 8 / 0 | 0 / 0 / 8 | 0 / 0 / 8 |
| 25 ms | 29.6–34.1 ms | 7 / 1 / 0 | 8 / 0 / 0 | 7 / 1 / 0 | 0 / 2 / 6 | 0 / 0 / 8 |
| 50 ms | 51.1–66.7 ms | 8 / 0 / 0 | 8 / 0 / 0 | 8 / 0 / 0 | 3 / 5 / 0 | 0 / 0 / 8 |
| 100 ms | 100.5–126.9 ms | 8 / 0 / 0 | 8 / 0 / 0 | 8 / 0 / 0 | 8 / 0 / 0 | 0 / 0 / 8 |

**A second event explains only part of the missing motion.** With the default scheduler, Metal skipped all eight first positions on consecutive callbacks. At a minimum interval of 50 ms it reported all eight, five of them after the next event. At 100 ms all eight appeared before the second event. Both GPUI schedules encoded the first position before the second input in every pair.

**The unpaired event also depended on repeat submissions in the Metal trace.** All four SwiftUI window recordings showed the single step in 25.7–34.8 ms. Default GPUI window recordings showed it in 21.0–25.2 ms. Metal first reported the position in 65.9–70.7 ms, on the fourth submission at 60 Hz requested and the fifth at 120 Hz. Across all nine bursts per window, every one of the 22 first positions that Metal reported with default scheduling came from submission four or five. The original drawables had zero presentation timestamps.

With repeats disabled, all 36 first positions appeared in GPUI window recordings and none had a positive Metal timestamp. Metal reported 24 of 36 resting positions. It missed the single event and both consecutive-callback endpoints in each window. The last positive timestamp corresponded to 369 pt in all four runs. Yet the final window recording and independent screenshot both showed 367 pt in [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/pulses/light/updates-direct/60/return.crop.png) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/pulses/dark/updates-direct/120/return.crop.png) at both rates. All command buffers completed and all callbacks returned. These measurements cannot establish which frame reached the physical panel.

Keep GPUI’s default redraw behavior. All 36 default resting positions had positive Metal timestamps. The [verifier](../scripts/verify-button-presentation.py) still flagged three final submissions after one second, the latest at 1,001.24 ms. The two light SwiftUI window recordings differed from their final screenshots by 5.173/255. The [paired capture study](#window-and-display-capture) repeats the isolated movement with and without a second stream.

### Window and display capture

The [matched study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/display/results.json) repeated the isolated 376 to 375 pt movement in 12 fresh processes on the same M2 Max Mac at 2×. We compared SwiftUI, default GPUI and GPUI with repeats disabled at 60 and 120 Hz requested in light and dark appearances. No schedule requested a layer redraw. The [driver](../reference/interaction/ButtonReplay.swift) reset the chart and moved it to 376 pt with one setup event before each trial. This removes the long approach scroll from the earlier experiment.

Each process ran four trials. At 60 Hz we recorded the window alone, then both streams twice, then the window alone again. At 120 Hz we reversed the roles. The second stream used a display filter restricted to the fixture window and the 112 × 40 pt button crop. Both streams requested up to 120 frames/s. They were active for two seconds before the one-point input and another two seconds afterward. We then stopped recording and took a separate window screenshot.

The [verifier](../scripts/verify-button-display.py) registers the stripes outside the button. A valid change requires a 376 pt baseline before dispatch and a 375 pt frame during observation. The frame timestamp and callback arrival both use the same host clock as input. The Metal trace is available only in GPUI.

**Every recording showed the one-point change.** All 48 window streams, all 24 paired display streams and all 48 independent screenshots ended at 375 pt. In the 16 trials with repeats disabled, every Metal command buffer completed, and every presentation callback returned a zero timestamp. That happened in all eight controls as well as all eight dual recordings. Adding the second stream did not resolve the disagreement. ScreenCaptureKit can supply an image without a corresponding positive drawable timestamp. Neither filter establishes the physical screen’s output.

Default GPUI produced a positive timestamp in all 16 trials. The first positive callback belonged to submission four in five trials and submission five in eleven. The time from dispatch to that timestamp ranged from 49.4 to 82.7 ms. Default GPUI submitted the scene 110–120 times per step. Thirteen final submissions crossed the one-second threshold, the latest at 1,008.5 ms.

**Recording both streams affected the observed timings in both directions.** Each cell below is the mean time to the first changed frame in two dual recordings minus the mean in two window-only controls, in milliseconds. Positive means later. The rate is the requested input display-link rate. SwiftUI supplies no Metal trace, and the no-repeat schedule had no positive Metal timestamps.

| Appearance | Rate | SwiftUI window | GPUI window | GPUI Metal | No repeats window |
| --- | ---: | ---: | ---: | ---: | ---: |
| Light | 60 Hz | -1.91 | -0.14 | +4.20 | +3.98 |
| Light | 120 Hz | -2.79 | -5.15 | -20.90 | +1.87 |
| Dark | 60 Hz | -0.68 | -3.43 | -16.66 | +3.92 |
| Dark | 120 Hz | -5.25 | -6.95 | -8.39 | -4.32 |

Across 24 paired trials, the filtered display timestamp minus the window timestamp ranged from −1.70 to +13.13 ms, with a median of +2.96 ms. For arrival at the recording callbacks, the median difference was −0.08 ms. Fourteen display buffers arrived before their frame timestamps. With two observations per setup and only one process per configuration, the timing shifts do not support a fixed overhead correction.

The two streams differed by at most 0.006/255 on the button face at rest. Light SwiftUI still differed from its independent screenshot by 5.047/255 in the window stream and 5.052/255 in the display stream, above the limit of 3. The live verifier flagged 37 trials across callback, idle submission and capture checks. The archive reproduces those failures.

Keep the default redraw behavior. The [adaptive redraw study](#adaptive-redraws) tests this approach with a fallback for missing callbacks.

### Adaptive redraws

The [probe-only patch](../patches/gpui-0.2.2-glass-adaptive.patch) lets the button experiment stop speculative repeats once a Metal callback confirms presentation of the current input. Dirty scenes, forced redraws and explicit presentation requests still take priority. Each step starts a new decision. A late callback from an earlier step cannot confirm the new one. The [driver](../reference/interaction/ButtonReplay.swift) stops unconfirmed repeats at the first scheduling check at least 120 ms after the first encoding. That experimental limit leaves headroom above the 82.7 ms maximum in the previous display study. The timeout control hides confirmations from the decision but preserves the real callbacks in the trace.

The [16 independent launches](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/adaptive/results.json) covered SwiftUI, default GPUI, adaptive GPUI and the forced timeout in both appearances at 60 and 120 Hz requested on the same 2× M2 Max Mac. We sent 384 one-point wheel events, immediately reversed for 48 more, waited two seconds and sent one final step on a fresh display link. Another two seconds passed before the independent screenshot. All 16 runs reached 336 pt on return and 335 pt after the isolated step. All GPUI command buffers completed and all callbacks returned.

Each schedule has four launches. The first two count columns include the initial submission and all repeats at the two resting positions. Total submissions also include motion. The last two columns count changes during the 432-event movement across all four runs, out of 1,728. A window stream and a positive Metal timestamp measure different things.

| Schedule | After reversal | Isolated step | Total submissions | Window changes | Metal positions |
| --- | ---: | ---: | ---: | ---: | ---: |
| SwiftUI | — | — | — | 1,650 | — |
| GPUI default | 467 | 468 | 3,595 | 1,666 | 1,728 |
| Stop on confirmation | 19 | 35 | 2,692 | 1,675 | 1,727 |
| Forced timeout | 60 | 59 | 2,760 | 1,662 | 1,725 |

**The adaptive probe reduced submissions at rest by 94.2%, from 935 to 54.** The reduction over the entire replay was 25.1%. These counts do not measure power or GPU time. All eight adaptive stops followed a positive callback for the same step. The [verifier](../scripts/verify-button-adaptive.py) checked callback arrival against each decision. All eight forced timeouts respected the 120 ms limit measured from encoding. None of these stops had a later submission of that step.

**One adaptive motion step was missing.** In [light at 120 Hz requested](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/adaptive/light/adaptive/120/timeline.json), the input handler received step 61. It was absent from view evaluation, encoding and presentation. The first adaptive stop occurred at step 432. In the dark timeout control, steps 112 and 304 were missing at view evaluation and step 1 was encoded without a positive timestamp. In dark mode at 120 Hz requested, the default and adaptive window recordings both missed the turn even though Metal recorded it.

The first isolated presentation took 66.1–91.0 ms with adaptive redraws and 49.4–82.6 ms by default. Requested 120 Hz motion delivered 106.0–108.2 events/s by default and 109.8–111.7 with the adaptive probe. The four default trials each crossed the one-second submission threshold at least once. Both light SwiftUI streams differed from the independent screenshot by 4.891/255 on the button face. The live verifier flagged nine trials across the timing, motion and capture checks.

The [reverse-order replay](#adaptive-redraws-in-reverse-order) checks whether these timing differences recur.

### Adaptive redraws in reverse order

We repeated all 16 launches with the same probe on the same Mac. At each appearance we requested 120 Hz before 60 Hz. SwiftUI still ran first at each rate, followed by the forced timeout, adaptive and default GPUI schedules. Every [reverse trial](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/adaptive/repeat/results.json) reached 336 pt after reversal and 335 pt after the isolated step. The live verifier flagged eight trials. Both light SwiftUI recordings again differed from the still by 4.891/255 on the face, all four default trials continued submitting past one second and six GPUI trials skipped motion steps. Some trials had multiple flags.

Each row covers four launches per schedule. Rest includes both stationary positions. Metal positions count moving steps with positive presentation timestamps out of 1,728 per schedule. The [comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/adaptive/orders.json) also records the window stream separately. SwiftUI showed 1,650 changes in the original order and 1,648 in reverse.

| Order | Default at rest | Adaptive at rest | Default Metal positions | Adaptive Metal positions |
| --- | ---: | ---: | ---: | ---: |
| Original | 935 | 54 | 1,728 | 1,727 |
| Reverse | 921 | 53 | 1,721 | 1,727 |

**Across both orders, submissions at rest fell 94.2%**, from 1,856 to 107. Including motion, submissions fell 25.6%, from 7,172 to 5,334. All 16 adaptive stops followed confirmation. The first stop in each adaptive trial occurred at step 432. The counts alone cannot establish a power saving.

**Short input intervals coincided with skipped view updates.** In the original light 120 Hz adaptive trial the handler received step 61 just 0.046 ms after dispatch. The next dispatch followed the first by 0.097 ms. In reverse, the gap was 8.340 ms and step 61 appeared at every stage. The new adaptive miss was [dark step 124 at 60 Hz requested](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/adaptive/repeat/dark/adaptive/60/timeline.json), followed by a gap of 0.978 ms.

We chose a 4 ms split after inspecting both recordings. The [analysis script](../scripts/compare-adaptive-orders.py) pairs each of the first 431 steps with the next dispatch, excluding the deliberate pause. Below 4 ms, the default missed 7 of 50 view updates, adaptive missed 2 of 72 and the timeout control missed 4 of 59. At or above 4 ms, GPUI evaluated all 10,163 steps across the three schedules. SwiftUI had no gaps below 4 ms, so the native runs cannot establish how it handles those short intervals. Input spacing was uncontrolled and the split is exploratory.

**The delay after idle persisted in dark mode at 120 Hz requested.** The first adaptive Metal presentation followed the default by 25.0 ms in the original order and 16.4 ms in reverse. In light mode at that rate it shifted from 33.3 ms later to 4.8 ms earlier. At 60 Hz requested the probe was about 8.4 ms earlier in light mode and within 0.03 ms in dark mode in both orders.

The [paired input replay](#paired-wheel-input) tests the effect of spacing directly.

### Paired wheel input

**SwiftUI evaluated both inputs even when its window recording showed only the second position.** A missing intermediate view update in GPUI does not by itself establish a visible stutter. Track the last position of each pair and the final resting position independently.

The [16 trials](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/spacing/results.json) used the same 2× Mac and stripe path, with fresh processes in light and dark at 60 and 120 Hz requested. The [shared driver](../reference/interaction/ButtonReplay.swift) interleaved 108 pairs on separate display ticks with 108 close pairs per trial. In each 48-step block, six separate pairs preceded twelve close pairs and six separate pairs followed. For close pairs the driver requested a 1 ms sleep after dispatching the first event and skipped the next display tick. Every handler received all 433 inputs, including the isolated restart.

Two recordings missed the 384 pt turn. The [scorer](../scripts/verify-button-adaptive.py) therefore uses the first six complete blocks for every window comparison. These 288 positions occur only once on the path. Each column below covers 72 pairs per condition per trial, pooled over four trials per schedule. Counts are out of 288. Window columns count distinct positions in the captured stream. The display itself was not recorded.

| Schedule | Separate ticks, first in window | Close, first view evaluated | Close, first in window | Close, second in window |
| --- | ---: | ---: | ---: | ---: |
| SwiftUI | 270 | 288 | 0 | 286 |
| GPUI default | 276 | 50 | 44 | 288 |
| Stop on confirmation | 277 | 29 | 27 | 288 |
| Forced timeout | 283 | 71 | 69 | 288 |

**The delivered intervals varied by app.** Across the full 432-step motion, the median close gap ranged from 1.47 to 4.00 ms for SwiftUI and 1.38 to 1.53 ms for default GPUI. For close gaps below 2 ms, SwiftUI evaluated the first step in 167 of 167 pairs, default GPUI in 0 of 362, the adaptive probe in 4 of 379 and the timeout control in 0 of 323. Each evaluated all 432 second steps of close pairs. With separate ticks, all four evaluated every first step. Default GPUI missed one second step. The gap distributions differ even within each requested mode, so these counts cannot establish a universal timing threshold.

**All 16 windows reached 336 pt after reversal and 335 pt after the isolated step.** Independent stills agreed on the final position. The first isolated GPUI Metal timestamp took 54.0–74.3 ms by default and 66.0–74.4 ms with adaptive redraws. The live checks flagged 14 trials. All GPUI runs skipped intermediate positions in encoding and presentation, and the default continued submitting past one second. Both light SwiftUI streams differed from their stills. Light SwiftUI and adaptive window streams missed the turn at 120 Hz requested.

The [filtered display replay](#paired-wheel-input-on-the-display) repeats the path with the spacing assignments reversed.

### Paired wheel input on the display

**Default GPUI and SwiftUI behaved alike for the fastest pairs in the recordings.** Neither stream showed a first position for either app in the 84 close pairs whose actual gaps matched within 0.25 ms. The display stream recorded 82 second positions in SwiftUI and all 84 in GPUI. Both window streams recorded all 84. ScreenCaptureKit samples these streams independently of the physical panel.

The [16 fresh launches](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/spacing/display/results.json) used the same 2× Mac. The [driver](../reference/interaction/ButtonReplay.swift) swapped which positions received close pairs, requested 120 Hz first and reversed the GPUI schedule order. SwiftUI still ran first. A second filter isolated the same 224 × 80 pixel button crop within the display. Each process recorded both streams throughout the sweep, reversal and restart. The [verifier](../scripts/verify-button-adaptive.py) checks actual dispatch times and compares each GPUI schedule with SwiftUI at the same step, appearance, requested rate and spacing mode. We chose a 0.25 ms tolerance to limit differences in actual input timing. The matched subset does not represent every interval.

Each row covers 288 outward pairs in each mode. The first three counts are first positions in the requested close pairs. The last column counts identical first positions across both streams for separate display ticks.

| Schedule | Close, window | Close, display | Close, both | Separate ticks, both |
| --- | ---: | ---: | ---: | ---: |
| SwiftUI | 0 | 0 | 0 | 227 |
| GPUI default | 0 | 0 | 0 | 274 |
| Stop on confirmation | 61 | 60 | 60 | 267 |
| Forced timeout | 1 | 1 | 1 | 269 |

**Why did the original GPUI recording show 44 first positions?** The [interval breakdown](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/scroll/spacing/intervals.json) finds 43 of those in the 48 pairs with gaps of at least 4 ms. One occurred between 2 and 4 ms. None occurred in the 238 pairs below 2 ms. In the reverse run all 288 default gaps fell below 2 ms. The 60 adaptive first positions on the display all came from the light 60 Hz trial, where the median gap was 8.387 ms. No close pairs in that trial matched SwiftUI within 0.25 ms. Both order and recording setup changed, so the difference between runs cannot be attributed to either alone.

**The streams sometimes sampled different positions.** For the 182 separate-tick pairs matched between SwiftUI and default GPUI, the filtered display captured 166 first positions in SwiftUI and 180 in GPUI. Across all separate-tick SwiftUI pairs the window alone caught 33 first positions, the display alone caught 19 and both missed nine. Comparing only the total frame counts would hide that disagreement.

Both streams reached 336 pt before idle and 335 pt after the isolated step in all 16 trials. Every independent still agreed on the final position. The live verifier flagged 14 trials. All GPUI schedules skipped intermediate movement and default GPUI continued submitting past one second. Both light SwiftUI recordings differed from their stills by about 4.89/255 on the face. The [pixel comparison](../scripts/compare-button-spacing.py) found differences at equal stripe positions in the adaptive 120 Hz runs, with a maximum channel difference of 1/255 in both appearances.

Keep the default scheduler. Next, hold both streams and the position order fixed while varying the requested pause. Measure the delivered gaps between 2 and 8 ms, where the default sample is sparse. Check the second step and the final resting position independently.

### Button corners and drag tracking

A press that starts in the empty corner of a SwiftUI glass button does nothing, even after dragging to the center. A press that starts in the center can finish in that same corner and fire. Moving beyond the rectangular bounds removes the pressed shading. Re-entering restores it. Releasing outside cancels.

We posted the same AppKit events to SwiftUI and GPUI on macOS 27.2.1 (26B131), M2 Max, 2×, Keyboard Navigation off, standard contrast, transparency and motion. Each appearance covered 13 clicks and four drags on “Soundings” at each of five sizes. Clicks tested all four corners 1 pt inside both bounding edges, then a diagonal sweep of the upper-right corner from 2 to 6 pt, and four points just inside and outside the top and right edges. Each action had a distinct weight so that the wrong button could not silently pass.

| First accepted diagonal inset among the sampled points | Mini | Small | Regular | Large | Extra Large |
| --- | ---: | ---: | ---: | ---: | ---: |
| SwiftUI and revised GPUI | 2 pt | 2 pt | 3 pt | 5 pt | 6 pt |

In each appearance the old rectangular hit test matched 52 of 85 outcomes. It admitted 28 extra clicks and five drags that started in an empty corner. The revised hit test matched all 85. The Regular hit radius is a 7 pt fit to these samples. The visible radius remains 6 pt. The replay also checks for an unwanted focus ring on an initially unfocused button. The [focus replay](#button-focus-after-a-click) below adds an existing keyboard target and checks both navigation settings.

**Does the button stretch?** We saw no change in the span between the darkest side outlines during the Mac pointer replay. The two apps changed face brightness by about 20 levels out of 255, darker in Aqua and lighter in Dark Aqua. The maximum vertical rim change was zero. A second horizontal measurement using the strongest color gradient varied by 1 pt on GPUI’s dark Large and Extra Large buttons. The gradient switched sides of the same dark stroke. The earlier [iPhone touch replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/ios/results.json) measured an increase from 118 to 134 pt on press with standard motion.

ScreenCaptureKit delivered 41 complete SwiftUI frames per appearance and 1,689 light and 1,677 dark GPUI frames. We measured every delivered frame. Unchanged content can go unreported, so a transient between presentations remains possible. The clips synchronize the five separate rows by input phase and hold each last delivered frame. The dots mark the posted coordinates.

[Quarter-speed Aqua replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/edges/light.mp4) · [Dark Aqua replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/edges/dark.mp4) · [Outcomes and dimensions](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/edges/results.json) · [Shared replay](../reference/interaction/ButtonReplay.swift) · [Verifier](../scripts/verify-button-edges.py)

On Linux ARM64 with llvmpipe, the same four drag outcomes passed across all five sizes on X11/Openbox and Wayland/Sway, at 1× and 2× in both appearances. Each of the 160 checks read the cumulative action counter over AT-SPI. X11 used xdotool and the isolated Sway compositor used a virtual pointer. Linux coordinates follow the local font widths. The Linux runs check actions and leave frame-by-frame deformation and physical hardware input unmeasured. [Light results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/edges/linux/light/edge-results.json) · [Dark results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/edges/linux/dark/edge-results.json)

### Button focus after a click

Clicking Soundings while Route has keyboard focus runs Soundings once. Route keeps its ring during the press and receives the next Space. Tab moves the ring to Soundings and Shift-Tab returns it to Route. When Keyboard Navigation is off, SwiftUI ignores the ordinary focus request in this grid. The pointer still works and Space does nothing.

We tested the same ten-button grid on macOS 27.2.1 (26B131), M2 Max at 2×, in Aqua and Dark Aqua with standard contrast, motion and transparency. Each checkpoint had to match the SwiftUI focus index, the visible ring and the action fired since the preceding checkpoint. The comparison inspected two strips outside every button, separately from SwiftUI’s focus state and GPUI’s focus handles. Each callback adds its own power of two. This catches a Space delivered to the wrong button even when the total number of actions is correct.

| Keyboard Navigation | Before, per appearance | After, per appearance | First Space after clicking Soundings |
| --- | ---: | ---: | --- |
| Off | 3 of 18 | 18 of 18 | No action |
| On | 7 of 18 | 18 of 18 | Route fires on key-down |

With navigation on, the first Mini Route button received focus when the window opened. We then advanced with Tab and requested focus on Regular Route. Releasing Space, dragging out and cancelling, clicking the background and pressing Return added no action. Space after cancellation and after the background click still reached Route. The earlier GPUI grid started without focus, honored the ordinary request even with navigation off and omitted backward traversal. The revised examples use `GlassButton::focus_for_navigation` for opening and requested focus, and `GlassButton::handle_tab` for a button-only view without other Tab bindings. They read the preference at request time. Switching it while a button already holds focus remains untested.

[Light comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/focus/light.png) · [Dark comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/focus/dark.png) · [Results by phase](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/focus/results.json) · [Shared input sequence](../reference/interaction/ButtonReplay.swift) · [Offline verifier](../scripts/verify-button-focus.py)

**Explicit accessibility focus.** A separate one-button test requests focus through AppKit’s accessibility API. With navigation off, GPUI accepted that request and handled Space. SwiftUI reported no focus and ignored Space on this build. Both accepted the accessible press. GPUI intentionally keeps direct accessibility focus available. The client now polls the same node for up to 500 ms after one request, since an immediate read could precede the next paint. [SwiftUI receipt](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/focus/ax/light/swiftui.json) · [GPUI receipt](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/focus/ax/light/gpui.json)

**Linux.** The ARM64 llvmpipe runs used Tab to reach Regular Route and checked a complete Space keystroke at one checkpoint. Each run compared the visible ring, AT-SPI focused state and action counter at 17 checkpoints. All 136 passed across X11/Openbox and Wayland/Sway, light and dark, 1× and 2×. These runs cover keyboard traversal on Linux. They do not establish physical keyboard, screen-reader or Windows behavior. [Linux light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/focus/linux/light/results.json) · [Linux dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/focus/linux/dark/results.json)

### Disabling and removing a focused button

The two changes have different consequences. With Keyboard Navigation on, disabling Regular Route left the ring on it. A click did nothing. Space fired Route in SwiftUI on this Mac, even though the label had dimmed. GPUI keeps disabled actions inert, including Space. Tab restarted at Mini Route and Shift-Tab wrapped to Extra Large Soundings in both apps.

Removing Regular Route moved focus to Regular Soundings. Space activated Soundings and clicking the empty position had no effect. Tab advanced to Large Route. Shift-Tab brought focus back to Soundings, which kept it when Regular Route returned. Previously GPUI kept the focus handle of the missing button, so the ring disappeared and Tab stopped working.

| Keyboard Navigation | Earlier GPUI, per appearance | Revised GPUI, per appearance | Difference from SwiftUI |
| --- | ---: | ---: | --- |
| Off | 23 of 23 | 23 of 23 | None. No ring or actions |
| On | 5 of 23 | 22 of 23 | Space on disabled Route |

Each checkpoint compares the label’s visible state, the reported focus, the external ring and the action since the previous input. The 2× Aqua and Dark Aqua captures used the same ten-button grid on macOS 27.2.1 (26B131), M2 Max, with standard contrast, motion and transparency. We waited 550 ms after Tab left disabled Route because the SwiftUI ring was still changing at 220 ms. The scores describe settled behavior. The dark rim and disabled text still differ in tone.

The host calls `GlassButton::prepare_removal` before it removes a tracked button. The helper saves weak handles in traversal order. After paint it checks that the old button has disappeared and still owns focus, then picks the first surviving stop. The sheet and button share this lookup. Apps that explicitly move focus keep their choice.

[Light comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/recovery/light.png) · [Dark comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/recovery/dark.png) · [Results by phase](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/recovery/results.json) · [Shared input sequence](../reference/interaction/ButtonReplay.swift) · [Offline verifier](../scripts/verify-button-recovery.py)

**Linux.** X11/Openbox and Wayland/Sway at 1× and 2× in both appearances passed all 184 interaction checkpoints on ARM64 llvmpipe. Tab reached the target, and the example’s D, R and E keys changed availability. The verifier checked the label, ring, AT-SPI focus, button count, click action and callback counter. The Wayland cursor can appear in screenshots, so we moved it off the label after each click and sampled the backdrop above it.

AT-SPI dropped the click action while Route was disabled, yet its enabled flag stayed set at all 48 disabled checkpoints. This persisted with the AT-SPI client cache disabled. The [updated adapter](#linux-accessibility-cache-and-disabled-controls) cleared the flag at all 48 checkpoints. Physical GPUs, screen readers and Windows still need validation. [Linux light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/recovery/linux/light/results.json) · [Linux dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/recovery/linux/dark/results.json)

### Focus after removing several buttons

When every button disappeared, SwiftUI cleared the ring. Restoring the grid left it clear. Space did nothing until Tab reached Mini Route. GPUI originally lost the Tab handler when the last focused button disappeared. The fix gives a persistent container a focus handle outside the tab order, so the first Tab after restoration can reach a button again.

| Update with Keyboard Navigation on | First recipient of Space | Shift-Tab before restoration | Tab after restoration |
| --- | --- | --- | --- |
| Remove Regular Route and Soundings together | Large Route | Small Soundings | Large Soundings |
| Remove the Extra Large row and Mini Route | Mini Soundings | Large Soundings | Small Route |
| Remove the Regular row and request Small Route | Small Route | Mini Soundings | Small Soundings |
| Remove all ten buttons | None | None | Mini Route |

The replay sends Tab after Shift-Tab to return to the original recipient before restoring the grid. Each checkpoint checks the visibility of all ten slots, reported button focus, the visible ring and the new callback since the preceding input. The reference uses SwiftUI glass buttons with `@FocusState`. The host case sets the target in the same update that removes the row.

On macOS 27.2.1 (26B131), M2 Max at 2×, the enabled runs improved from 35 to 37 matches per appearance. Previously the first Tab after restoration and the following Space both failed. With navigation off, both versions matched all 37 checkpoints per appearance with no button focus or activation. Across Aqua and Dark Aqua, GPUI matched all 148 settled checkpoints. The first dark run reported focus before the returning ring was visible at 220 ms. We allowed 550 ms for that Tab in the paired comparison. The scores cover routing and ring position. Animation timing and color accuracy need separate measurements.

Adding the container also made clicks on empty space take focus. The grid now prevents that default mouse action. It still allows buttons to handle their own presses. The [earlier click replay](#button-focus-after-a-click) tests that the previous button receives Space after a background click.

On Linux the public example used real Tab events to reach the starting buttons. X11/Openbox and Wayland/Sway passed 296 checkpoints at 1× and 2× in light and dark on ARM64 llvmpipe. The verifier maps the AT-SPI focus position among the surviving labels back to its original slot using the screenshot. This run covers software rendering. Physical Linux GPUs, screen readers and Windows remain unverified.

[Light comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/traversal/light.png) · [Dark comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/traversal/dark.png) · [Mac results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/traversal/results.json) · [Linux light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/traversal/linux/light/results.json) · [Linux dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/button/traversal/linux/dark/results.json) · [Verifier](../scripts/verify-button-traversal.py)

### Desktop glass slider

The [Rust strength probe](../src/strength.rs) now uses the public [horizontal slider](../crates/glassloom/src/slider_control.rs). The SwiftUI reference uses a continuous slider. The probe reports integer percentages. Each crop follows its own measured thumb center at the same 2× scale on an M2 Max running macOS 27.2.1 in Aqua.

![SwiftUI and GlassSlider at rest, press, drag, hold and release](https://raw.githubusercontent.com/cloakyard/glassloom/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/slider/macos/slider.png)

| Width in points | Rest | Press | Drag | Hold | Release |
| --- | ---: | ---: | ---: | ---: | ---: |
| SwiftUI | 19 | 26 | 28 | 24 | 19 |
| GlassSlider | 19 | 26 | 27 | 24 | 19 |

The thumb widens during movement and begins to relax before release. All five [sampled widths](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/slider/macos/results.json) were within 1 pt. The GPUI focus ring is visible above and below the thumb. SwiftUI’s rim and shadow still differ. The track lengths and event timing differ too, so these frames measure thumb shape and interior color only.

The earlier panel refraction repeated the blue end of the filled track inside the lens. A shallower reverse bend and a small lift in brightness for the active Clear lens reduced [mean absolute RGB error](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/slider/macos/slider.json) from 22.9 to 7.4 on a 0–255 scale. This averages the centered 16 × 12 pt interior across press, drag and hold. The [earlier captures](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/macos/results.json) remain the baseline. This result covers one backdrop and appearance.

The [GPUI interruption replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/slider/macos/gpui/interruption.csv) pressed at 75, reversed to 30, crossed both limits and returned to 37. Escape stopped editing. A late move and release left the value at 37. An [external Mac accessibility client](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/slider/macos/ax.json) found a focused AXSlider, incremented 50 to 55, decremented to 50, set 73 to 75 and verified both limits.

The [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/slider/linux/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/slider/linux/dark/results.json) Linux runs covered X11 and Wayland at 1× and 2× on llvmpipe. Each window received an AT-SPI set followed by Tab, Home, Right, End and Left. The six reported values and painted positions matched 50, 75, 0, 5, 100 and 95. Each of the eight windows also replayed 12 pointer and keyboard events on a five-point step. The drag went from 75 to 30, crossed both ends, then snapped to 35. [Before Escape](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/slider/linux/light/wayland-2/return.png) the raised lens measured 23 pt across a horizontal cut 5 pt above the track center. [After Escape](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/slider/linux/light/wayland-2/escape.png) the white thumb measured 17–18 pt at that cut. The upper half avoids the hand cursor that Sway sometimes composites over the lens.

The late move and release preserved 35. Pressing again at 80, moving above the slider and releasing committed 60. Moving back with no button down preserved 60. The Linux stills above cover input outcomes. We measured the changing shape separately.

#### Stepped slider travel

On [macOS 27.3.1](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/slider-geometry/README.md#tracking-a-moving-thumb), SwiftUI and GPUI used 272 pt controls with 252 pt between the first and last centers. Smooth tracking gave 2.878 pt mean center error versus 4.494 pt for the direct control with early redraw. Two-buffer windows also interpolated, with a larger 6.110 pt mean error. The earlier results below used the previous tracking policy.

A stepped SwiftUI slider can draw the thumb between stops while its binding takes only snapped values. We matched 250 pt of usable travel in SwiftUI and Glassloom. Each leg moved 100 pt in ten pointer commands about 16 ms apart. The slider alternated between 60% and 20% in five-percentage-point steps. We recorded Aqua and Dark Aqua at 2× in both launch orders on macOS 27.2.1. Four runs per mode produced 32 drags and the same 256 value changes. The native binding could also write the initial 60% on press. [Mac measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/slider/stepped/results.json)

| Tracking mode | Moving frames more than 1 pt from a stop | Mean thumb-center difference from SwiftUI |
| --- | ---: | ---: |
| SwiftUI | 409 / 557 | Reference |
| Glassloom direct, with early redraw | 0 / 538 | 4.70 pt |
| Glassloom smooth, with early redraw | 376 / 528 | 2.92 pt |
| Glassloom smooth, two-buffer fallback | 0 / 550 | 4.61 pt |

The comparison uses the most recently presented pixels at four times per input interval and during the first 40 ms after the last move. It measures matching points in the gesture across separate recordings. The independent still and the final stream frame agree on release. With the control’s Reduce Motion override, 16 further drags stayed on the grid and the held thumb kept its width. System settings were standard in these recordings. Run `./scripts/compare-slider-motion --stepped` to repeat the comparison. [Replay](../reference/interaction/SliderReplay.swift) · [Pixel grader](../scripts/verify-stepped-swiftui.py)

#### Linux slider input and readback

In 12 isolated 2× windows on two CPU cores, we ran the same two drag directions on X11 and Wayland in light and dark appearances. A small tag identifies each GPUI CPU paint in the captured image. ImageMagick read the X11 window on Xvfb. On Wayland, grim captured the window rectangle from Sway. Every sampled thumb center agreed with its tag’s published value to within 1 pt. The fixture and input sender share Linux’s monotonic clock. The readback interval includes the capture tool and gives no exact presentation timestamp. [Tagged windows and timings](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/slider/dispatch/summary.json)

| First capture starts | X11 showing the endpoint | Wayland showing the endpoint |
| --- | ---: | ---: |
| At the nominal 32 ms sample | 16 / 16 | 16 / 16 |
| Immediately after sending the final move | 0 / 16 | 0 / 16 |
| As soon as the target paint was observed | 1 / 16 | 16 / 16 |

All 96 drags reached the endpoint by the second readback, nominally at 60 ms, and showed both stretch and recoil. The host’s value callback received the final snapped value within 0.06 ms of the GPUI capture listener receiving the move in these recordings. An X11 window capture can still contain the previous paint after GPUI has prepared the new one. This timing depends on the capture API and software Vulkan. The earlier untagged Wayland miss at 32 ms remains unexplained. Repeat with `./scripts/compare-linux --slider --trace`. [Earlier miss](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/scroll-glass/regular-rim/slider-dark-wayland-2/left-0.png) · [Trace grader](../scripts/verify-slider-dispatch.py)

A later standalone consumer replay on dark X11 at 2× showed a 130 pt thumb center in the first 32–73 ms capture after a drag to 105 pt. On the return to 205 pt, two captures showed 180 and 192.5 pt before the third reached 205 pt. The final released thumb stayed at 205 pt. This consumer used the ordinary slider without a frame tag. [Retained frames and readback intervals](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/slider/linux/late-consumer/dark/x11-2/motion.json)

The same standalone check also caught a late rightward move on light X11 at 1×. The first readback spanned 60–116 ms after the last command and showed 192.5 pt. The next showed 205 pt and release retained 205 pt. The repeat passed on both compositors. [Light 1× frames and intervals](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/slider/linux/late-consumer/light/x11-1/motion.json)

#### Wayland slider presentation

A screenshot can show an older thumb position even after GPUI has painted the endpoint. In a new 2× light run, the seventh drag published 20% at 1.525 ms and painted tag 344 at 5.092 ms after the final pointer command. The screenshot ran from 5.80 to 31.56 ms and contained tag 343 at 117.5 pt. Sway reported the target presentation at 35.812 ms and the application received that report at 48.723 ms. The next capture showed the correct 105 pt center. The first capture ended **4.25 ms before presentation**. The [earlier delayed frame](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/README.md#matching-a-screenshot-to-a-paint) has no presentation timestamp, so its cause remains open.

Each schedule ran eight drags per appearance on headless Sway and software Vulkan with two CPU cores. We used the locked Linux examples in an offline container and pinned the capture sessions to CPUs 0 and 1. All 64 accepted drags reached the endpoint by the second readback and showed stretch and recoil. The [first immediate light run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/slider/presentation/early-light-interrupted.json) had a 65.68 ms gap between input commands. We repeated the run with the same settings and kept the limit below 60 ms.

| First screenshot starts | First screenshot at target | Median time to presentation | Longest time to presentation |
| --- | ---: | ---: | ---: |
| At nominal 32 ms | 15 / 16 | 27.840 ms | 65.236 ms |
| Immediately after the final command | 1 / 16 | 27.056 ms | 40.247 ms |
| After observing the target CPU paint | 15 / 16 | 31.076 ms | 64.541 ms |
| After receiving target presentation feedback | 16 / 16 | 18.541 ms | 31.209 ms |

Times start at the final pointer command. In the 32 ms schedule the miss spanned 32.27–70.58 ms and overlapped presentation at 65.236 ms. The exact pixel sampling time is unknown. Waiting for feedback moves the screenshot later. These separate runs cannot establish a rendering speedup.

The [probe](../ports/linux/renderer/glass_presentation.rs) requests Wayland presentation feedback for the marked window before each draw. A redraw can reuse a paint tag, so a separate serial identifies each request. The draw timestamps bracket the renderer call. Of 3,690 requests, Sway reported 3,674 presentations and 16 discards. The median delay from target paint to presentation was 15.05 ms, followed by a median 12.06 ms to receive feedback. The virtual output reported no hardware timing or vertical sync flags. Repeat on a physical display before changing redraw policy. [Recordings and timings](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/slider/presentation/summary.json) · [Generate the interactive viewer](integration.md#linux-renderer-studies) · [Verifier](../scripts/verify-slider-presentation.py)

#### Slider lift, recoil and release

A still taken after release missed the original GPUI thumb snapping to rest. We replayed the same [pointer path](../reference/interaction/SliderReplay.swift) with a continuous [SwiftUI Slider](../reference/interaction/SliderReference.swift) and the public Rust control in 252 pt hosts. Each active Mac window used 2× scale on M2 Max, macOS 27.2.1, with standard motion, transparency and contrast. ScreenCaptureKit recorded a 400 × 80 pixel strip and presentation timestamps. The [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/slider/motion/light.mp4) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/slider/motion/dark.mp4) clips play recorded frames at quarter speed. The blue lines above and below GPUI are its focus ring.

| Mean absolute width difference | Original | Updated | Independent repeat |
| --- | ---: | ---: | ---: |
| Aqua | 1.986 pt | 0.373 pt | 0.444 pt |
| Dark Aqua | 1.956 pt | 0.404 pt | 0.413 pt |

The [verifier](../scripts/verify-slider-motion.py) measures the silhouette 4 pt above the track. It gives equal weight to nine phases covering two lifts, slow and fast travel, an immediate reversal, a return and two releases. For each app it samples the most recent frame at 20 evenly spaced positions in time during travel, then every 10 ms during the measured holds and releases. A phase ending in immediate reversal or release has no extra hold. The [first comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/slider/motion/results.json) and [repeat](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/slider/motion/repeat/results.json) include center errors separately. In the first run the outward leg before reversal still averaged 3.50 pt of center error in light mode and 7.05 pt in dark mode. The score measures width independently of that difference.

SwiftUI widened to 28.5–29 pt in the fast drag, briefly narrowed to 23–23.5 pt, then returned to 26 pt. GPUI reached 29, 24 and 26 pt. Both returned to 19 pt at the center. The [Rust thumb](../crates/glassloom/src/slider.rs) uses signed movement to soften a reversal and recent distance to size the recoil. Lift and release start from the current shape. The value still follows the fixed track. Reduce Motion skips the transition in the Rust tests. This run left the desktop preference unchanged.

A separate model check replayed the recorded Mac pointer commands through the Rust spring. At each SwiftUI frame timestamp we compared the predicted stretch with the visible width minus the 26 pt held width. Giving each of five travel legs equal weight, the 120 ms response reduced mean absolute error from 0.326 to 0.259 pt in the original light and dark traces and from 0.328 to 0.277 pt across four additional traces. Fast travel and reversal improved most. Slow and outward travel were slightly less accurate in the additional traces. The table above reports the earlier rendered frames.

On Linux, run `cargo test --locked --manifest-path ports/linux/Cargo.toml --example calibration slider_atlases` to check the live model against the original SwiftUI frames. The test allows less than 0.5 pt mean error on each leg and less than 0.30 pt across legs in each appearance.

On Linux, the stepped example moved 100 pt left and right in ten increments per direction. We requested screenshots 32, 60, 155, 205 and 440 ms after sending the final move. All 16 drags across eight windows widened to 27–30 pt, narrowed to 22–24 pt and settled at 25 pt before release. The horizontal cut on Linux avoids the ticks and cursor. Both scales and appearances passed on X11 and Wayland with llvmpipe. The JSON reports give screenshot request intervals. Hardware presentation timing, Windows input, touch and spoken output remain open.

Run `./scripts/compare-pointer` and `./scripts/compare-slider-motion` on the Mac and `./scripts/check-slider-access` with Accessibility access. Run `./scripts/compare-linux --slider` in both appearances, setting `GLASS_APPEARANCE=dark` for the second pass. To check the archived captures offline, use the measurement environment from the integration guide.

```sh
python3 scripts/verify-slider.py evidence/interaction/slider/macos --check-recorded
python3 scripts/verify-slider-motion.py evidence/interaction/slider/motion --check-recorded
python3 scripts/verify-slider-motion.py evidence/interaction/slider/motion/repeat --check-recorded
for mode in light dark; do
  python3 scripts/verify-slider-linux.py "evidence/interaction/slider/linux/$mode" "$mode" --check-recorded
done
```

#### Slider position after a reversal

The [0.3 comparison on macOS 27.3.1](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/ordered-depth/README.md) repeated the test with the ordered wake on both Metal queue depths. For ordinary direct drags, requesting the next frame inside the slider after the binding callback cut the median time to a recorded half-step from 37.05 to 13.46 ms with three drawables and from 28.19 to 14.74 ms with two. SwiftUI measured 19.93 ms in the latter series. Direct tracking can move ahead of the native thumb. Mean position error remained 4.803 pt with three drawables. The independent final screenshots all agreed with the recorded endpoints. The earlier measurements below used a different presentation path.

We replayed the same fast drag and reversal on macOS 27.2.1 (26B131) at 2×. The continuous slider covered 0–10000 and the GPUI host rounded edits to integers. The last command returned the value to 5000. After stopping each ScreenCaptureKit stream, we took a separate picture of the window and measured the thumb again.

The [original runs](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/slider/tracking/results.json) exposed two separate problems.

- A stationary drag could request the same fractional value repeatedly after the host returned a rounded value. The four original GPUI recordings logged 97–102 changes. Remembering the pointer value within a drag reduced that to 45, one for each of 44 moves and one for the second press at a fractional position. A reversal, new press or intervening keyboard or accessibility edit can request a previously used value again.
- With two Metal buffers and an extra layer display request, both original screenshots showed a 27 pt lens 20 pt right of center. Suppressing repeated edits alone still left two dark runs 30 and 6 pt left of center. That build declined the extra layer request on a two-drawable layer and kept the usual GPUI redraw pending.

The [new replay](../scripts/compare-slider-motion) ran each configuration twice in each appearance, reversing launch order. In all 20 recordings the final frame and the independent screenshot showed a centered 19 pt thumb. Each of the 16 GPUI runs delivered 45 edits. The two-buffer helper declined every extra request.

| Configuration | Recorded half-step delay | Center error during fast travel | Width error over nine phases |
| --- | ---: | ---: | ---: |
| SwiftUI | 19.38 ms | Reference | Reference |
| GPUI, three buffers | 33.28 ms | 7.85 pt | 0.41 pt |
| Three buffers, extra request | 14.54 ms | 4.67 pt | 0.40 pt |
| Two buffers | 28.46 ms | 6.31 pt | 0.36 pt |
| Two buffers, request declined | 28.34 ms | 6.31 pt | 0.37 pt |

The [grader](../scripts/verify-slider-tracking.py) times each command to the first recorded frame crossing half of that step. It starts looking for the return after the observed peak. We observed 104 of 104 crossings per configuration and report the median of the four run medians. These intervals include event dispatch and capture timing. They do not measure physical display latency. For center error we average 20 time samples on each of three legs, the fast drag, outward turn and return from that turn, excluding stationary holds. The earlier outward-only error covers a different interval.

The extra request remains opt-in. Even with the smaller position error, the thumb can lead or trail SwiftUI. The blue lines in the GPUI screenshots are its focus ring. A physical display comparison, other refresh rates and hardware Vulkan and Windows runs remain open.

```sh
./scripts/compare-slider-motion --tracking
python3 scripts/verify-slider-tracking.py evidence/interaction/slider/tracking --check-recorded
```

#### Continuous slider travel

With [automatic frame requests](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/ordered-depth/README.md#where-the-thumb-leads-or-lags), the direction of the error changes. On the fast drag the direct center led SwiftUI by 2.09 pt and the smoothed center lagged by 0.90 pt on average. On the outward stroke, three-drawable smoothing raised absolute error from 4.19 to 4.81 pt. It cut error on the return from 4.84 to 3.42 pt. Both Glassloom paths used the same three-drawable limit. Compare both legs when adjusting the response.

On [macOS 27.3.1](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/slider-pacing/README.md), advancing the display link during smooth two-drawable edits reduced mean center error from 7.238 to 5.205 pt on continuous drags and from 6.110 to 4.257 pt on stepped drags. The reversal still peaked about 17.5 ms later than SwiftUI. Three drawables remain the default. The table below covers the original tracking policy.

The native thumb crossed the space between pointer events. GPUI previously drew each requested position directly. An early redraw shortened the delay but left those jumps visible. The [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/slider/travel/light.mp4) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/slider/travel/dark.mp4) clips replay the first trial at one-eighth speed. Each row starts 50 ms before its first fast move. The numbers show the signed center position relative to the track midpoint. We kept each recorded frame on screen until the next one arrived.

On macOS 27.2.1 at 2× we repeated the same path twice in each appearance and reversed the launch order. This [20-window comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/slider/travel/results.json) uses fresh SwiftUI references. The center metric gives the fast drag, outward turn and return equal weight. Width includes all nine phases. An intermediate frame has a center more than 0.75 pt from the nearest commanded position on that leg. The count covers frames from the first command up to the last, excluding the hold.

| Path | Center error | Width error | Intermediate frames | Median half-step delay |
| --- | ---: | ---: | ---: | ---: |
| SwiftUI | Reference | Reference | 149/178 | 18.98 ms |
| GPUI default | 8.47 pt | 0.40 pt | 0/175 | 34.05 ms |
| Direct with early redraw | 4.33 pt | 0.44 pt | 0/165 | 14.66 ms |
| Smooth with early redraw | 3.18 pt | 0.42 pt | 159/173 | 14.08 ms |
| Smooth requested on two buffers | 5.99 pt | 0.36 pt | 0/173 | 27.56 ms |

Smooth tracking reduced mean position error by 27% against direct tracking with early redraw. The average improved in all four pairs. Individual frames and legs can still diverge. SwiftUI crossed 103 of 104 measured half-steps and GPUI crossed all 104 in each configuration. These are capture timings. Physical display latency remains unmeasured. All 16 GPUI windows delivered 45 edits. Every final stream frame and independent screenshot showed a centered 19 pt thumb.

The [slider](../crates/glassloom/src/slider_control.rs) publishes the value immediately. For an accepted early redraw, the thumb and fill start about 58% of the way through a typical move and close the remaining distance with a 10 ms time constant. The gap is capped at 6 pt and clears by 40 ms. Release, cancellation, keyboard and accessibility edits clear the response. A host correction over 0.5 pt takes precedence. The existing lift and recoil animation supplies the redraws. The current smooth mode also follows the display callback on stepped ranges and two-buffer windows. Reduce Motion keeps direct positions.

The Linux installation check now grades timing, stretch and recoil on each recording before comparing stable values, focus, endpoints and release frames with the reference. An [installed Wayland 1× dark run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/slider/linux/late/dark/wayland-1/motion.json) during a concurrent build still showed 55% in the first two pictures after dragging to 60%. The center reached 205 pt by the 155 ms sample and stayed there through release. We kept the failed run as a negative test. A fresh installation and the checkout both passed in light and dark modes at 1× and 2× on Wayland and X11. This is the stepped software Vulkan path. We have yet to establish its timing under load on physical GPUs.

For installation results, see the [packaged slider checks](../release/0.2.0/verification.md).

```sh
./scripts/compare-slider-motion --travel
python3 scripts/verify-slider-travel.py evidence/interaction/slider/travel --check-recorded
```

### Desktop pointer tracking

The [Mac replay](../.github/workflows/control-tracking.yml) drives SwiftUI and Glassloom on Metal with the [same pointer sequence](../reference/interaction/ControlTracking.swift). The stepped slider and stepper use Quartz to hold the mouse button through a drag. Other interactive controls receive AppKit mouse events. Check the input label on older runs. The AppKit replay changed the stepper value without showing a held highlight on macOS 26.7.3. Compare settled values and cumulative changes in `tracking.json`. A regular glass, prominent, plain or bordered action should fire once on release inside. During a pointer hold, the replay captures appearance only because AppKit can run a modal tracking loop until release.

The **Touch replay** uses simulated contacts on the Glassloom view. It reads the value after each frame, including cancellation, interruption by a second finger and the next successful drag. A slider publishes preview values and restores its original value on cancellation. A segmented picker and a switch wait until release to publish. These checks exercise the AppKit responder. They cannot measure physical touch or provide a SwiftUI touchscreen reference.

Open `controls.html` in the extracted `swiftui-control-tracking` artifact. Choose **Touch replay** and compare a frame with the previous touch, the resting control or a pointer frame from either implementation. The pointer options include only shared states. Both input sequences reach those positions, but their timing and earlier edits can differ.

Expand **First press and cancellation** or **First visible step**. The chart counts changed pixels or measures the amber fill in points. Interior strips exclude focus outlines and register a change above two levels in a median color channel. Plain actions use the median change in the original lettering.

Expand **Compare captured frames** on any interactive control. Choose the initial press, move outside or release outside. Each side shows its last complete frame at the chosen time. Negative times mark the preceding sample. With motion enabled, the switch and slider also follow each drag direction for 700 ms. Use the color-managed stills above the raw frames for color comparisons.

For the slider, compare **Hold still at starting value** with **Move outside**. On [macOS 26.7.3 at 1×](https://github.com/cloakyard/glassloom/actions/runs/51595335144), the stationary SwiftUI lens measured 26 × 20 pt over the 60% stop. The viewer scores the inner and outer 2 pt separately. That run predates the Metal adjustment and includes only the outside still.

In the [next Mac comparison](https://github.com/cloakyard/glassloom/actions/runs/51615639102) all 56 sets of pointer values and action counts matched. From `334d4b59` to `470b2779` the mean absolute RGB difference outside the slider in **Move outside** fell from 15.70 to 3.27 in light mode and 17.78 to 3.16 in dark mode. The disabled switch crop went from 2.34 to 1.12 and 2.33 to 1.19 respectively. Both recordings used macOS 26.7.3 at 1× with standard effects. With motion and transparency reduced, the light bordered button responded to the first simulated contact but missed the repeat, long hold and fresh press. This remains open.

The touch recorder follows two holds on all ten controls. Compare the first complete frame, first visible response and longest interval between frames in the first 200 ms or until exit. A missing baseline leaves the result unknown. The clock starts at input submission and includes scheduling and capture. It cannot isolate GPU time or physical touch latency. After a second contact interrupts a hold, lift that finger and move the remaining finger 28 pt. The control should stay at rest until a fresh press. Check AppKit and GPUI activation in `focus.json` when feedback is absent.

On macOS 26.7.3 at 1× with standard effects, [two](https://github.com/cloakyard/glassloom/actions/runs/51330776892) [runs](https://github.com/cloakyard/glassloom/actions/runs/51336132391) showed gaps of 108–129 ms for the switch and 134–160 ms for the slider during the first simulated hold. Metal now submits one 2 × 2 Clear draw into private textures after presenting a window with a visible resting thumb, unless it has already drawn glass. In [one subsequent recording](https://github.com/cloakyard/glassloom/actions/runs/51404331211), the longest gaps were 23–25 ms for the switch and 23–30 ms for the slider. Repeat holds reached 19–20 ms. The runner and sampling intervals can vary.

The [stepper replay](https://github.com/cloakyard/glassloom/actions/runs/51895565896/job/160452080188) on macOS 26.7.3 at 1× checked two appearances with standard effects and with both Reduce Motion and Reduce Transparency enabled. In the [earlier light capture with reduced effects](https://github.com/cloakyard/glassloom/actions/runs/51825301991/job/160274727302), the value changed while the face stayed frozen. Keeping simulated GPUIView contact feedback on the display link restored all seven missing states in the replay. The four runs matched SwiftUI pointer values and action counts. The initial press was visible in the first captured frame in each run. The repeat took 19–67 ms from submission to visible change, so repeat timing remains open. Use `--stepper` to check this subset.

In a [repeat run](https://github.com/cloakyard/glassloom/actions/runs/51901880451) the second stepper press took 26–69 ms to appear. A [follow-up](https://github.com/cloakyard/glassloom/actions/runs/51903090962) measured entry to and return from the AppKit responder on the capture clock. Across four simulated repeat presses, queue time was at most 0.01 ms and the call took 0.11–0.13 ms. The first visibly changed frame arrived 10–42 ms after submission. This leaves presentation and capture timing unresolved. Both runs passed the state and callback checks on macOS 26.7.3 at 1×.

For read-only progress and capacity controls, **Value replay** pairs host updates at the same value and tint. For regular and prominent glass actions and toggles, compare the 300 ms background sample with the second capture 1.2 s later. Black and white also exercise bordered and plain buttons. Each outside release checks the value and action count. Older runs show only the samples they recorded.

**Teal to white** and **White to black** repeat the extremes with the control enabled throughout. The [1× AppKit pointer replay](https://github.com/cloakyard/glassloom/actions/runs/51595335144) on macOS 26.7.3 showed why both visits matter. In light mode on black, the median SwiftUI glass button interior measured 165/255 on the first visit and 19/255 on the second at the later sample. Metal measured 19 both times. In dark mode on white, SwiftUI measured 253 then 127, while Metal stayed at 253. After releasing outside, all four comparisons were within one level. Compare the held and cancelled frames separately before changing the resting tint.

The [slider and switch study](https://github.com/cloakyard/glassloom/actions/runs/51722803118) compares six held thumb edges on macOS 26.7.3 at 1×, using AppKit mouse events in both appearances. At standard contrast, the mean absolute RGB difference on the top pixel row fell from 27.2 in the [previous capture](https://github.com/cloakyard/glassloom/actions/runs/51674292193) to 5.4 out of 255.

The [switch follow-up](https://github.com/cloakyard/glassloom/actions/runs/51731357925) measured how the track color fades into the lifted thumb. For each of the five rows below the top edge, the grader compares the change from off to on across the central 12 pt. The mean absolute RGB error fell from 5.73 to 2.53 in light appearance and from 5.83 to 3.90 in dark appearance. The [first adjustment](https://github.com/cloakyard/glassloom/actions/runs/51728357414) increased error at the rounded ends. Keeping the stronger reflection there brought error along the entire inner 2 pt edge of the selected thumb from 12.35 to 12.09 in light appearance and from 13.46 to 13.42 in dark appearance. These measurements cover a steady hold with standard effects.

To rebuild the viewer, install Pillow and NumPy and run either command from the checkout. Add `--thumbs` for a slider and switch study. The optional [AppKit contact log](../.github/workflows/appkit-touch.yml) must come from the same commit.

```sh
python3 scripts/compare-control-states.py swiftui-control-tracking controls.html --check-tracks --check-feedback
python3 scripts/compare-control-states.py swiftui-control-tracking controls.html --touch appkit-touch/touch.json
```

The [regular action and indicator study](https://github.com/cloakyard/glassloom/actions/runs/51324033537) on macOS 26.7.3 (25G342), arm64 at 1×, covered ten interactive controls and four indicators. It recorded 1,104 pairs and 784 simulated contact frames. All 388 settled pointer observations matched in value and action count. All 40 contact configurations changed at both 100 ms press samples and returned to rest after cancellation. The 64 late linear progress widths were within 1 pt of SwiftUI. This run predates the numeric animation.

The [macOS 26.7.3 follow-up](https://github.com/cloakyard/glassloom/actions/runs/51413655836) at 1× paired 1,368 frames across 14 controls. All 56 runs matched in settled pointer values and action counts. With standard effects the prominent button’s mean absolute RGB error on press fell from 28.01 to 4.62 out of 255 on black in light appearance and from 25.92 to 8.44 on white in dark appearance.

SwiftUI’s prominent blue changed from `#0a7efd` to `#1e88fd` on middle gray and from `#0073f3` to `#005fdf` on amber in both appearances. The new fit interpolates the face and first reflection separately and awaits recapture. For regular glass on black, one SwiftUI light appearance run stayed bright through the 1.5 s sample and darkened after cancellation. Compare the release frame before judging the settled color.

Use **Hold still** to compare the lifted switch at both ends after the fade. With the 50 × 30 pt lens and thinner rim, the error while held outside fell from 6.83 to 4.34 in light appearance and from 5.68 to 4.00 in dark appearance. First press timing remains sensitive to gaps between captured frames.

The table compares the [earlier run](https://github.com/cloakyard/glassloom/actions/runs/51299361311) with the [expanded run](https://github.com/cloakyard/glassloom/actions/runs/51308538122). Each entry is the mean absolute difference from SwiftUI in the control crop, in RGB levels out of 255. Lower is closer. Each shared pointer state and appearance (Aqua and Dark Aqua) has equal weight. Both runs used a teal background with Reduce Motion and Reduce Transparency on and Increase Contrast off.

| Control | Earlier | Refined |
| --- | ---: | ---: |
| Stepper | 86.33 | 4.78 |
| Segmented picker | 69.43 | 6.41 |
| Switch | 14.21 | 3.30 |
| Checkbox | 9.01 | 1.40 |
| Glass toggle | 24.09 | 17.05 |
| Stepped slider | 6.30 | 6.30 |

The flat picker, stepper and switch tracks now retain the background contribution under reduced effects. The disabled checkbox keeps its accent on this Mac. The macOS 27.2.1 reference at 2× was neutral. The unselected glass toggle in Dark Aqua still differs visibly. These runs predate the [solid toggle backdrop hint](#glass-toggle-button).

Add `--check-tracks` to either command to compare standard and reduced effects over teal and plum. If the SwiftUI crop changes by at most one RGB level on average, the Glassloom crop must stay within two levels of its standard appearance. The earlier light picker changed by 74.58 levels at rest while SwiftUI stayed unchanged. The expanded run passed.

At the first 100 ms simulated touch sample, 21 of 24 configurations showed feedback in the expanded run. In the [repeat-press run](https://github.com/cloakyard/glassloom/actions/runs/51315352604) all 24 showed feedback on both 100 ms samples and at 660 ms without committing an edit. A second contact cleared the highlight and disabled presses stayed unchanged. A pixel counts as changed if any RGB channel differs by more than one level from its baseline. The dark standard-motion switch changed 196 pixels on the first press and 1,416 on the second. These samples show feedback onset varies.

On Debian 13 with Xvfb and software Vulkan, [the Large button examples](../crates/glassloom/examples/button/grid.rs) received X11 mouse input at 1× and 2× in both appearances. Browse, Details, Remove, Save and the prominent Soundings button returned to their resting pixels on exit, cancellation and release. Disabled presses left the face and counter unchanged. The first light 2× prominent hold still showed the resting image at 370 ms. A later replay at [bd4bce72](https://github.com/cloakyard/glassloom/commit/bd4bce72) waited for each visible change and checked the action counter. All 20 combinations showed both presses, restored the face on exit and ignored disabled input. First-frame timing remains open.

In a separate Debian 13 run at 1.5× ([9a4d5258](https://github.com/cloakyard/glassloom/commit/9a4d5258)), the Playback example received simulated XInput 2 contacts under Xvfb with software Vulkan. A held checkbox, switch, picker segment, stepper half and Reset button each changed visibly without a callback. Disabled targets stayed unchanged. After a switch drag and reversal, cancellation restored the resting image, including the area previously occupied by a focus ring. The picker also returned to rest on a second contact. These samples followed a 1.3 s hold. Physical touch timing remains unverified.

The [2× switch recordings](#desktop-glass-switch) on macOS 27.2.1 show the exposed track darkening in Aqua and brightening in Dark Aqua during lift. With Reduce Motion the track changed by the first 20 ms sample while the thumb stayed white. Glassloom uses the lift fraction to shade the track and applies the full shade immediately under reduced motion. These pointer checks leave physical touch and display latency open.

### Desktop segmented picker

The native fixture uses SwiftUI’s single-selection segmented picker with three text options. GPUI’s equivalent drives the Clear, Regular and Frosted choices in the preview. Both applications received the same pointer events on macOS 27.2.1 (26B131), M2 Max at 2×, with the blue accent, standard contrast, Reduce Transparency off and Reduce Motion off. The fixture focused the mounted AppKit segmented control for keyboard input. Keyboard Navigation stayed off throughout. [SwiftUI fixture](../reference/interaction/PickerReference.swift) · [Shared replay](../reference/interaction/PickerReplay.swift) · [Apple’s segmented control guidance](https://developer.apple.com/design/human-interface-guidelines/segmented-controls)

| Input | What both controls did |
| --- | --- |
| Press Near, drag to Mid, then Far, then reverse to Mid | The pressed shade followed the pointer. The selected accent stayed on Near and the change count stayed at zero. |
| Release on Mid | The accent moved to Mid and delivered one change. |
| Press Far and release outside | Leaving the group removed the pressed shade. Mid stayed selected. Clicking Far selected it once, and clicking Far again produced no additional change. |
| Press Left from Far, then Space | Left moved only the focus ring. Space selected Mid. Repeated Right presses wrapped the ring from Far to Near, where Space selected Near. |
| Invoke an accessibility press | A separate client read a named radio group with three options and exactly one checked value. Pressing Mid selected it. Disabled accessibility, pointer and key input preserved it. |

The selected face measured 53 pt across the pointer drag in both window appearances and both implementations. A scanline 7 pt above the center measured the accent width and position. Samples in each segment also distinguished a moving pressed shade from an early change of selection. Across 23 phases on teal and plum backdrops, the largest individual RGB-channel difference in these samples was 3/255 in Aqua and 5/255 in Dark Aqua. The width difference reached 1 pt in Aqua when the focus ring touched the accent. Separate samples outside the track verified the keyboard focus position. These measurements cover settled frames in a three-label control. Transition timing, other accents, text scaling and physical touch remain open. [Aqua comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/picker/light.png) · [Dark Aqua comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/picker/dark.png) · [Per-phase measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/picker/results.json)

On Linux ARM64, the same Rust example exposed the Range group and all three radio choices in X11/Openbox and Wayland/Sway. An external AT-SPI client selected Far and read back Far as the only checked choice. These runs exercised accessibility on Mesa software Vulkan. The optical comparison above used macOS Metal. [Linux action receipts](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/picker/linux-atspi.json)

### Progress and capacity

The [SwiftUI fixture](../reference/interaction/IndicatorsReference.swift) places [ProgressView](https://developer.apple.com/documentation/swiftui/progressview) and [Gauge](https://developer.apple.com/documentation/swiftui/gauge) over a plain teal background. The [standalone replay](../reference/interaction/IndicatorsReplay.swift) updates four labeled values, waits 700 ms and takes a window capture and an external accessibility reading. It checks zero, 1%, 25%, 50%, 73%, 99%, completion, reversal to 37%, reset, two rose samples and another reset. The historical Mac stills below used a 450 ms wait.

The 0.3 linear transition fits 215 frames of the first 0 → 25% step from the [activity](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/activity) and [active timer](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/timed/active) SwiftUI runs on macOS 27.2.1 at 2×. Mean absolute edge error of the curve against its fitting samples was 0.44 pt on a 240 pt bar. This measures the curve alone. In a separate Debian 13 X11 replay with software Vulkan, the edge reached 59 pt in both appearances at 1× and 2×. All 192 AT-SPI readings matched the host values. The settled check allows up to two seconds for a late frame after the first screenshot.

The [Mac results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/indicators/results.json) average absolute RGB channel differences on a 0–255 scale over 12 equally weighted captures on macOS 27.2.1 at 2×. Each crop uses the visible track bounds including the empty middle of each ring.

| SwiftUI style | Crop in points | Light | Dark |
| --- | --- | --- | --- |
| Linear progress | 240 × 8 | 0.256 | 0.471 |
| Circular progress | 32 × 32 | 1.855 | 1.525 |
| Linear capacity | 240 × 16 | 0.243 | 0.425 |
| Accessory circular capacity | 58 × 58 | 0.959 | 0.959 |

SwiftUI keeps a small colored cap on the progress bar at zero. The gauge empties. The [verifier](../scripts/verify-indicators.py) measures the filled region independently so reversed fills, stale frames and incorrect colors can fail even if the value is right.

The [six-tint replay](https://github.com/cloakyard/glassloom/actions/runs/51316669723) on macOS 26.7.3 at 1× exposed a timing difference. At the first 450 ms sample after a change to 73% blue, the SwiftUI bar showed 19 pt in Aqua and 5 pt in Dark Aqua with standard effects. The Glassloom bar already showed 174 pt in both. The original report failed because it checked color 24 pt along the track. The [updated comparison](../scripts/compare-control-states.py) checks the leading cap, reports visible widths separately and verifies the target on a second capture 1.2 s later. The original run contains only the early frames.

All four Mac readings were read-only, with the same names, limits and values. SwiftUI reported AXUnknown for both gauges on this build. Glassloom uses AXLevelIndicator. Both apps reported AXProgressIndicator for progress. Linux reported AT-SPI level bars and progress bars. The [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/indicators/linux/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/indicators/linux/dark/results.json) runs used llvmpipe on X11 and Wayland at 1× and 2×.

#### Linux progress and capacity

The [stroke](https://github.com/cloakyard/glassloom/commit/d50b4c07) and [tint](https://github.com/cloakyard/glassloom/commit/4ec591f1) changes reduced mean absolute sRGB channel error from 1.470 to 0.906 out of 255. This comparison weights 192 settled crops equally across both appearances, two scales, four controls and 12 updates. The Debian 13 run used keyboard input in `indicators --study` under Xvfb with software Vulkan. The macOS 27.2.1 reference was converted to sRGB and averaged in 2 × 2 blocks for 1×.

| Control | Before | Refined |
| --- | ---: | ---: |
| Linear progress | 0.764 | 0.514 |
| Circular progress | 2.238 | 1.356 |
| Linear capacity | 1.092 | 0.445 |
| Circular capacity | 1.789 | 1.308 |

Ten samples had higher error at three decimal places. The largest increase was 0.216 at 1% on the light 1× progress ring. The replay checked the visible capacity width before accepting each frame. It cannot establish first-frame timing, spoken feedback or hardware Vulkan performance.

To inspect the six-tint fit in the [example](../crates/glassloom/examples/indicators.rs), use **4**, **7**, **B**, **G**, **P** and **N** in study mode. These set 73% amber, rose, blue, green, purple and gray. In both appearances at 1×, the median of a 2 × 4 px patch inside the right arc was within two levels per channel of the macOS 26.7.3 samples. This measures the fitted colors on teal. Different tints, backdrops and the revised Metal rendering need independent checks.

#### Windows progress and capacity

The 96 DPI Windows replay compares the same linear and circular progress and capacity controls as the 2× SwiftUI reference. It sends 12 host value changes, including zero, one percent, completion, two rose-tinted values and two returns to zero. The four named UI Automation controls expose read-only ranges from zero to one. Waiting removes the range from the two progress controls, keeps both gauges at their last value and restores numeric progress when the total becomes known. [Windows environment](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/indicators/windows/environment.json) · [Light replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/indicators/windows/light/results.json) · [Dark replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/indicators/windows/dark/results.json)

| Style | Largest mean sRGB channel error, light / dark (out of 255) | Largest fill-mask disagreement |
| --- | --- | --- |
| Linear progress | 0.66 / 1.50 | 0.729% |
| Circular progress | 5.82 / 3.88 | 1.855% |
| Linear capacity | 0.76 / 1.01 | 0.052% |
| Circular capacity | 2.16 / 2.16 | 0.803% |

The comparison converts the Mac screenshot through its embedded display profile to sRGB, then averages each 2 × 2 pixel block to match the Windows grid. The solid amber linear fill measures RGB (255, 179, 51) in both apps. The circular progress tint still differs most at full amber in light appearance. The [verifier](../scripts/verify-windows-progress-groups.py) checks the fill direction, tint changes, empty states and restored pictures as well as the external values.

The waiting spinner turned clockwise every 800 ms in both Windows appearances. The waiting bar took 1,900 ms in light appearance and 1,895 ms in dark appearance against SwiftUI’s 1,900 ms. The app’s reduced-motion override held the bar and spinner still. Across count-up and countdown, mean width error stayed within 2.28 pt on a 240 pt track. Replacing a running timer with 50% held the fill at 119 pt beyond the old deadline. Windows timings use timestamps from DWM client readbacks. The largest interval in the waiting recordings was 71.1 ms.

The [Windows recorder](../ports/windows/progress_groups.py) needs at least 60 samples spanning 3,250 ms with every interval below 160 ms. If sampling fails, it keeps the first take in `waiting-rejected.npz` and records one more uninterrupted 4.8-second take. A second failure stops the check. The verifier reports the rejected interval or sample count and checks the replacement against the same motion thresholds. A stalled animation with valid timestamps fails on its first take.

Two independent pre-fix runs stalled a stepped timer at zero, once in each appearance. The window held its 4 pt starting cap for over three seconds and UI Automation still read zero. An early timer callback could repaint before its deadline and leave the view waiting on a task that had already finished. The timer now keeps its wake armed until the monotonic deadline. Three consecutive starts per appearance painted 4, 59, 119, 179 and 239 pt in order and finished with a read-only value of one. Fresh active and inactive Mac replays and X11 and Wayland replays at both scales also passed. System reduced motion on Windows, Narrator speech and physical hardware remain open. [Before and after](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/indicators/windows/timer-wake.json) · [Regression check](../scripts/verify-timer-wake.py)

### Waiting for progress

The [Mac replay](../reference/interaction/ActivityReplay.swift) changes a 25% download to an unknown total, then returns at 50%, waits again and finishes. Two gauges keep their last numeric reading during each wait. The [SwiftUI fixture](../reference/interaction/IndicatorsReference.swift) switches between `ProgressView(value:)` and `ProgressView()`. In a second run it kept the same view and changed the optional fraction to `nil`. In that run ScreenCaptureKit delivered only one complete frame after the first 500 ms of waiting in each appearance, compared with 351 light and 349 dark frames for the explicit switch. Both paths exposed the busy role. We use the explicit switch to measure motion. The sparse recording cannot establish what a physical display presented.

The [captures and scores](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/activity/results.json) are from macOS 27.2.1 at 2×. The [verifier](../scripts/verify-activity.py) uses presentation timestamps, samples the bar centerline and eight spoke centers, and estimates the return period on a 5 ms grid. Both apps measured 1,900 ms per round trip and 800 ms per clockwise turn in each appearance. Glassloom mirrors the sweep after 950 ms and advances the spinner one spoke every 100 ms.

| Mean RGB difference out of 255 | Light before | Light after | Dark before | Dark after |
| --- | ---: | ---: | ---: | ---: |
| Moving bar | 7.587 | 6.336 | 7.437 | 5.741 |
| Spinner | 3.451 | 1.288 | 3.311 | 1.236 |

The first Glassloom recording lagged the native animation despite similar periods. We advanced the initial bar pose by 20 ms and the spinner by 75 ms, then recorded Glassloom again. Each score uses the last available frame at 60 samples per second from 150 ms to 3.5 seconds after the command, without shifting either recording. The crops cover the entire 240 × 8 pt track and 32 × 32 pt spinner. These are calibration results on one backdrop. Check the saved crops with `python3 scripts/verify-activity.py evidence/interaction/activity --check-recorded`. Add `--video` to rebuild the two real-time clips with FFmpeg.

Both Mac apps changed from AXProgressIndicator to read-only AXBusyIndicator with no range and an AX value of zero. Returning to a fraction restored the range. Glassloom also held both controls still with the app’s reduced motion override and resumed movement when cleared. System Reduce Motion and spoken feedback remain unverified for these controls.

The Linux [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/activity/linux/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/activity/linux/dark/results.json) runs used llvmpipe on X11 and Wayland at 1× and 2×. Each run checked three pictures per state. Waiting, resume and restart changed both controls. The reduced and numeric pictures stayed identical within each state. A persistent AT-SPI client originally retained the Value interface after the application removed it. Giving the waiting node a distinct identity made the persistent client and a fresh connection agree on the indeterminate state, absence of Value and restored fractions. The Linux samples establish changes and pauses, with no estimate of cycle length or hardware pacing.

#### Linux desktop motion

The [portal replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/appearance/README.md#reduced-motion) starts the waiting bar and spinner with desktop animations disabled, then changes the desktop setting while the application is idle. It also sets and clears the GPUI app request and each control’s local override. On X11 and Wayland at 1× and 2× in light and dark, both controls matched the earlier static poses in 48 states and moved in 24. AT-SPI kept the progress bars indeterminate and the gauges at 50%. With the app request active, enabling animations on the desktop produced no extra view render between samples.

The [renderer patch](../patches/zed-linux-system-motion.patch) reads the GTK animation preference through the XDG Settings portal. Other portal providers may omit this setting. The app and control requests work independently. The [drag study](#linux-desktop-contrast) checks switch and slider reversals. Reducing motion clears pending slider travel and recoil without ending the drag. New pointer travel can stretch the thumb again once motion resumes.

### Timed progress

The [SwiftUI timer](https://developer.apple.com/documentation/swiftui/progressview/init%28timerinterval%3Acountsdown%3A%29) defaults to counting down. The [reference](../reference/interaction/IndicatorsReference.swift) hides the text labels so the test isolates the track and circular style. The [replay](../reference/interaction/ActivityReplay.swift) starts at 25%, fills over two seconds, counts down over a fresh two seconds and interrupts a third interval with a fixed 50% reading. It checks that value again after the old deadline. The Mac capture runs with the window either active or inactive and checks that state at each external accessibility read. A focus change fails the run.

On macOS 27.2.1 at 2×, the native bar eased between roughly half-second readings. Both apps kept the spinner turning beyond the end of the interval. The bar changed from amber in the [active windows](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/timed/active/results.json) to neutral gray in the [inactive windows](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/timed/results.json). The spinner also dimmed. Both gauges held the original numeric value until interruption.

| Window | Fill error | Countdown error | Fill settled, SwiftUI / GPUI | Countdown settled, SwiftUI / GPUI |
| --- | ---: | ---: | ---: | ---: |
| Active light | 1.376 pt | 1.747 pt | 2500 / 2483 ms | 2483 / 2417 ms |
| Active dark | 2.224 pt | 1.158 pt | 2517 / 2467 ms | 2467 / 2417 ms |
| Inactive light | 1.563 pt | 1.144 pt | 2500 / 2467 ms | 2467 / 2433 ms |
| Inactive dark | 1.908 pt | 1.365 pt | 2500 / 2467 ms | 2483 / 2417 ms |

The [verifier](../scripts/verify-timed.py) samples the last presented frame at 60 samples per second from 100 ms to 3 seconds after each command. Error is the mean absolute difference between filled lengths on a 240 pt track. Settling is the first sample within 2 pt of the final cap or full width. The largest early finish was 66 ms on this grid. Replay clips join the first three seconds of each direction at real speed. The study covers one duration, width, tint and backdrop. It does not establish equivalent behavior for long intervals or a physical display.

Glassloom uses monotonic endpoints, sleeps before the first tick and steps without interpolation when reduced motion is requested. The linear indicator exposes the displayed fraction and the spinner reports busy. The native timer views with empty labels returned AXUnknown without a numeric range or value. Glassloom deliberately keeps its read-only roles. Both apps returned to AXProgressIndicator at 50%.

On Linux, the [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/timed/linux/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/timed/linux/dark/results.json) runs sampled 22 window images and matching AT-SPI readings per configuration on X11 and Wayland at 1× and 2× with llvmpipe. The stepped bar reached each quarter while the companion spinner remained pixel-identical. This exercised timer wakeups independently of continuous animation. These samples check direction, endpoints, interruption and the app override. Desktop Reduce Motion, spoken announcements, native Windows and hardware Vulkan remain open.

### Desktop stepper

In the [macOS 26.7.3 Quartz replay](https://github.com/cloakyard/glassloom/actions/runs/51413655836) at 1×, both controls reached 20 after re-entry and 0 after dragging from Up to Down. The earlier 850 ms still could fall on either side of the last repeat. New recordings compare the lower arrow before repeat and while held at the minimum. Scrub **Cross to lower arrow** to inspect the transition.

The [Linux replay](../ports/linux/stepper.py) crosses the seam while holding, resumes on the opposite arrow and tests keyboard, Escape and AT-SPI takeover separately. Each handoff checks the value past the first repeat deadline, tests for a stuck highlight and checks again after release.

The [SwiftUI Stepper](https://developer.apple.com/documentation/swiftui/stepper) in the [native fixture](../reference/interaction/StepperReference.swift) uses a hidden label, a range of 0 through 20 and a step of two. Both windows ran the [same pointer replay](../reference/interaction/StepperReplay.swift) on macOS 27.2.1 at 2×. The verifier centers the 40 × 48 pixel crop in each window, accounting for GPUI’s one additional point of window height. The measurements cover the default compact face on one teal background.

| Appearance | First repeat, SwiftUI / Glassloom | Median later interval, SwiftUI / Glassloom | Resting RGB error | Held RGB error |
| --- | --- | --- | --- | --- |
| Light | 509 / 520 ms | 97 / 101 ms | 1.947 / 255 | 1.930 / 255 |
| Dark | 507 / 514 ms | 101 / 103 ms | 2.201 / 255 | 2.402 / 255 |

The [recorded runs](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/stepper/results.json) matched values and callback counts at all 14 checkpoints in both appearances. A press changed the value before release. A hold repeated up to the bound. Dragging out after pressing Down kept the change from 10 to 8 without another callback. Times reflect observed value changes sampled about every 8 ms. Each median covers three intervals in one hold. Error is the mean absolute difference across the crop’s RGB channels.

An external macOS client found Quantity as an AXIncrementor and changed 10 → 12 → 10. In both apps the client then followed the parent’s increment and decrement links to two 20 × 12 pt AXButton children. It checked their arrow subroles, positions and order, then pressed them to reproduce 10 → 12 → 10. The [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/stepper/linux/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/stepper/linux/dark/results.json) Linux runs exercised an AT-SPI spin button, value snapping, Tab focus, arrow keys, Home, End, pointer repeat and drag cancellation on X11 and Wayland at 1× and 2× with llvmpipe. The [Windows replay](#windows-layout-and-range-controls) uses UI Automation. Spoken announcements, Mac keyboard behavior, hardware Vulkan and the optional live glass background remain unverified.

### Desktop checkbox

A SwiftUI `Toggle` with the checkbox style bound to two Boolean sources shows a dash when the values disagree. On macOS 27.2.1, clicking either mixed order selected both items. Only the item that was off changed. A second click on a checked group cleared both. An external AXPress on the mixed group produced the same result as a click. Both controls reported AXCheckBox, with values 0 for off, 1 for on and 2 for mixed. The switch uses the same role with the AXToggle subrole.

The [shared replay](../reference/interaction/CheckboxReplay.swift) records five held frames per appearance and renderer. The initial run captured 20 binding checkpoints. The keyboard follow-up split disabled input into separate steps for a total of 22. SwiftUI tracks the pointer in a modal loop, so held frames measure appearance only. Moving outside removed the highlight, reentry restored it and releasing outside canceled the action. In [the standard run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/checkbox/results.json) the face stayed 16 points square. After matching the curvature on teal, the worst mean absolute RGB error on the separate plum background was 2.91 levels out of 255. The comparison converts each tagged capture to sRGB and compares all pixels inside the 16-point square at 2×.

With [Keyboard Navigation enabled](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/checkbox/navigation/results.json), both windows focused the checkbox and Space resolved a mixed selection. After the host disabled that focused control, AXPress and a mouse click left both items alone. On this Mac, SwiftUI kept a visible ring and a subsequent Space changed the selection despite AXEnabled being false. Glassloom clears focus and blocks all three inputs. The report records the differing selection separately and splits out images whose focus rings differ, including the reenabled plum samples. The finding applies to this fixture and OS build.

The [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/checkbox/linux/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/checkbox/linux/dark/results.json) Linux runs cover X11 and Wayland at 1× and 2× on llvmpipe. Each run checks 21 states and seven host callbacks, including clicking the visible label, Tab, Space and AT-SPI activation. The mixed state is indeterminate. The disabled control drops its click action. The 1× reference averages each 2×2 block of the native face. For the three held Wayland frames with a cursor over the box, the grader excludes the rectangle from one point left of center and the vertical midpoint to the bottom right. The other face comparisons use the full square. These checks cover the accessibility trees and actions. Spoken output, physical Vulkan and live Windows input remain open.

### Glass toggle button

The same two Boolean sources drive a SwiftUI `Toggle` with `.toggleStyle(.button)` and `.buttonStyle(.glass)` and a GPUI `GlassButton::toggle`. Off and mixed have the same unselected glass face. AXCheckBox with the AXToggle subrole distinguishes them with values 0 and 2. Only value 1 gets the accent. The mixed orders both resolved to on after a click. The button tracked a selected press through drag-out and reentry, then cleared both values on release. An external AXPress selected both from mixed.

With Reduce Transparency on macOS 26.7.3 at 1×, the [unselected SwiftUI toggle](https://github.com/cloakyard/glassloom/actions/runs/51308538122) and [menu](https://github.com/cloakyard/glassloom/actions/runs/51311545835) had identical interior colors on teal and plum in both appearances. A [solid toggle](integration.md#add-a-toggle-button) can use the same color calculation without reading the framebuffer. The menu calibration settings remain independent.

In the [macOS 26.7.3 replay](https://github.com/cloakyard/glassloom/actions/runs/51315352604), the reduced face matched SwiftUI within one RGB level per channel in a 3 × 12 px strip left of the label on teal, plum, black, gray, white, amber and blue. Across the same reduced-effect states as the preceding run, mean absolute error including edges and text fell from 16.52 to 7.46 out of 255. On the opaque selected blue face, Glassloom keeps black text for 5.23∶1 contrast. SwiftUI used white in Dark Aqua at 4.02∶1.

With standard effects, the [Metal replay](https://github.com/cloakyard/glassloom/actions/runs/51324033537) matched the SwiftUI toggle interior within two RGB levels on teal and plum. After 1.5 s on a new field, the largest differences were 155 on gray in Aqua and 133 on amber in Dark Aqua. SwiftUI used white lettering on black and gray and black lettering on white and amber in both appearances.

The [next 1× Mac replay](https://github.com/cloakyard/glassloom/actions/runs/51336132391) exposed a timing difference. On black, the SwiftUI Aqua toggle still read 165 at 1.5 s, then 70 while pressed and 19 after release outside. The action already read 19 at rest. Both controls settled at 88 on middle gray in both appearances. Glassloom uses the settled colors when the host supplies a uniform backdrop. It does not delay the change on black.

The [14-control repeat](https://github.com/cloakyard/glassloom/actions/runs/51581896353) on macOS 26.7.3 at 1× reproduced the delay on the regular glass button too. With standard effects in Aqua on black, SwiftUI’s interior stayed at 165 through the second sample, dropped to 145 on press and reached 18 after dragging out and releasing. Glassloom measured 19, 38 and 19. Compare the first two frames and the cancelled frame separately. All 56 pointer runs matched in settled values and action counts, including the runs with reduced effects. The direct contacts were simulated on the Glassloom side.

On Linux X11 with software Vulkan, [the revised contour](https://github.com/cloakyard/glassloom/commit/9dbcb8d2) reduced the toggle’s mean absolute RGB error in the inner 2 pt from 20.71 to 9.11 out of 255 during a hold and from 13.41 to 2.21 after release outside. The 48 comparisons include black, gray, white and amber in both appearances at 1× and 2×, at rest, held and cancelled. Each uses the corresponding SwiftUI stage, including the delayed Aqua sample. The 2× frames were area averaged to 1×. Across all stages the 92 × 28 pt crop including lettering went from 28.25 to 20.08. The viewer scores separate 2 pt bands inside and outside the nominal 88 × 24 pt face. New Metal output and moving artwork need separate checks.

The [Mac captures](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/toggle-button/results.json) span 22 binding checkpoints and eight held or dragged frames per appearance. They use standard display accessibility settings, blue accent, 2× scale and Keyboard Navigation off on macOS 27.2.1. The disabled state rejected accessibility, pointer and Space attempts. The enabled, unfocused control also ignored Space in this configuration.

With [Keyboard Navigation enabled](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/toggle-button/navigation/results.json), both controls took focus and Space selected both items from mixed. Both kept a visible ring when disabled. SwiftUI stopped reporting AXFocused on the disabled node, while Glassloom retained it. After AXPress and a click left the disabled selection untouched, Space still selected both items in SwiftUI. Glassloom blocked the change. This was the only selection difference in 22 checkpoints in each appearance. The grader records that difference and omits the mismatched frame from color scores.

After conversion to sRGB, the mean absolute error per channel over the selected fill was 0.08 out of 255 in each appearance. The selected press measured 0.34 in light and 0.10 in dark. Including the label and edges, the selected face measured 6.18 and 5.63. On the separate plum background the accent stayed blue. A muted selected button still reflects light along its edges. After keeping the highlights over the gray tint, its rim measured 11.75 in light and 8.17 in dark.

The grader compares the central 88 × 24 points, samples the fill in two strips 35–40 points from the center and measures the top and bottom point of the central 64-point span separately. It averages the native 2×2 pixel blocks for 1× references. Held Wayland samples exclude the cursor footprint from one point left to 14 points right of center below the midpoint. Linux focus and Space frames use the mixed and on reference faces respectively. The focus ring sits outside the face measurement.

The [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/toggle-button/linux/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/toggle-button/linux/dark/results.json) runs cover X11 and Wayland at both scales on llvmpipe. Each recorded 26 AT-SPI states and seven callbacks. Tab focused the button and Space activated it. The disabled control retained focus without a click action. The pinned AccessKit adapter exposes both a toggled button and a switch as an AT-SPI toggle button, but only the switch mapping in this pair reports disabled correctly. Linux type metrics differ from the Mac. The worst full-face error reached 24.20 even though the fill stayed below 4.8. These measurements do not establish typography, spoken output or hardware parity.

The Windows GNU target passed `cargo check` for the example and external API test with and without `windows-glass`. Live Windows input and rendering remain open.

### Desktop glass switch

The [SwiftUI fixture](../reference/interaction/SwitchReference.swift) uses a standard `Toggle` with `.toggleStyle(.switch)`. The [GPUI fixture](../src/control_study.rs) uses the public [GlassSwitch](../crates/glassloom/src/switch.rs). Both received the [same pointer and keyboard events](../reference/interaction/SwitchReplay.swift) in key windows on an M2 Max running macOS 27.2.1 (26B131) at 2×. The blue accent, standard contrast, motion and transparency were active. ScreenCaptureKit recorded complete window frames with the cursor hidden. Each 160 × 104 px crop is centered on the control to account for the 1 pt difference in window height.

**When a change commits.** All 36 checkpoints agreed on the Boolean value and cumulative change count in Aqua and Dark Aqua. Each run produced seven changes. Starting off, dragging to 1 pt left of center kept the preview off. At the midpoint the preview moved right, while the binding stayed off. Dragging back and releasing preserved the old value. Dragging straight up from the left also preserved it. Releasing 45 pt to the right of center committed the on state even though the pointer had left the track. A click toggled either way. Space worked after explicitly focusing the mounted NSSwitch and the GPUI control. A separate accessibility client found one named AXCheckBox with the AXToggle subrole and pressed it. The disabled control ignored pointer, Space and accessibility attempts.

**How the thumb moves.** The resting white centerline was 32 pt wide in both apps. On press the white face gave way to a lens. The distance between the two darkest side strokes measured 50.5 pt in SwiftUI and 51.5 pt in GPUI. These strokes reached 52.5 pt apart during travel in SwiftUI and 52.5–53 pt in GPUI. Rim span and white width measure different features. The Rust control keeps its 54 × 24 pt hit area fixed. Its lens samples farther from the center to shrink the apparent track height from 24 to about 18 pt. It adds up to 1.5 pt of width and takes up to 1 pt off the height during travel.

| Measurement | Aqua | Dark Aqua |
| --- | ---: | ---: |
| Mean absolute thumb center difference | 0.45 pt | 0.81 pt |
| Mean absolute rim span difference | 0.54 pt | 0.53 pt |
| Mean RGB error at five resting stops, out of 255 | 1.68 | 1.81 |
| Mean RGB error at 17 held stops, out of 255 | 6.89 | 7.82 |
| SwiftUI settling time after crossing or reversing | 467–482 ms | 472–474 ms |
| GPUI settling time after crossing or reversing | 488–499 ms | 492–507 ms |

The [verifier](../scripts/verify-switch.py) samples the last presented frame every 10 ms through 350 ms after each of four drag commands. It measures the darkest stroke on each side across four central pixel rows. The RGB scores cover the entire 70 × 36 pt area around the control, including the background. For two longer holds per appearance we followed travel through 700 ms. Both implementations overshot by 1.25 pt. Settling is the first presentation after which the center stayed within 0.5 pt of the target for the rest of the hold. GPUI settled 17.5–34.8 ms later. After four releases per appearance, the time to recover at least 31 pt of white differed by at most 4.7 ms. The half-speed clips align input commands and show excerpts, with all timestamps retained in the frame archives.

GPUI’s spring is an empirical fit. The GPUI rim remains more uniform and the blue transition differs, especially while held. The comparison covers two solid backgrounds on one display. VoiceOver announcements, physical touch and Windows still need dedicated switch measurements.

On Linux, an external AT-SPI client found the AccessKit switch as a toggle button and checked the pressed state before and after two actions. The initial and restored switch pixels matched. X11 and Wayland crops agreed in light and dark at 1× and 2× on Mesa llvmpipe. The [offscreen checks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/offscreen.txt) exercise lens contraction on Metal and software Vulkan. The original Linux run covers resting geometry and accessibility actions. The [release study](#switch-release-and-interruption) adds pointer travel.

[Measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/results.json) · [Aqua replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/light.mp4) · [Dark Aqua replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/dark.mp4) · [Linux light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/linux/light/results.json) · [Linux dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/linux/dark/results.json)

#### Repeated switch crossings

The [paired measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/travel/summary.json) cover 48 crossings per implementation on macOS 27.2.1 at 2×. Each window starts off. The pointer holds the lens up for six round trips, reverses at three earlier times, cancels on the original side, then releases on the opposite side during travel. The binding must change just once, on that final release. [The first comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/travel/first/results.json) used an initial SwiftUI recording and the earlier GPUI switch to guide tuning. The [repeat](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/travel/repeat/results.json) recorded fresh windows in reverse order, starting with the revised switch in Dark Aqua.

The earlier spring waited for displacement to build from zero velocity. A new drag from rest now starts with a velocity of 1.6 track lengths per second toward its destination. In-flight turns retain the original momentum rule. The lens reaches peak stretch after 165 ms. A reversal carries the existing stretch into the next movement so the edge stays continuous. Settled dimensions, click behavior and motion overrides are unchanged.

| Compared with SwiftUI, both runs | Earlier | Revised |
| --- | ---: | ---: |
| Mean absolute difference in midpoint crossing | 12.46 ms | 8.94 ms |
| Largest difference in midpoint crossing | 27.81 ms | 31.16 ms |
| Mean absolute center error | 0.580 pt | 0.528 pt |
| Mean absolute rim span error | 0.499 pt | 0.348 pt |
| Mean span at maximum stretch | 52.66 pt | 52.50 pt |
| Mean center error after reversing at 90 ms | 0.654 pt | 0.980 pt |
| After reversing at 150 ms | 0.617 pt | 0.434 pt |
| After reversing at 230 ms | 0.884 pt | 0.889 pt |

The [grader](../scripts/verify-switch-travel.py) compares the last presented frame at 10 ms intervals through 350 ms of travel, or 400 ms from a reversal. The midpoint is the first recorded frame that reaches or passes the center. The settled crop is 70 × 36 pt at 700 ms. Timing varies between runs. Width error fell in all four appearance and order combinations, but center error rose in the first dark run and the light repeat. The earliest turns and the largest timing miss still need work.

**Rim shape and color.** A trial that narrowed the held thumb by 1 pt matched the native 50.5 pt distance between the darkest strokes. It moved the visible boundary inward, increasing held crop error from 6.36 to 7.37 levels in light mode and 7.96 to 8.91 in dark mode on the initial press. The shipped geometry keeps the wider outline. In the two full comparisons, settled crop error remained about 7.1 levels out of 255. The bright reflection in dark mode still differs from SwiftUI.

The [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/travel/linux/light/drag-results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/travel/linux/dark/drag-results.json) Linux replays cover 42 checkpoints per window on llvmpipe, X11 and Wayland at 1× and 2×. Sampled stretch reached 1–2 pt beyond the held span in both directions. These four samples per leg check geometry and release behavior. Only the Mac comparison measures midpoint timing from presented frames.

[Light replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/travel/first/light.mp4) · [Dark replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/travel/first/dark.mp4) · [Run the comparison](integration.md#add-a-glass-switch)

#### Short switch turns and reflections

A requested 90 ms excursion lasted [116.23 ms](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/braking/first/results.json) in one GPUI recording. The earlier replay read the host state on the main thread before posting the return. That made the outward delay depend on how quickly each app could answer. The [new replay](../reference/interaction/SwitchReplay.swift) posts both pointer events before reading state. It measures the time between posts, preserves the original frame timestamps and checks that only the final release commits.

**24 turns from both ends of the track.** In each appearance we tried 90, 150 and 230 ms, then reversed the order, first from the left and then from the right. The largest difference in outward duration between SwiftUI and the revised switch was 1.71 ms. The [grader](../scripts/verify-switch-braking.py) uses the most recent recorded frame every 10 ms for 400 ms after the return. Values below are mean absolute differences in thumb position from SwiftUI.

| Requested turn | Previous | Strong braking trial | Revised |
| --- | ---: | ---: | ---: |
| 90 ms | 0.582 pt | 0.467 pt | 0.333 pt |
| 150 ms | 0.444 pt | 0.602 pt | 0.396 pt |
| 230 ms | 0.483 pt | 0.428 pt | 0.533 pt |
| All turns | 0.503 pt | 0.499 pt | 0.421 pt |
| Worst individual turn | 0.866 pt | 0.909 pt | 0.683 pt |

The revised spring reduces the inherited speed by the square of the untraveled fraction. Short turns keep some outward motion. Near the far end the adjustment approaches zero. Mean error fell from 0.519 to 0.425 pt starting on the left and from 0.487 to 0.417 pt starting on the right. The late turn still varies. The three builds share the same SwiftUI recordings, and the revised build ran last. This comparison measures posted input and captured frames. It cannot establish physical input latency or GPU frame pacing.

[Matched turns](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/braking/paired/results.json) · [Light replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/braking/paired/light.mp4) · [Dark replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/braking/paired/dark.mp4)

**Rejected trial.** The stronger version halved the inherited speed and added a return impulse proportional to the cube of the remaining travel. In the [earlier two capture orders](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/braking/summary.json) it missed the reversal target, rising from 0.623 to 0.633 pt across 12 turns. Those files label this trial `gpui`. The matched experiment labels it `strong`. The 48 ordinary crossings in the earlier experiment bracketed the midpoint with median capture intervals of 9.19 ms in SwiftUI, 9.09 ms in the previous build and 8.93 ms in the trial. A single-frame timing difference can dominate a small apparent change. We retained the failed result separately.

**Dark reflections.** A thin stroke just outside the upper and lower edges separates the highlight from the background. It fades with lift and Clear strength, disappearing by Regular. The effect requires an active window and a real glass lens. The initial full outline shaded the flanks and the interior too much. The [final check](../scripts/verify-switch-rim.py) measures a 2 pt band on either side of the nominal capsule boundary, isolating pixels over 13 pt above or below the center. The values are mean absolute RGB differences on a 0–255 scale.

| Dark reflection | Previous | Revised |
| --- | ---: | ---: |
| Mac, left on teal | 21.64 | 15.34 |
| Mac, right on teal | 13.40 | 12.33 |
| Mac, left on plum | 12.70 | 11.83 |
| X11 at 2×, left on teal | 23.42 | 17.77 |
| Wayland at 2×, left on teal | 31.69 | 26.88 |

Plum was reserved for validation of this change. Interior scores stayed unchanged and the full crop improved in each dark comparison. The thin colored glints in SwiftUI remain more pronounced. Linux uses llvmpipe. The Wayland capture includes the pointer, which affects absolute errors. At both scales the middle two points of the held thumb stayed pixel-identical to the earlier Linux build. At startup the final lens matched an independent warmed window for the same desktop, appearance and scale. Historical startup tests retain their original reference.

[All rim measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/braking/rim.json) · [How to reproduce these checks](integration.md#add-a-glass-switch)

#### Switch release and final pixels

On a short drag, the lifted glass continued to stretch while the pointer was down. After release the white thumb sometimes moved again around 600 ms, long after it looked still. We kept the 700 ms spring while held and tapered the last 140 ms of any shortened return. The thumb now stops at the earlier of the original spring end and 480 ms after release. A new drag inherits the speed of the tapering thumb.

[Release measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/settle/results.json) · [Light replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/settle/light.mp4) · [Dark replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/settle/dark.mp4)

In each active 2× Mac window we clicked, released early and late, turned back and repeated the click in both directions. The [grader](../scripts/verify-switch-settle.py) compares each 160 × 104 pixel crop to a separate click at the same endpoint in the same app and appearance. The settling time is the first recorded frame after which every RGB channel stays within five levels of that reference. The tolerance allows for small color changes at SwiftUI’s rim. The lower strip of each replay magnifies the thumb edge 8× at quarter speed.

| 20 releases in light and dark | Median settle time | Mean absolute difference from SwiftUI | View renders after release |
| --- | ---: | ---: | ---: |
| SwiftUI | 489.28 ms | — | Unmeasured |
| Glassloom at `7821739d` | 668.54 ms | 165.67 ms | 1,456 |
| Earlier stop timed from movement | 459.86 ms | 74.44 ms | 982 |
| Earlier stop timed from release | 480.97 ms | 17.48 ms | 1,164 |

Starting the timer at movement made late drags finish too soon, at a median 288.18 ms against SwiftUI’s 503.92 ms. Timing from release brought them to 489.69 ms. All 20 revised releases reached an exact match by 504.18 ms and stayed exact through the last sample. The host recorded no additional view renders between its two idle checks, roughly 810 and 1,020 ms after release. Those counters measure calls to the specimen’s render method. GPU submissions and presentation deadlines require separate tests.

**Turns while held.** Adding a small return impulse near the far edge reduced average center error across [24 turns](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/settle/turns/results.json) from 0.431 to 0.389 pt. At 230 ms the error fell from 0.501 to 0.371 pt. At 150 ms it grew from 0.414 to 0.429 pt, and overall width error rose from 0.684 to 0.703 pt. These recordings isolate the held turn and precede the final change to the release timer.

**Late recoil.** In 96 held crossings on macOS 27.2.1 at 2×, the darkest rim pixels placed Glassloom 0.25 pt beyond SwiftUI from 520 to 580 ms. Interpolating the minimum with its two adjacent pixels put the mean difference closer to 0.06–0.16 pt across those samples. The desktop spring now damps the residual after 450 ms and tapers the held finish to zero velocity. Its first rebound and the 480 ms click curve are unchanged. Check the revised effect on Metal before treating the residual as resolved.

We compared the Rust curves at `ee5dee29` and `76cb7fe9` against those SwiftUI pointer recordings, sampling the last available frame every 10 ms from 450 through 700 ms. Aligning each crossing at the track midpoint reduced mean absolute center error from 0.0737 to 0.0515 pt. Measuring from input instead increased it from 0.0579 to 0.0909 pt. The calculated curve crossed halfway at 103 ms and the recorded median was 140 ms. Only the recording includes presentation and capture delay. Neither comparison measures the first press on the revised renderer.

**Linux endpoints.** Across [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/settle/linux/light/settle.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/settle/linux/dark/settle.json) windows, all 80 releases still differed from the endpoint at the 120 ms sample. At 600 and 1,000 ms every window matched a separate click pixel for pixel. We also checked the callback sequence and accessible value on X11 and Wayland at 1× and 2×. These llvmpipe snapshots leave the motion between samples, hardware Vulkan, physical touch and Windows unverified.

#### Switch stretch through a turn

On the Mac reference the glass briefly narrows when a drag reverses near maximum stretch. The previous spring carried the current width into another expansion, which left the lens too wide for much of the return. The revised switch carries both width and its rate of change through the turn. A cubic curve relaxes that inherited deformation over 150 ms. Tension reduces the next stretch and can briefly compress the lens. The thumb can coast on short excursions. The return impulse grows as the thumb crosses the middle of the track.

We compared the switch at `9a507530` with the revision and SwiftUI in active light and dark 2× windows on macOS 27.2.1. Each delay has eight turns across both starting sides and appearances. The [same replay](../reference/interaction/SwitchReplay.swift) posted each pair of pointer events without reading the app’s state between them. The [grader](../scripts/verify-switch-braking.py) samples the last available frame every 10 ms for 400 ms from the actual return post. Both measurements use the darkest left and right rim positions on the centerline. Each cell shows mean absolute error against SwiftUI in points, before and after.

| Outward drag | Position error | Rim width error |
| --- | ---: | ---: |
| 90 ms | 0.379 → 0.329 | 0.441 → 0.229 |
| 150 ms | 0.623 → 0.411 | 0.738 → 0.410 |
| 230 ms | 0.512 → 0.356 | 0.863 → 0.431 |
| **First 24 turns** | **0.505 → 0.365** | **0.680 → 0.357** |
| 120 ms | 0.475 → 0.508 | 0.586 → 0.264 |
| 190 ms | 0.446 → 0.423 | 0.901 → 0.453 |
| 280 ms | 0.778 → 0.630 | 0.864 → 0.645 |
| **24 additional turns** | **0.566 → 0.521** | **0.784 → 0.454** |

[First measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/stretch/matched/results.json) · [Light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/stretch/matched/light.mp4) · [Dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/stretch/matched/dark.mp4)

[Additional timings](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/stretch/holdout/results.json) · [Light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/stretch/holdout/light.mp4) · [Dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/stretch/holdout/dark.mp4)

We froze both builds before the additional timings and reversed the order of apps and appearances. Across both sets the largest difference in outward duration from SwiftUI was 1.955 ms. Width improved at all six timings. In the second set the mean position error at 120 ms rose by 0.033 pt, the left-start mean grew from 0.530 to 0.557 pt and the worst individual turn grew from 1.024 to 1.098 pt. Frame delivery varies between runs. These measurements cover Mac pointer input. Physical touch, speed changes during repeated turns and cross-platform consistency remain open.

### Switch reversals and Reduce Motion

In this [second desktop replay](../reference/interaction/SwitchReplay.swift) the pointer crossed the center, then reversed after a requested 90, 150 or 230 ms. The script allowed the thumb to settle before the next turn. Releasing on the original side caused no change. Two more drags released about 100 ms into travel, one in each direction. Both implementations committed exactly once per early release and agreed on the binding at all 15 checkpoints in both appearances and motion settings. The input times in the [results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/interruptions/results.json) include scheduling delays.

**Momentum.** At the earliest reversal the native thumb continued briefly in its original direction. The old GPUI spring restarted with zero velocity. The new spring carries velocity from the current trajectory, weighted by the remaining distance to the original destination. This empirical fit gives earlier turns more momentum. Each score below is mean absolute center error in points. We used the last presented frame at 10 ms intervals from the reversal through 400 ms, including both endpoints, without shifting either recording to align peaks.

| Standard motion | Aqua before → after | Dark Aqua before → after |
| --- | ---: | ---: |
| Reverse at 90 ms | 1.34 → 0.82 | 1.57 → 0.42 |
| Reverse at 150 ms | 0.76 → 0.59 | 0.70 → 0.63 |
| Reverse at 230 ms | 0.30 → 1.19 | 0.34 → 0.81 |

The first two turns improved, while the latest lost accuracy. At 230 ms a [fresh repeat](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/interruptions/repeat.json) measured 0.29 pt in Aqua and 1.38 pt in Dark Aqua. Repeating both windows also changes frame delivery and the actual reversal time. These runs cannot isolate a cause for the variation.

**Mac Reduce Motion.** On macOS 27.2.1 at 2× the native switch still traveled, with a 31.5–32 pt white core throughout the recording. The previous GPUI implementation instantly moved a lifted lens. The new Mac implementation keeps the white thumb and suppresses lift and stretch. Across three turns, average center error dropped from 4.63 to 0.30 pt in Aqua and from 4.75 to 0.40 pt in Dark Aqua. The verifier follows the white core under Reduce Motion and the midline rim while lifted. Both apps recorded the system preference as enabled. The app’s explicit instant mode remains available separately.

**iPhone touch.** On the iPhone 17 Pro simulator running iOS 26.2 at 3×, XCTest dragged the SwiftUI switch from left to right and back. The accessible value went from off to on and back to off. The white resting core measured 37 pt and the held glass rim spanned 58 pt in both directions, even with Reduce Motion enabled. UIKit confirmed the setting before each replay. These are distinct measures of the white core and lifted rim from the simulator movie. Touch behavior still needs physical device validation. The Rust switch currently targets desktop input.

[Mac half-speed replay in Aqua](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/interruptions/light.mp4) · [Dark Aqua](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/interruptions/dark.mp4) · [iPhone measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/ios/switch.json) · [Standard touch](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/ios/standard/switch.mp4) · [Reduced touch](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/ios/reduced/switch.mp4)

### Switch release and interruption

Where should a switch land if the pointer moves right and lifts on the left without another drag event? The Mac switch uses the **release position**. The previous Rust implementation used the last drag event. A click with no drag still toggles in either direction.

We ran the [same six gestures](../reference/interaction/SwitchReplay.swift) against SwiftUI, the switch from `edd29d5` with the new replay harness, and the updated control with `.finish_drag_when_disabled(true)`. Each case began off. These outcomes repeated in Aqua and Dark Aqua on macOS 27.2.1 at 2×. The [verifier](../scripts/verify-switch-lifecycle.py) checks the binding, cumulative changes and the presented thumb independently at 33 checkpoints per run.

| Gesture | SwiftUI | Before | Glassloom with opt-in |
| --- | --- | --- | --- |
| Drag right, press Escape, release right | On | On | On |
| Disable during a rightward drag, release while disabled | On | Off | On |
| Disable, restore and release on the right | On | Off | On |
| Remove and remount before release | Off | Off | Off |
| Last drag right, release left | Off | On | Off |
| Last drag left, release right | On | Off | On |

When disabled mid-drag, the native thumb turned white on the preview side while the bound value stayed off. Restoring the control before release brought the lens back. Removing the switch entirely discarded the drag. A final independent click proved that the replacement still worked. The eight changes in the native and updated runs include four successful drag releases, three host resets and that final click. The default Rust policy still cancels on disable so existing apps can rely on disabling to suppress a pending callback. The opt-in only preserves an existing drag.

[Mac results and geometry](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/lifecycle/results.json) · [Release on the opposite side](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/lifecycle/light-late-left.mp4) · [Disable and restore](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/lifecycle/dark-restored.mp4). The clips show SwiftUI, the earlier build and Glassloom from left to right. They align the start of each input phase at half speed.

**Linux pointer travel.** On Mesa llvmpipe, X11 and Wayland ran [the pointer replay](../ports/linux/switch-drag.py) in light and dark at 1× and 2×. Each of eight windows passed 42 checkpoints. AT-SPI continued to report the committed value during the preview. Disabled switches lost their click action, and removal cleared both the visual and accessibility nodes. The host logged two initial accessibility changes and eight pointer changes. The last click restored off and the pixels stayed unchanged for another half second.

We sampled each direction about 85, 158, 310 and 760 ms after issuing the move. The rim widened from 51–51.5 pt at rest under the pointer to a sampled maximum of 52–53 pt. The thumb center overshot by 1 pt and settled 9 pt from center. The Mac SwiftUI peak in the [continuous recording](#desktop-glass-switch) was 52.5 pt. Linux snapshots bracket capture requests, so they cannot resolve the exact peak or frame delivery latency.

**First press in the original drag study.** In an earlier run, all six windows sampled about 320 ms after the press helper returned still showed a white thumb. The other two sampled at 950 ms showed a lens. The helper waits 50 ms after sending the press. We kept the earlier `first-hold.png` and timing record beside each window and used a 950 ms hold in all eight travel runs to separate sustained drag behavior from first-use latency. These runs used software Vulkan. Hardware timing, physical touch, Windows and spoken feedback need separate checks.

[Linux light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/lifecycle/linux/light/drag-results.json) · [Linux dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/lifecycle/linux/dark/drag-results.json) · [Reproduce the study](integration.md#add-a-glass-switch)

### First switch press on Linux

**Edge continuity.** A [macOS 26.7.3 recording](https://github.com/cloakyard/glassloom/actions/runs/51336132391) showed a 32-level rim change in the first simulated Dark Aqua switch contact frame while the center changed by two levels. The [desktop fade](https://github.com/cloakyard/glassloom/commit/bd4d6724) accounts for the resting thumb’s opacity. [Linux](https://github.com/cloakyard/glassloom/commit/e4d7ac0a) also keeps fractional bounds through the lift.

On X11 with software Vulkan, frozen switch and slider frames covered black, teal and white at 1×, 1.25×, 1.5× and 2×. At 1.25×, the largest single-channel change from rest to 1 ms fell from 255 to 1 on the switch and from 254 to 9 on the white slider thumb. All 36 release endpoints matched rest at 280 ms, including a second slider with 85% opacity. These fixed-time samples measure visual continuity. They cannot establish input latency or the result on Metal.

A switch can be the first thing in a window to draw glass. The resting thumb is a white quad. On software Vulkan, waiting until the first press to draw a lens skipped the transition entirely. After a one-second pause, the first screenshot showing the white core gone took a median **442 ms** without preparation and **73 ms** with it. The eight prepared windows each showed four to eight intermediate samples. Their settled crops matched the unprepared runs byte for byte.

[Watch light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/lift/light.mp4) · [Watch dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/lift/dark.mp4) · [Timing records](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/lift/results.json). Left to right, the clips show SwiftUI, unprepared Linux and prepared Linux on X11 at 2×. The replay runs at quarter speed, holds each Linux screenshot until the next one completes and holds the last Mac pose before the next gesture. There are no interpolated frames.

| Press after a one-second pause | White core gone | Halfway to held color | 95% of held color |
| --- | --- | --- | --- |
| SwiftUI, Aqua and Dark Aqua | 68–69 ms | 113–119 ms | 183–192 ms |
| Linux without preparation, eight windows | 418–473 ms | 418–473 ms | 418–473 ms |
| Linux with preparation, eight windows | 67–93 ms | 127–150 ms | 199–215 ms |

The pause applies to Linux. The [Mac reference](../reference/interaction/SwitchReplay.swift) posts a local AppKit event and uses ScreenCaptureKit timestamps. Replaying it again on macOS 27.2.1 yielded 65 and 66 ms for the first white core loss. The Linux figures use the end of a screenshot request relative to issuing pointer input. They include delivery and capture time. The two methods cannot establish equal presentation latency.

The [Linux replay](../ports/linux/switch-lift.py) launched 32 fresh windows with Mesa 25.0.7 llvmpipe on arm64. We crossed X11 and Wayland, 1× and 2×, light and dark, preparation on and off, and two press schedules. Every window also had a repeat press. Both releases followed a short drag on the original side. The [verifier](../scripts/verify-switch-lift.py) checks that the value never changed, the thumb returned to its starting position and the two held crops matched. It tracks sustained loss of all centerline pixels with every RGB channel above 235. It measures color progress over the central 18 pt of the thumb and counts samples between 10% and 90%.

**What changed.** An earlier experiment prepared glass synchronously after presenting the window. It spent about 150 ms on the event thread and [one Wayland capture](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/lift/synchronous/lift.png) stayed white through the entire first hold. The [renderer patch](../patches/zed-linux-prepare-glass.patch) now starts a worker after presentation. It renders the existing shader on a [private 16 × 16 texture](../ports/linux/renderer/liquid_glass.rs) with five mip levels. The first real draw can reuse the pipelines for the same texture format. The renderer retains no window image and never waits for the worker to reply. Launching the worker took 32–86 µs. Submission from the worker took 378–403 ms from launch. This includes scheduling and setup and does not isolate shader compilation or GPU execution.

**Earlier startup behavior.** Removing the pause issued the press 59–74 ms after the first observed resting screenshot. All four X11 presses beat the worker and fell back to ordinary drawing. They still jumped to glass at 341–368 ms. All four Wayland presses reused the pipelines and showed intermediate motion at this schedule. The Wayland input fixture takes longer to initialize, so this result cannot rank the two compositors. Hardware Vulkan and input during launch remain open.

To recreate a full study, use the [measurement environment](integration.md#add-a-glass-switch) and run the following from the checkout. Pass a fresh Mac comparison directory with `--native` to replace the archived Mac reference for a local run.

```sh
run=target/switch-lift
for theme in light dark; do
    export GLASS_APPEARANCE="$theme"
    ./scripts/compare-linux --switch --first-press --cold "$run/cold/$theme"
    ./scripts/compare-linux --switch --first-press "$run/prepared/$theme"
    ./scripts/compare-linux --switch --first-press --cold --immediate "$run/early-cold/$theme"
    ./scripts/compare-linux --switch --first-press --immediate "$run/early/$theme"
done
"${PYTHON:-python3}" scripts/verify-switch-lift.py "$run" --video
"${PYTHON:-python3}" scripts/verify-switch-lift.py evidence/interaction/switch/lift --check-recorded
```

#### Keeping the first lift visible

The [startup study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/handoff/results.json) separates the thumb’s motion from the time when the entire crop first matches the fully rendered reference. The old renderer discarded a pending worker response when the first lens arrived. It could compile a second pipeline on the drawing thread. Reusing the worker alone still left a queue stall on software Vulkan. Connecting the pointer during launch exposed three skipped lifts in eight [intermediate-build recordings](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/handoff/contended). All three were on Wayland.

The [window patch](../patches/zed-linux-glass-handoff.patch) now tracks the lifetime of the worker without holding the window open. During preparation the switch paints its ordinary animated geometry with a tinted fill and keyline. It continues requesting frames while held until it can paint the refracted backdrop. In the first version, CPU adapters waited up to 400 ms for input after encoding. The worker then checked for a quiet 50 ms interval, for at most 600 ms. The [smaller lens shader](#faster-switch-refraction-on-software-vulkan) removes both waits. A failed worker releases its token and allows the regular drawing path to run.

Each row covers eight fresh llvmpipe windows across X11 and Wayland, 1× and 2×, light and dark. Times in milliseconds are the ends of screenshot intervals measured from issuing the press. Exact agreement includes the rim and requires every subsequent held sample to match the archived cold shader crop. The 95% column uses only the average center color.

| Schedule | White center gone | 95% of held color | Exact held image |
| --- | --- | --- | --- |
| Pointer initialized during launch | 50–95 | 202–241 | 548–598 |
| Pointer initialized after mapping | 65–88 | 204–230 | 525–589 |
| One second after observing the switch | 64–86 | 197–235 | 226–271 |

All 24 first holds showed at least three distinct intermediate color bands. Faster feedback costs some time to full refraction on early presses. A separate [eight-window turn](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/handoff/turn) moved the thumb right, reversed it, and released after 364–383 ms. Its center moved from 6.75–7.5 pt right of center back to 2.5–3.5 pt. Each late release image matched a second release with the same pointer position. No host value changed. A fourth schedule in the report preserves the eight earlier contention trials.

The Mac reference uses frame timestamps. A fresh SwiftUI replay on macOS 27.2.1 lost the white center at 67 ms in light mode and 61 ms in dark mode. Those times cannot be compared as presentation latency with Linux screenshots. The startup clips use the archived SwiftUI press and the original and revised 2× X11 recordings without the pause. The first visible fill is an approximation. This first study left hardware GPUs, other backdrops and input during queue submission open.

Use `./scripts/compare-linux --switch --first-press --startup` or `--startup-turn` in each appearance for live checks. Regrade all 40 windows with `python3 scripts/verify-switch-lift.py evidence/interaction/switch/handoff --handoff --check-recorded`. Add `--video` to regenerate the quarter-speed comparison.

#### Faster switch refraction on software Vulkan

The [new study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/lens/results.json) pairs 16 early presses with the previous build by appearance, scale, compositor and input schedule. On llvmpipe, the median time from pressing to an exact held image fell from **571 to 246 ms**. The white center disappeared later, moving from 78 to 92 ms at the median. The table uses the end of each screenshot interval. Every new exact match finished before its paired earlier interval started.

| First press in eight windows | White center gone | Exact held image | Previous exact image |
| --- | --- | --- | --- |
| Pointer connected during startup | 70–124 ms | 231–292 ms | 548–598 ms |
| Pointer connected after mapping | 63–106 ms | 232–262 ms | 525–589 ms |
| No pause after moving onto the switch | 92–148 ms | 234–314 ms | Separate stress test |

A [smaller fragment shader](../ports/linux/renderer/lifted.wgsl) prepares only a single active minifying lens on CPU adapters. It uses the shared vertex, material and shape definitions. The renderer keeps the full pipeline available on demand for buttons, groups, inactive windows and other surfaces. [Two offscreen runs](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/lens) compare the prepared and general paths on changing texture data at 1×, 1.5× and 2×. Each checks 192 images against the full shader after individual lenses and overlapping panels, including Clear, Regular, Frosted and an intermediate strength. The direct, intermediate and final copied images must match every channel.

The [first stress run](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/lens/uncapped/light/x11-2) exposed one skipped lift. A 2× X11 press landed 5 ms into a 115 ms submission. The center jumped to the second half of its fade, leaving one intermediate color band. When a frame spans preparation, the switch now advances the rising fade by at most 50 ms per step. The horizontal spring and release still use input time. The [same case](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/lens/submit/light/x11-2) then showed five intermediate bands. The two builds still took about 140–170 ms to lose the white center in this case.

Five of the eight final stress presses fell entirely inside the CPU call to `queue.submit`, including both compositors. The others landed before or after it. The debug probe compares system-clock timestamps from the worker and the pointer process. Monotonic clocks measure the animation. These intervals cannot establish GPU completion or display latency. Eight further windows reversed direction and released without changing the binding. Each final resting image matched a warm release at the same pointer position.

An initial 2× X11 dark run showed a light resting track in its first screenshot. The next capture was dark. The fixture now counts early frames in the other appearance and waits for the requested one. A brief light frame at startup remains possible. Hardware Vulkan, physical touch and other backdrops still need live coverage.

On macOS 27.2.1, [two dark drag recordings](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/drag-repeat/results.json) show why the Mac timing gate stays open. On the first replay SwiftUI crossed the midpoint at 141.0 ms and GPUI at 184.7 ms. Mean position error was 2.299 pt, over the 2 pt limit. The repeat measured 136.4 and 144.7 ms with 0.292 pt mean error. Rim span error was under 0.6 pt in both. The excerpts retain the original timestamps and frames bracketing the 350 ms measurement.

Run `./scripts/compare-linux --switch --first-press` in both appearances with `--startup`, `--immediate`, `--submit`, `--startup-turn` and no extra flag. Regrade the 40 windows and eight earlier stress cases with `python3 scripts/verify-switch-lift.py evidence/interaction/switch/lens --specialized --check-recorded`. Add `--video` for the [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/lens/light.mp4) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/switch/lens/dark.mp4) quarter-speed clips. These pair the archived SwiftUI press with the earlier and current 2× X11 runs after mapping.

### Commands in Field Notes

The [example](../crates/glassloom/examples/notebook/scene.rs) routes one set of typed actions through the focused GPUI window. Pin Note enables Archive Copy. Mark Draft is inserted after an empty New group and Save Snapshot replaces Print. Removing the pin button leaves its menu and key equivalent active. The preview starts 132 pt down, moves to 80 pt with the toolbar hidden and to 172 pt during customization.

[Recordings and checks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/notebook/README.md) cover 46 shared states in eight Linux, two Mac and two Windows configurations. Each Mac run adds 15 AppKit steps. Together they give 582 runtime frames. All Linux accessibility traces show Cut targeting Title, Undo restoring its selection, and Paste replacing Location. Focus moves to Glass strength when the inspector opens and returns to Title on close. Windows checks use the visible result and window observations. The example uses a private clipboard, one window and a single keyboard layout. On macOS 26.7.3, AppKit appended AutoFill, Dictation and Emoji services to Edit. The replay checks all twelve application key equivalents with their modifiers and validates menu availability before each invocation. Paste disappeared from the enabled commands while the inspector slider held focus and returned with editor focus. The 1× Mac used Reduce Transparency and Reduce Motion. Those recordings retain the original fixed command captions.

The [two-window replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/commands/mac/README.md) checks the current notebook on macOS 27.3.1 with 2× Metal rendering and Reduce Transparency off. Across 38 steps in each appearance, switching windows restored the correct Pin Note or Unpin Note and Hide Sidebar or Show Sidebar captions. All 14 action tags stayed stable. The recorder supplied the main window identity and sent GPUI input, AppKit actions and accessibility presses to hidden windows. Physical input, system menu bar rendering and spoken feedback remain unverified in this replay.

In the [strength sweep](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/notebook/README.md#shared-glass-strength), all eight Linux configurations reproduced the complete Clear image exactly after a trip to Frosted and back. At 1× on light Wayland, switching from Clear to Frosted changed 10,143 square points of the menu region, 1,724 of Pin Note and 1,468 of Details. The sidebar and inspector buttons also responded. The note and both text fields stayed identical with the same menu state. These measurements cover software Vulkan.

The [SwiftUI comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/notebook/README.md#swiftui-comparison) matches 12 keyboard equivalents, including modifiers. SwiftUI offered Show Inspector a second time and kept the inspector open. It allowed toolbar customization while hidden. Glassloom toggled the inspector closed and disabled customization. Verify these differences with physical input and a second keyboard layout before changing defaults.

### Writing Desk windows

A [37-step study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/studio/README.md) follows two editors, a shared utility and two application alerts in the [Writing Desk example](../crates/glassloom/examples/studio/scene.rs). Eight runs cover 296 frames. The verifier checks window identity and foreground counts, compares rendered titles independently of the selection, and measures the Tools slider and both alert outcomes. All 222 Linux AT-SPI snapshots have one focused control. The first draft retains its unsaved cut while the second saves a new title. Reopening the second keeps the saved title and resets its edit history.

On Wayland, requesting activation after closing the source window lost the input serial. Sending the request while that surface is live restored automatic return to the desk under Sway's focus policy at 1× and 2×. Under the default policy, the compositor marked four destinations urgent per run and the harness granted focus. X11 needed no assistance. Mac and Windows each ran at 1×. The Mac host reduced transparency. File-backed saves, cross-app stacking, physical title-bar dismissal, spoken feedback and comparisons against native document scenes remain open.

### Standard material thicknesses

The [material chart](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/material/README.md) compares Ultra thin through Ultra thick over a shared backdrop. The [SwiftUI reference](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/material/swiftui/light-normal.png) ran with Reduce Transparency enabled. Each row has a background, a primary foreground and a secondary foreground. Across two appearances all 30 solid swatches matched exactly on [Mac](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/material/mac/results.json), [Windows](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/material/windows/results.json) and [Linux](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/material/linux/results.json). The samples avoid antialiased text and curved edges.

With Reduce Transparency off, [SwiftUI on macOS 27.3.1](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/material-contrast/swiftui/light-normal.png) showed that the light presets painted too brightly and the dark presets too dimly. We adjusted tint opacity, neutral tone, saturation and blur together across all five thicknesses. The [replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/material-contrast/README.md) compares four uniform patches per row, text-free strips across the transitions, alternating bars and both ink levels.

| Metal vs. SwiftUI, mean absolute RGB error on the 0–255 scale | Previous | Current |
| --- | ---: | ---: |
| Light, original bands | 21.55 | 6.23 |
| Light, swapped bands | 26.67 | 8.02 |
| Dark, original bands | 28.18 | 6.97 |
| Dark, swapped bands | 23.13 | 9.15 |

The table covers the uniform background patches. The swapped bands test the same colors at different locations. Every thickness improved in both arrangements. The [full results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/material-contrast/results.json) also show where the model falls short. Measuring the repeating bars separately from the surrounding gradient shows visible stripes in light Ultra thin. Metal reduced that signal from 59.43 to 30.03 levels, while SwiftUI measured 0.23. The light Regular navy-to-cream transition spans 10.75 pt on Metal versus 118.48 pt in SwiftUI, measured between the 10% and 90% levels. Secondary ink on the original light bands moved farther from SwiftUI. Check actual content over busy backgrounds.

The reference injected increased contrast into the SwiftUI view and confirmed the effective value without changing system settings. All five faces then became solid while retaining two ink levels. The desktop and packaged browser checks exercise that palette, including backdrop swaps and restoration. A real system preference transition remains untested.

#### Photo reversals on Web and SwiftUI

On December 31, Chromium 161 ran WebGPU and WebGL 2 on an M2 Max at 2× under macOS 27.3.1 (26C91). We compared `glassloom-83ac559ef8b4b544` and `glassloom-9c6fe0c6e8c57363`. Both gave the results below at the reported precision. We scripted eight pan positions in each appearance, reversing after step five. Each browser renderer drew the same background twice, once with small-text protection and once at the default setting. We checked frame IDs and unglazed pixels against 160 SwiftUI captures.

| Material setting | Mean RGB error out of 255 | Mean error in signed changes | Light Ultra Thin over coffee | Change error over coffee |
| --- | ---: | ---: | ---: | ---: |
| Default | 13.01 | 1.82 | 37.54 | 4.32 |
| `protectText` | 13.87 | 1.71 | 43.43 | 4.09 |

Each setting covered 640 photographic interiors and 560 changes. Both renderers matched, all 1,400 live steps per setting moved and each return reproduced the earlier interior. All 5,120 protected labels passed 4.5∶1, with a minimum of 4.58∶1. The label check applies only to the protected setting. Light Ultra Thin over coffee had the largest color error in both settings. Continuous motion timing and live system appearance transitions remain open.

**Rejected color adjustment.** On the same Mac, a repeat with `glassloom-9442735563880b46` reproduced the photo errors above. We modeled a wider color sample offline. For each plate, let C be its mean source RGB in bytes and Y its dot product with (0.2126, 0.7152, 0.0722). Adding `(1 − tint) × (2.7 × (C − Y) + 0.25 × (Y − 155))` before rounding and clipping reduced default photo error to 7.67, but worsened 106 of 560 signed changes. On a uniform 16 × 16 × 16 RGB grid, the model predicted 2,208 of 40,960 protected secondary colors below 4.5∶1. The shipping shader retains its previous finish. The [Apple GPU checks](../site/scripts/test-apple-gpu.mjs) now sample both ink roles on that grid in the browser, including zero tint scale and maximum saturation.

From the repository root with site dependencies, Playwright Chromium, NumPy and Pillow installed, use a fresh run directory. Keep the reference window active.

```sh
out=$(mktemp -d target/photo.XXXXXX)
node ports/web/build.mjs "$out/web"
export GLASSLOOM_WEB_PACKAGE="$PWD/$out/web"
xcrun swiftc reference/interaction/ControlRecording.swift reference/interaction/MaterialReference.swift \
  -target arm64-apple-macosx26.0 -o "$out/reference"
for pan in center quarter; do
  extra=
  if [ "$pan" = quarter ]; then extra=--quarter; fi
  node site/scripts/test-material-motion.mjs --apple-gpu --reversal $extra "$out/$pan"
  "$out/reference" "$out/$pan" --reversal
  python3 scripts/verify-material-motion.py --pack "$out/$pan" --folder "$out/$pan-checked" \
    --apple-gpu --reversal --swiftui
done
```

**Matching native Metal frames.** Run the following inside the loop after the SwiftUI capture. The [Metal probe](../reference/material-motion-metal.rs) uses the stamped source at 2× in a private 800 × 80 pt window. It renders the two text policies separately. With vertically stacked plates, the lower frame counter affected the upper plate’s blur on return. Separate draws preserve the exact return check.

```sh
python3 scripts/capture-material-metal.py "$out/$pan-metal" --reversal "$out/$pan"
python3 scripts/verify-material-motion.py --pack "$out/$pan" --folder "$out/$pan-checked" \
  --apple-gpu --reversal --swiftui --metal-plates "$out/$pan-metal/plates.rgba"
```

On macOS 27.3.1 (26C91) and M2 Max, Chromium 161 with `glassloom-ac1b84a1cdf1fa13` and native Metal used 160 fresh SwiftUI reference positions. Both appearances and both pan heights passed source, motion and return checks for all five materials. WebGPU and WebGL 2 agreed exactly within the masks. Metal differed from Web by at most one channel level. Mean center error against SwiftUI was 13.00/255 at the default setting and 13.85/255 with text protection. Mean absolute errors in signed changes were 1.591 and 1.512. The light Ultra Thin coffee rim still differed by 39.79 and 45.35 levels respectively. These scripted, offscreen Metal draws measure pixels. They exclude live preference changes and presentation latency.

**Repeat with wider sampling.** We ran the commands above on the same Mac with `glassloom-0500bc19b7568854` and `glassloom-197c58ab831edaf8`. Both builds used the same 160 fresh SwiftUI frames. We required identical stamped source images before reusing a reference and repeated a capture when the draw ID differed. Use this pair for the change in error. The earlier table used a separate capture.

| Mean absolute error in RGB levels | Default before → after | Protected before → after |
| --- | ---: | ---: |
| 640 photo interiors | 11.590 → 11.574 | 12.789 → 12.775 |
| 560 signed changes | 1.82 → 1.61 | 1.71 → 1.52 |
| Light Ultra Thin over coffee, center crop | 36.912 → 36.991 | 42.801 → 42.875 |
| Signed changes on the same crop | 4.135 → 3.629 | 3.910 → 3.456 |

All 1,400 steps per policy moved, including both brickwork reversals. WebGPU and WebGL 2 agreed exactly. The lowest of 5,120 protected label ratios was 4.58∶1. After each reversal sequence the browser alternated light and dark appearance on each pan step without an explicit redraw. Across 160 switches the first submitted canvas and all ten text colors matched the next paint with the same source. This checks emulated preferences in Chromium, leaving native system changes and display timing open.

**Rounded edges.** We repeated the same scripted pans and SwiftUI captures on macOS 27.3.1 using `glassloom-197c58ab831edaf8`. The [grader](../scripts/verify-material-motion.py) also measures the inner 2 pt rim of each rounded plate and the area farther inside. It excludes the changing frame counter and a 48 px margin around it from these two masks. The center sample stays unchanged. Each mean covers the same 640 photographic plates or 560 steps per setting, excluding the split pattern.

| Region | Default RGB error | Protected RGB error | Default signed step error | Protected signed step error |
| --- | ---: | ---: | ---: | ---: |
| Center sample | 11.57 | 12.78 | 1.61 | 1.52 |
| Interior | 11.96 | 13.11 | 1.71 | 1.60 |
| Inner 2 pt rim | 12.38 | 13.45 | 2.12 | 1.97 |

WebGPU and WebGL 2 matched at every included pixel, including on return. Light Ultra Thin had the largest rim color error over coffee on the center pan (39.11 and 44.66 levels out of 255). The largest rim error in signed changes came from the astronaut quarter pan (8.05 and 7.38 levels). Check both scenes when changing edge sampling. This comparison measures image changes between prescribed positions, leaving frame pacing unverified.

**Light Ultra Thick.** On the same M2 Max and OS, we repeated the two scripted reversals with Chromium 161 on WebGPU and WebGL 2. Rust and Web now pair a live tone of 223 with 0.932 tint opacity, up from 222 and 0.93. The sample count, solid palette and other thicknesses stay unchanged.

| Default light Ultra Thick, eight photo crops | Mean RGB error before → after | Mean signed change error before → after |
| --- | ---: | ---: |
| Center | 6.220 → 5.606 | 0.735 → 0.709 |
| Interior | 6.398 → 5.799 | 0.794 → 0.773 |
| Inner 2 pt rim | 6.543 → 5.975 | 1.000 → 0.976 |

Use the commands above on `fe586f050` and the current checkout. We compared `glassloom-371898b94e60f4b1` and `glassloom-5ec080d90389554f` against 160 SwiftUI frames. The frame counter differed in 56 backdrops. We verified each counter against its own capture, matched every source pixel outside the 128 × 8 px counter and checked that scores on the first four plates were unchanged. The fifth plate is over 1,100 px from the counter.

Default RGB error fell on all 24 photo regions and six split regions. Individual signed change errors rose by up to 0.027 levels on the rocket rim. With small-text protection, mean photo color error rose by less than 0.002 levels in each region. The lowest of 5,120 label ratios was 4.5823∶1. Both renderers agreed on every measured return. This check covers the browser path. Native renderers still need matched motion captures.

**Thin materials in motion.** On the same Mac we repeated both pans with `glassloom-f8d1471e28060a66` and `glassloom-dfc97d195a8539a5` against 160 SwiftUI positions. The 80 center sources matched byte for byte. Sixteen quarter-pan stamps differed, so we captured SwiftUI separately for each build. All 80 source and 80 reference images matched pixel for pixel below the eight-row stamp.

| Mean error in signed changes over photos | Default before → after | Protected before → after |
| --- | ---: | ---: |
| Center sample | 1.603 → 1.588 | 1.522 → 1.509 |
| Interior | 1.707 → 1.689 | 1.603 → 1.589 |
| Inner 2 pt rim | 2.117 → 2.099 | 1.971 → 1.956 |
| Light Ultra Thin rim over the astronaut | 8.049 → 7.963 | 7.378 → 7.299 |

For each region and policy the 32 Thin and Ultra Thin photo comparisons improved. The other 48 tied. The largest increase in mean color error for any photo region was 0.029/255. In Light Ultra Thin over coffee, default center color error rose from 36.991 to 36.999 despite smoother motion. Keep color calibration open. The WebGPU and WebGL 2 returns matched. These comparisons cover browser rendering against SwiftUI stills, with native Glassloom motion still to check.

#### Standard material stripes and transitions

The first Rust and Web revision used 11.5, 12, 12.5, 13 and 13.5 logical pixels of blur with 16 samples. A wider trial reduced dark Ultra Thick brickwork movement from three levels to two on the center crop, so we kept its previous radius.

On macOS 27.3.1 (26C91), Playwright drove Chromium 161 on M2 Max WebGPU at 1× and 2×. Compare `90cc2e082` and `0e7f14917` using the [chart recorder](../site/scripts/test-material.mjs). Apply the [archived grader](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/material-bars/verify.py) to the normal and swapped charts in both appearances using its 2× SwiftUI reference.

Mean absolute error across 240 local stripe responses fell from 9.85 to 0.38 RGB levels. Of those, 192 improved and 48 tied. Both shoulders of the navy-to-cream transition improved in 32 of 40 cases and tied in eight. Mean width error fell from 99.90 to 95.85 pt. The transition remains too narrow. Twelve midpoint errors increased by up to 0.18 pt. WebGL 2 matched the revised WebGPU measurements.

The current 16-sample profile uses 12.25, 12.375, 12.5, 13 and 13.5 logical pixels. Repeating the same chart comparison from `38c51fe28` to `c46aff138` reduced mean stripe error from 0.380 to 0.243 levels. Of 240 measurements, 36 improved and 204 tied. Mean transition width error fell from 95.79 to 95.59 pt. Both shoulders improved in 15 cases and tied in 25. Midpoint error stayed at 12.90 pt. The SwiftUI reference was archived.

Across 17 positions of a moving one-point bar, mean peak-to-peak variation fell from 0.650 to 0.375 RGB levels at 120 locations per renderer. The largest step per location averaged 0.163 levels, down from 0.213. WebGPU and WebGL 2 agreed. On the same Mac, set `GLASSLOOM_WEB_PACKAGE` to the extracted Web folder and run `node site/scripts/test-material-motion.mjs --apple-gpu --reversal <frames>` and `python3 scripts/verify-material-motion.py --pack <frames> --folder <check> --apple-gpu --reversal`. Repeat with `--quarter` on the recorder in a fresh directory. Both paths agreed over 1,400 steps per policy. All 160 appearance switches matched and all 5,120 protected labels passed with a minimum contrast of 4.5823∶1. Repeat the moving photos in a native Glassloom window.

In the [333 × 247 overlay test](../site/scripts/test-overlay-consumer.mjs), the wider Regular filter raised the upload from 15,300 to 32,292 pixels with the previous padding. Computing the required parent texels at each mip reduced it to 16,171. This still costs 5.7% more pixels than the old radius. A separate check against forced full uploads matched 640 alternating frames across both GPU paths, five thicknesses and four odd canvas sizes at 1×, 1.25×, 1.5× and 2×.

#### Diagonal stripes and moving photographs on Web

On December 31, Chromium 161 on macOS 27.3.1 (26C91, M2 Max) drew the five materials in `glassloom-7184d373eeca7760` over two diagonal stripe directions and three reversing photographs. The test used scripted movement, two panel sizes, both appearances and 1×, 1.5× and 2× scale. WebGPU and WebGL 2 matched byte for byte in the sampled regions across 132 sequences, 4,596 positions and 22,980 material draws per renderer. Every material showed movement on every photo and reproduced its earlier pixels on return.

The exposed and center source samples matched the [December 30 baseline](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/material-oblique/README.md). Mean absolute RGB change per step fell from 0.402 to 0.140 levels on stripes and from 1.016 to 0.720 on photos. It rose in 20 of 480 stripe cases and four of 180 photo cases. Lower variation can also indicate lost detail. This test measures renderer agreement and motion transfer. SwiftUI color and transition width still require separate comparisons.

For a 160 × 80 pt material over a changing 1,024 × 600 pt canvas, WebGPU p95 was 2.1, 1.6 and 1.6 ms at the three scales. With `willReadFrequently: true` on the source it was 7.3, 7.8 and 10.7 ms. Each figure covers 240 draws from renderer entry through queue completion, including upload and mip generation. It excludes source painting and display latency.

A separate Chromium 161 SwiftShader pass checked five crop positions over four photographs and a split background. With default ink, 14 of 500 primary labels and 40 of 500 secondary labels fell below 4.5∶1. With `protectText`, all 1,000 passed. The minimum was 4.63∶1. Use this flag for small labels over moving content.

Run from the checkout with the site dependencies, Playwright Chromium, NumPy and Pillow installed.

```sh
mkdir -p target
run=$(mktemp -d target/material.XXXXXX) || exit 1
node ports/web/build.mjs "$run/web"
node site/scripts/test-material-oblique.mjs "$run/web" "$run/frames"
node site/scripts/test-material-oblique.mjs "$run/web" "$run/default" --time
node site/scripts/test-material-oblique.mjs "$run/web" "$run/read" --read-often
python3 scripts/verify-material-oblique.py --pack "$run/frames" --folder "$run/check" \
  --timings "$run/default/timing.json" "$run/read/timing.json"
GLASSLOOM_WEB_PACKAGE="$run/web" node site/scripts/test-material-photos.mjs "$run/photos"
python3 scripts/verify-material-photos.py --pack "$run/photos" --folder "$run/labels"
```

#### Standard material sampling cost

A fully tinted standard material does not use the blurred color. At zero blur all 16 taps coincide. Both cases now skip the filter, preserving partial coverage at rounded edges. For ordinary Metal blur the shader computes four coordinates per axis once and reuses them across all 16 taps.

On December 31, macOS 27.3.1 (26C91), Apple M2 Max, we compared the Metal shader at `5f72fd519` and `d5bde6bb4`. These are median GPU command times in microseconds for one offscreen draw. Presentation, backdrop preparation and input latency are excluded.

| Standard material | 1080p before | 1080p after | 4K before | 4K after |
| --- | ---: | ---: | ---: | ---: |
| Full tint | 226 | 154 | 858 | 576 |
| Zero blur | 247 | 176 | 991 | 690 |
| Ordinary blur | 226 | 224 | 859 | 850 |

To repeat the comparison, use `scripts/prepare` and `cargo check --locked -p glassloom --example material` at each revision. Load the generated `stitched_shaders.metal` with Metal and draw a rounded quad inset about 5 px on a BGRA8 target. Use a patterned opaque backdrop with four mip levels above the base, 2× scale, saturation 1.3, alpha 0.85 and a 27 px filter span. Compare tint strengths 1, 0.9951 and 0.47, then repeat 0.47 with zero span. Alternate the two pipelines, warm up 64 pairs and collect 256 pairs using GPU command start and end times. Full tint and both blurred cases matched exactly. Zero blur differed by at most one channel level on 11 of 2,073,600 pixels at 1080p and 66 of 8,294,400 at 4K.

On Chromium 161, an 801 × 505 CSS px test with one Ultra Thick layer at 1× and 2× reduced WebGPU render passes from five to one at full tint. WebGL 2 skipped its mipmap generation call. Both renderers agreed on every pixel. Full tint and zero blur matched the earlier build exactly. At 2×, ordinary and nearly opaque blur changed at most three pixels by one channel level per image. Run `node --test site/scripts/test-moving-bands.mjs` to check the full-tint cutoff and read bounds.

On the same Mac, Chromium 161 rendered 208 [material chart](../site/scripts/test-material.mjs) frames using WebGPU and WebGL 2 at 1× and 2×. In light and dark appearances, sampled SwiftUI solid colors and Metal patches matched exactly. With Increase Contrast enabled, the lowest ratio was 7.93∶1. To repeat, run `npm --prefix site run restore:web`, serve the built site at `SITE_URL` and launch Playwright Chromium with `--enable-gpu`. Call `record(browser, true, scale, {surface, setup})` for each scale with WebGPU, then WebGL 2. For WebGL 2, use the [page setup](../site/scripts/test-material-package.mjs) that hides `navigator.gpu` at startup. The comparison covers the sampled regions.

At full tint and zero blur, a standard material only needs its face and edge pixels. Metal and D3D11 keep the original texture size to preserve batching. They restrict the copy and its read dependencies to the sampled area. In a 256 × 192 target the fully tinted 96 px circle at (128.5, 96.25) now copies 11,130 pixels, down from 33,489. Zero blur fell from 19,460 to 11,130. The Linux planner uses a different bilinear margin and copies 11,025 in either case.

On the same M2 Max, we timed the production planner against `4a54d1ab1` with the same shader, VMs and simulators closed. The table gives medians of three runs in µs. Dense rows shared one snapshot each. Wider spacing left the pass count unchanged and raised p95 in both flat cases.

| 24 plates at 1080p | Pitch in px | Passes before → after | GPU median before → after | GPU p95 before → after |
| --- | ---: | ---: | ---: | ---: |
| Full tint | 150 | 24 → 4 | 1,175 → 161 | 1,672 → 316 |
| Zero blur | 150 | 16 → 4 | 905 → 199 | 2,014 → 422 |
| Full tint | 275 | 16 → 16 | 805 → 800 | 1,771 → 1,943 |
| Zero blur | 275 | 24 → 24 | 1,239 → 1,226 | 2,386 → 2,448 |

For pixel checks, run `scripts/replay-metal <output>` with the [comparison inputs](integration.md#recheck-the-archived-comparisons) or call `compare_regions` in [metal-replay.py](../scripts/metal-replay.py) with the generated Metal bindings. The flat grids matched independent full snapshots exactly, including after a magenta fill. For timing, alternate the old and new planners on the 6 × 4 grid in that test. Use both pitches, RGB values (v, 255 − v, v) with v = (x + 3y + 533) mod 256, 16 warm-up pairs and 96 measured pairs per run. The ordinary 27 px blur at 47% tint kept its pass counts and median times within 1.4%. These offscreen runs exclude presentation and input.

In Windows 11 ARM64 build 26300.10251 under UTM, run `Run-Glassloom.cmd` and `Run-Glassloom.cmd adapter` from the [probe package](../scripts/package-windows-probe.py). Both renderers matched full snapshots through 5 → 1 → 1 → 5 mip levels, including two flat plates in one draw pass. On Ubuntu 26.10 ARM64 under UTM with Mesa 26.2.4 software Vulkan, run `scripts/ubuntu-software-vulkan target/debug/examples/backdrop_regions --flat` and repeat with `--lifecycle`. All four material states and 800 reuse frames matched. The [Xvfb motion replay](../scripts/capture-material-linux) passed 1,280 protected label checks across 128 frame pairs. Minimum contrast was 4.58∶1. The moving-photo comparison against SwiftUI remains open.

### Desktop controls in Lightbox

The [Lightbox study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/lightbox/README.md) follows a scanner, a tablet, an offline interval and a camera through 39 steps. The host supplies sample images and registers handlers for the actions each source supports. With the scanner active, Down skips Take Photo and selects Scan Document. With no device connected it leaves focus on Capture. The Linux accessibility recordings confirm that all three items remain visible and disabled.

Moving Sidebar to the right preserved its action. Removing it left the scan visible. Replacing it with Clear and clicking the replacement removed the scan on all six runs. The panel uses the same glass popover as other views with its content backing set to 0.72. On Linux both calls from a private status watcher opened the panel. Tab cycled between the two buttons, and dismissal returned focus to Capture.

The original Mac and Windows runs activated the controller from the window. The Mac ran with Reduce Transparency and Reduce Motion enabled. A [Mac status item replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/status-mac/README.md) later opened a detached menu and panel while another app stayed active. The [Windows notification replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/status-windows/README.md) opened both surfaces in Lightbox, skipped disabled commands and removed the icon when the owner closed. Physical input, live device transfer and native toolbar comparisons remain open.

### Sharing in Postcard

The [Mac share picker](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/share-mac/README.md) now follows the Share button after review. The previous window-centered placement missed the SwiftUI position by 260 pt horizontally and 189 pt vertically. The same text and URL now match the native anchor within half a point of the button center. In each of two runs, all nine cancellations or returns from a local draft app restored keyboard focus to Share.

The [original Postcard study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/postcard/README.md) used a 68 pt image when both artwork choices were present and a 40 pt icon when only the icon was supplied. The same message and URL each survived six clipboard round trips, including the bullet, ampersand, query parameters and fragment.

In the [SwiftUI comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/share-preview/README.md), iOS and iPadOS 27.3 both preferred the icon. Postcard now uses a 64 pt slot for both assets. Photo supplies only the landscape. Icon supplies the square icon first and the landscape last. The [desktop replay](../scripts/verify-postcard.py) checks the size and a 4 × 4 pt patch near the lower left. The square source shows dark shoreline there. The landscape crop shows open water. This detects a reversed choice even when both previews occupy the same area. For items without artwork, the text and URL marks use white plates measuring 64 and 58 pt respectively.

The original 29 steps on each host included keyboard traversal in both directions, Escape, a click outside the sheet and a failed choice followed by a retry. On Linux, AT-SPI reported the Share button again after every completion. These recordings used a local test destination. A separate private D-Bus test checked the Linux portal request. The SwiftUI runs dismissed the share sheet without choosing a recipient. Installed destinations and recovery from a real service failure remain open.

### iPad Search with and without completion polling

On macOS 27.3.1 with Xcode 27.3 we ran [the paired Search check](agent-inspection.md#diagnose-a-delayed-search-lens) on an iPad A16 simulator running iPadOS 27.3. XCTest pressed Listen, dragged to Places, paused for 100 or 200 ms and returned to Saved. Each run paired four WKWebView WebGL 2 turns from `glassloom-6cf92676d71e6fb0` with SwiftUI, using two speeds and light and dark appearances.

| Median time in ms | WebKit press | SwiftUI press | WebKit dismissal | SwiftUI dismissal | WebKit settled | SwiftUI settled |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Without completion polling | 29.85 | 12.20 | 35.10 | 20.80 | 365.15 | 401.65 |
| With completion polling | 33.85 | 10.15 | 35.85 | 21.80 | 365.30 | 400.95 |

Press measures the first visible rail change after contact. Dismissal and settling start at lift. Without polling, WebKit received input at a median 0.74 ms and issued the last draw at 9.72 ms. With polling those times were 0.69 and 8.78 ms. JavaScript saw completion at 18.78 ms. The slowest press reached the page at 0.41 ms, issued the draw at 20.41 ms, reported completion at 48.41 ms and appeared at 84.7 ms. The page marker appeared with the rail on all eight presses. Movie clock residuals reached 7 ms at p90. The fixed run order and small sample leave the cost of polling unresolved.

No frame crossed the gap beside Search in 2,474 frames. At the held sample nearest 235 ms the curved left strip was brighter on Web in light mode. Mean absolute error against SwiftUI ranged from 22.53 to 26.41 grayscale levels in light mode and 10.16 to 11.55 in dark mode. Repeat on physical devices with alternating order before tuning press or release.

### Swipe tracking with fresh input

On macOS 27.3.1 (26C91), Chromium 161, Firefox 162 and WebKit 27.2 ran 7,344 [synthetic releases](../site/scripts/test-swipe-speed.mjs) across three tray widths and both directions. Moving lift by 1 ms changed the position at 80 ms by at most 4.21 CSS px for a flick or 1.33 px after a pause of 50 ms or more. A new 900 pt/s pull checks the point where the row catches up to half the finger travel. Both launch and 80 ms stayed within 1.27 px of the adjacent release.

Run `python3 scripts/check-swipe-motion --contact-sweep "$WEB" "$OUT"` once per package. To isolate the spring from delivery timing, use `node site/scripts/test-swipe-contact.mjs "$CAPTURED_MODULE" --sweep --capture "$OUT" --recorded-frames --compare "$OTHER_MODULE"`. Each 27.3 XCUITest sweep supplies 48 gestures for 288 browser and direction replays per build. Launch matched WKWebView within 0.01 pt. The prior build is `glassloom-1833c33c8ba88c84`. The candidate `glassloom-199154a04da314af` eases in release velocity over 16 pt and adds carry while the row trails half the pull.

| Recorded input | First 100 ms, prior → candidate | Later, prior → candidate | Peak, prior → candidate |
| --- | --- | --- | --- |
| Prior sweep | 4.81 → 4.24 pt | 1.38 → 1.15 pt | 25.63 → 25.63 pt |
| Candidate sweep | 6.24 → 5.69 pt | 1.72 → 1.57 pt | 44.35 → 45.30 pt |

At 900 pt/s the first sweep’s peak rose from 5.39 to 7.11 pt and the second fell from 7.40 to 5.48 pt. In the second sweep’s worst close (iPhone gesture 12, 128 pt at 2,000 pt/s), SwiftUI received moves at 167 and 200 ms. WKWebView also received one at 184 ms. The native row was still at rest 17 ms after lift. The candidate added 0.95 pt to an existing mismatch. The 60 and 120 Hz replay had no reversals across 576 paths on each of the archived and fresh candidate sweeps. Replay aligns to lift delivery. Live comparison uses touch timestamps.

The 27.3 replay reports move counts and timestamp skew. One sweep peaked at 14.92 pt across 29 pairs with matching move counts within 1 ms, and 24.97 pt on the other 19 pairs. A fresh sweep on iPhone 17 and iPad A16 averaged 2.84 and 1.73 pt respectively in live WKWebView across 1,704 positions each. Replaying that input on `glassloom-34ca44b3124ea9eb` and `glassloom-6cf92676d71e6fb0` gave identical motion across 288 paths per build. The largest replay error rose to 55.62 pt on the new input. On iPhone close 13 at 2,000 pt/s, WebKit received four moves and SwiftUI received two. The live iPhone peak was 53.40 pt. Softening the first step on wide closes reduced the worst replay error to 54.14 pt but increased two earlier errors by about 2 pt. We kept the original response.

Run `node site/scripts/test-swipe-focus.mjs "$MODULE"` against the packaged module. Disabling or hiding an action between press and release, then restoring it, produced 124 unintended activations before the fix and none in 126 cases afterward. All 14 fresh attempts succeeded. The check uses mouse and Space in Chromium, Firefox and WebKit, plus emulated touch in Chromium.

**Resting positions.** SwiftUI List on iPhone 17 and iPad A16 rested at 422 pixels (140.67 pt) and 282 pixels (141 pt) respectively across 18 archived open starts per device. Web uses 140.75 CSS px. The [checker](../scripts/check-swipe-motion) now grades each stop separately with the same 1 pt tolerance. It checks SwiftUI at the first frame at or after 620 ms and again at the end of the 680 ms recording. Two previous 1.02 pt iPhone misses were actually 0.94 pt. Conversely, gesture 5 in the archived iPad sweep was 1.07 pt short, so regrading that sweep fails.

Both live sweeps passed all SwiftUI and WKWebView endpoints. Over 1,704 positions per simulator, the candidate averaged 2.76 pt on iPhone 17 (41.69 pt peak) and 1.62 pt on iPad A16 (20.60 pt peak). The prior sweep averaged 2.30 and 1.97 pt respectively. Physical touch and display timing remain open.

**Earlier replay measurements.** We used a separate set of inputs to measure how well the browsers reproduced WKWebView at lift.

| Input replayed in both directions | Paths | Mean launch error vs WKWebView | Maximum |
| --- | ---: | ---: | ---: |
| Last position in each packet, synthetic 60 and 120 Hz | 576 | 3.621 pt | 34.303 pt |
| Full packets, synthetic 60 and 120 Hz | 576 | 2.771 pt | 8.532 pt |
| Full packets and recorded frame callbacks | 288 | 0.003 pt | 0.010 pt |

All paths landed without reversing. Removing a packet from the fastest iPhone opening made the new 0.1 pt replay check fail. Reproducing the launch still left a 48.71 pt peak against SwiftUI in the subsequent animation. The two native iPhone openings at 2,000 pt/s advanced 90 and 32 pt in the first 100 ms after delivery. Compare repeatability before changing the shared release spring.

On `glassloom-329315848fcdb143`, XCTest held each 100 pt pull at 900 pt/s for 50, 100 or 150 ms before release. The test checks the time spent at the endpoint so a slower drag cannot stand in for a hold. All 24 gestures landed, with a mean difference of 1.67 pt across 1,704 positions. From shortest to longest hold, mean differences were 3.19, 2.03 and 0.70 pt on iPhone and 2.21, 1.45 and 0.44 pt on iPad. The largest difference was 13.06 pt. All 288 fixed-rate and 144 recorded-clock browser replays landed without reversing. The latter reproduced the live launch within 0.01 pt.

From the checkout on macOS, set `WEB` to the extracted `glassloom-web` directory. Install the 27.3 simulators, XcodeGen and the site's Playwright browsers. Use a new directory for each capture.

```sh
mkdir -p target
study=$(mktemp -d target/swipes.XXXXXX) || exit 1
python3 scripts/check-swipe-motion --contact-sweep "$WEB" "$study/paired" &&
  node site/scripts/test-swipe-contact.mjs "$WEB"/glassloom-* --sweep --capture "$study/paired" --recorded-frames
```

The first command checks input, frame coverage and resting positions. To repeat a single simulator, give that command a new output path and add `--contact-model iPad-A16` or `--contact-model iPhone-17`. The browser replay needs both devices. The second replays the callbacks in delivery order and compares the launch to WKWebView. Add `--compare "$OTHER"/glassloom-*` to replay a different build against the same inputs. Each JSON line identifies the captured and replayed modules. Both must reproduce the live launch within 0.1 pt. Omit both flags for synthetic refresh rates. Replace `--contact-sweep` and `--sweep` with `--contact-holds` and `--holds` for 50, 100 and 150 ms pauses. These checks measure control motion. Physical display timing requires a separate device test.

### Swipe actions and sheets in Dispatch

The [Dispatch study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/dispatch/README.md) follows the same four messages through 63 states. Dragging across 484 pt arms Archive. Moving back until only 16 pt of red remains cancels the action. A vertical drag and a release outside the row also leave all four senders in place. A full swipe released inside removes the first message. [Linux accessibility observations](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/dispatch/linux/results.json) place focus on the next message, A field guide to tide pools.

The detail sheet opens at 176 pt. At 350 pt the list consumes the wheel until it returns to the top. The next upward scroll shrinks the sheet. On all six desktop runs the sheet follows a drag to 376 pt and settles at 350 pt. Escape during a drag from the 456 pt stop restores the original height. Closing the reader returns focus to Read full in the sheet, then closing the sheet returns focus to the surviving row.

An early capture showed dark action labels on dark fills and visible sender names behind the sheet text. The action labels now use white ink. The shared glass surface can draw a neutral backing before sampling the backdrop. Dispatch uses the sheet default of 85% and leaves rows unbacked. Switching Frost on changes more than 72,000 square points of the sheet on every run. The [Mac](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/dispatch/mac/results.json) had Reduce Transparency and Reduce Motion enabled. [Windows](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/dispatch/windows/results.json) ran at 96 DPI. These desktop results leave native touch, dismissal thresholds, animation timing and spoken feedback open.

### Adaptive tabs in Atlas

The [Atlas study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/atlas/README.md) keeps a journal open while a route, weather forecast and tide chart share the same tab bar. The host reduces the bar from 106 pt to 44 pt. That gives the 316 pt wide chart a 344 pt tall slot in place of a 282 pt slot. With overlay enabled the detail moves from a side edge to the bottom. With overlay off it sits in a separate row. A wider slot restores the columns.

The [Linux recordings](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/atlas/linux/results.json) check focus, selection and saved order as well as pixels on X11 and Wayland at both scales. After hiding the selected section, Notes takes the visible selection. Restoring Forecast brings back Tides. The inline and expanded buttons advance the same stop. Replacing the fixed bar dimensions with public metrics left all 212 Linux frames unchanged at their default values. The [Windows recording](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/atlas/windows/results.json) follows the same 53 steps at 96 DPI.

The journal keeps its two-line selection while the tab bar changes. At the end of the note, switching between the padded and desktop layouts preserves UTF-16 range 298–306. Undo removes both typed letters together, then removes the inserted paragraph break. The [integration guide](integration.md#group-tabs-and-arrange-panes) describes which state stays in the host.

On the [same Mac as the SwiftUI reference](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/atlas/mac/results.json), the desktop metrics preset matches all eight text and selection outcomes. The top of the title highlight moved from 8 pt in the padded editor to 0 pt. Height fell from 20 to 17 pt. Both now match SwiftUI. The changed area starts 1 pt farther right and ends at the same right edge. The first three lines of dark text start at x = 6 pt in both captures, so reducing the inset another point would move the letters out of alignment. Reduce Transparency and Reduce Motion were on. Native comparison of the tab bar and arrangement remains open.

### Editing in Quill

The [Quill study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/quill/README.md) follows 67 changes to one note, including a mixed selection, an emoji deletion, wrapping, replacement of three matches and a return to the original document. Changing the outline or glass strength keeps the selection. The note and both search fields use the same surface implementation.

The first X11 run reported Bold and Italic in the toolbar without changing any letters. Resolving the default font family before choosing a variant changed 638 and 1,160 pixels respectively in the first two lines at 1×. The [X11 and Wayland checks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/quill/linux/results.json) also compare the full text, selection and focus against AT-SPI. The last Blue match occupies UTF-16 units 253–257 and Unicode scalar positions 252–256 because the wave emoji precedes it.

The [Mac recording](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/quill/mac/results.json) matched SwiftUI’s text and selection across eight edits. Both editors occupied 592 × 216 pt. The title selection changed a 66 × 17 pt rectangle at (4, 0) in SwiftUI and a 65 × 20 pt rectangle at (11, 8) in Glassloom. The inset and row height still differ. The Mac had Reduce Transparency and Reduce Motion on.

The long paragraph wraps at UTF-16 offset 147 on Mac and Linux and 154 on [Windows](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/quill/windows/results.json). Both positions are valid. At the end of a wrapped row the right arrow moves the caret to the start of the next row without skipping a character. Live composition, bidirectional selections and assistive navigation across wrapped rows remain open.

### Calendar selection in Almanac

The [Almanac study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/almanac/README.md) follows one arrival and a set of sessions through leap day. Changing months moves focus without committing a selection. A restricted range, reversed columns and a switch to a smaller layout exercise the same two picker instances. The Help popover and title menu use the same strength setting as the calendars.

The [Mac comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/almanac/mac/results.json) placed SwiftUI and Glassloom in matching 308 × 328 pt slots. SwiftUI centered a much smaller calendar inside the slot. The Desktop layout follows its 18 pt week spacing. Across six selections the measured centers differed by at most 0.38 pt horizontally and 0.17 pt vertically. SwiftUI painted a gray selection and Glassloom used a blue accent. The 1× Mac had Reduce Motion and Reduce Transparency enabled.

[Windows](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/almanac/windows/results.json) ran at 96 DPI. [X11 and Wayland](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/almanac/linux/results.json) ran at 1× and 2×. All six runs checked 60 visible states. The 240 Linux accessibility trees also track focus and the named days, including disabled dates. Native input behavior, speech, multiple selection on iOS and other calendar systems remain open.

In a separate [Wayland](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/splits/linux/wayland-touch.json) and [X11](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/splits/linux/x11-touch.json) replay, the large date picker paged twice from January 31. The host received its first change only after Enter confirmed March 31. A reversed swipe, a second finger and changing layout direction mid-swipe left March in place. The next leftward swipe in the mirrored grid moved focus back to February 29. Escape cancelled a subsequent swipe.

The compact multi-date picker excluded February 29. A 40 pt swipe and Enter added February 28 alongside January 3. Losing focus before release cancelled the return swipe. A tap on February 14 then added that date without replacing either selection. The parent received a vertical scroll over the large calendar and a horizontal scroll after month swiping was disabled. The same six Linux runs also checked taps in the margins of the Desktop, Large and Touch cells. A mouse click outside the 30 pt face left the date alone. A tap at the same position selected February 14. A six-point drift between compact cells had previously toggled a neighbor because the release position was used for both hit tests. The press now uses the original contact position. The same drift left the selection unchanged.

The [calendar example](../crates/glassloom/examples/calendar.rs) has a 44 pt grid for arrivals and a compact grid for sessions. The [AppKit replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/macos/touch.json) checks focus, availability and selection for the visible month after each of 56 samples. The cursor reached February 29 and then March 31. The first tap on February 13 changed the arrival. A compact tap then added February 13 alongside January 3. Paging away and back preserved the set until another tap removed February 13. All three callbacks came from releases. The [Win32 run](https://github.com/cloakyard/glassloom/actions/runs/49790116427) produced the same three changes. Its [21 UI Automation snapshots](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/windows/calendar/calendar.json) show February 14 disabled in both grids and February 29 disabled only for sessions. These checks use simulated contacts and leave native touchscreen accuracy open.

### Daybreak playback

In the [Daybreak study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/daybreak/README.md), five paused positions move a mesh vertex and a sun on the same clock. At noon, Back starts a new track at the displayed position. Two steps return through the same middle frame to dawn. The recorder also checks a timed pause, resume, the final redraw and a reduced-motion jump.

The first Linux replay found a strip along the right edge. Returning to the same coordinates changed 304 pixels at 1× and 1,824 at 2×. Of those, 304 and 1,216 respectively changed by more than 12 levels in at least one channel. The scaled sprite was sampling an adjacent atlas entry. Replicating one texel around the mesh and clipping it to the requested bounds removed the difference. All four Linux runs returned to identical sky pixels. The test includes both vertical edges. At five positions, the exposed mesh on Mac, Windows and the four Linux configurations differed from X11 at 1× by at most one channel level out of 255.

The [SwiftUI comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/daybreak/mac/results.json) used the same Mac at 1× with Reduce Motion and Reduce Transparency. All five disk centers matched. The mean of the largest channel difference per exposed sky pixel ranged from 1.09 to 1.82 out of 255. The 95th percentile reached 7 at noon. A strip inside the label differed by 6.00 to 6.48 on average. Repeat with transparency enabled before calibrating the optical pass.

An image refresh retains the coastline while waiting, after cancellation and after a decoding error. A successful request replaces the coast with peaks. The next request is superseded and its original deadline passes without replacing the peaks. The pointer then travels past the refresh threshold and retreats before release. Only the second pull completes. The comparison measures the progress bar separately from the landscape below the pointer.

At both strength endpoints the same setting feeds the label and all 16 buttons. On Linux and Windows, at least 1,080 of 1,612 square points changed in every ordinary button region, including disabled Cancel. The prominent Reduce button kept its blue accent and changed by at most one channel level. Clear and Frost changed selection. None of the backdrop pixels to the right of the label changed.

### File operations in Folio

The [Folio example](../crates/glassloom/examples/folio/scene.rs) uses the same launch controls and file operations for its sample picker and native dialogs. In [six recordings](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/folio/README.md), the same 40 actions produced the same files on Mac, Windows, X11 and Wayland. Repeating the export left the first file unchanged. Renaming Plan to 2 and moving it to Archive preserved the bytes. A mixed selection left Recents untouched. Forgetting River removed only the shortcut. Pasting Ridge into a new draft and exporting the clipping reproduced its contents.

The Linux runs include 160 AT-SPI snapshots. In a separate X11 run the GTK portal cancelled all three requests, then completed each kind of operation. The Mac uses Reduce Transparency. These recordings leave native Mac and Windows panel behavior, provider access, persistence across launches and SwiftUI comparisons open.

### Sliding from a touch menu button

The [SwiftUI menu replay](https://github.com/cloakyard/glassloom/actions/runs/51626331327) used XCTest on iPhone 17 and iPad A16 simulators running 26.5 (23F77), with motion and transparency enabled. In both appearances, the [fixture](../reference/interaction/TouchTests.swift) selected Relief, held Layers for 750 ms and dragged 60 pt past the last command. Lifting cleared the highlight and left the menu open with Relief selected. A separate outside tap dismissed it. Repeating the drag to Terrain selected Terrain and closed the menu.

The [Web replay](../site/scripts/test-action-consumer.mjs) checks outside lift, dismissal, cancellation and a fresh selection. [Tree and table row actions](../ports/web/row-input.mjs) let the opening finger slide directly to a visible command. The [collection replay](../site/scripts/test-collection-consumer.mjs) covers reversals, disabled commands, replacement and cancellation. The phone and tablet command rows measured 42 and 38 pt respectively. Web keeps a 44 CSS pixel minimum for touch. Physical devices and OS 27 still need comparison.

The same iPhone movie shows the held trigger growing from 119 × 51 to about 136 × 58 pt. The surface brightens in both appearances. The Web trigger caps expansion at 14% and 17 CSS pixels of total growth. It returns to its original bounds before placement. Uneven frame timestamps prevent a precise timing comparison.

On the compact striped fixture, the [updated default fill](https://github.com/cloakyard/glassloom/commit/fbf78dd3a154ebd8e328d28695c6ad8bd9856f08) reduced the largest difference in **mean** RGB channels from 6.7 to 2.7 out of 255 in light mode and from 3.0 to 0.4 in dark mode. The sample was a 59 × 84 px patch of clear panel 153 px from the left and 24 px from the top. The reference was a decoded simulator frame displayed at 1 CSS px per point alongside Chromium 161. This excludes the edge, shadow and labels. Custom panel fills can differ.

The [extended study](https://github.com/cloakyard/glassloom/actions/runs/51782730268) adds a disabled Satellite command. Both simulators kept the menu open without changing the selection on a disabled or outside release. A quick upward slide selected Contours. Sliding quickly from Layers selected Terrain. On iPhone the last gesture lasted 367 ms, with about 200 ms from the first 6 pt excursion to lift. [All 84 comparisons](https://github.com/cloakyard/glassloom/actions/runs/51787343086/job/160100428440) matched across seven paths, two simulators, light and dark appearances and three engines (Chromium 161, Firefox 162 and WebKit 27.2). Each successful Web selection fired one callback. Disabled and outside lifts fired none.

The [menu replay](../site/scripts/replay-menu-input.mjs) uses the recorded trigger frame, viewport, appearance and contact coordinates. On a push to `dev` that changes the reader, include `[replay menus RUN_ID]` to compare a retained study. The input follows the recorded path while the reveal advances at sample times. The result measures selection and dismissal only.

#### Web input after a long task

Glassloom 0.3.0, `glassloom-72b65eb1e9918299`, M2 Max, macOS 27.3.1 (26C91). Compare the [previous build](https://github.com/cloakyard/glassloom/commit/8dfa1185b) with this one using `node site/scripts/compare-contact-motion.mjs <before> <after>` on standalone package folders. For tabs, place `--tabs` before the two paths. In each of Chromium 161, Firefox 162 and WebKit 27.2, synthetic mouse, pen and touch sequences matched on-time playback in 154/154 tab cases (previously 106) and 117/117 other cases (previously 62). The [slider test](../site/scripts/test-slider-handoff.mjs) found zero repeated lifts or missed glide deadlines across 720 cases, down from 72 and 12 respectively.

Input time alone missed one case. After a 170 ms capture-phase stall on pointer down, Chromium sometimes delivered a frame timestamp from early in the stall. A single shared sample now limits that lag to one 60 Hz interval. With trusted browser mouse and pen input on a 390 × 844 page, three holds each on a tab, switch, picker and slider gave first-frame lift of 0 before and at least 0.98 after (24 trials per build). Physical display latency requires a separate measurement. Run `node site/scripts/test-control-cadence.mjs --hardware` for the shared clock and same-frame GPU submission checks.

In the [packaged slider](integration.md#run-the-packaged-slider), a late WebGL 2 diagnostic moved the fader up 26 px in Chromium and 28 px in Firefox at 390 × 844. Touching its original midpoint selected 35% and 34%. Anchoring the demo and choosing the vertical layout before loading the module restored 50% in both browsers and WebKit. Delaying `app.mjs` 300 ms with both GPU APIs disabled left control bounds unchanged in 48 cases (two sliders, two appearances, three browsers, 320 × 568, 390 × 844, 820 × 1180 and 844 × 390). The [consumer check](../site/scripts/test-touch-consumer.mjs) compares the fader before module startup and after renderer selection. Hosts that block inline scripts select the vertical layout when the module runs.

In WKWebView on iPhone 17 and iPad A16 simulators (27.3, 24C64), XCUITest held for 320 ms, dragged at 300 pt/s and released after another 280 ms. The first move of each return drag blocked JavaScript for 170 ms. Both devices completed switch off → on → off, picker 0 → 2 → 0 and slider 25 → 75 → 25. All 12 drags committed once and settled within 900 ms. WebKit callback timestamps were 0–2 ms old after the stall. Physical pen and touchscreen latency remain unmeasured.

To check search with the keyboard open, run `scripts/check-webkit-search <package> iPhone-17 <new-directory> --rotate` and repeat with `iPad-A16`. Both simulators kept the query and opened Lake Cove. On the first iPhone run, accessibility reported field heights of 44 and 45.045 pt in opposite landscape orientations, outside the 1 pt tolerance. The top and bottom edges in the screenshots aligned at zero vertical shift (30 px strips, ±6 px search). A fresh iPhone simulator reported 44 pt both ways. That repeat and the iPad run passed all six screens. The first failure remains unexplained.

The [picker replay](../site/scripts/test-picker-travel.mjs) with `--validation` compared 989 held-out positions per engine and cadence against SwiftUI 27.3 phone and tablet recordings. Center error averaged 1.34 pt, with 3.75 pt at p95 and a 10.53 pt peak during a 420 pt/s sweep. The native position repeated at that peak. Width error averaged 0.69 pt. The peak remains in the result.

#### Web controls on scrolling pages

Glassloom 0.3.0, `glassloom-067c6ce208584290`, M2 Max, macOS 27.3.1 (26C91). Build with `node ports/web/build.mjs target/web-study`. Pass the resulting module directory to each script below.

| Recheck | Chromium 161, Firefox 162 and WebKit 27.2 |
| --- | --- |
| `node site/scripts/test-button-handoff.mjs` | Against `d787bee54` with `--measure`, delayed press and release mismatches dropped from 100/168 to 0/168 per engine. Synthetic mouse, pen, touch, Enter and Space sequences included delays up to 184 ms after release. Reduced motion stayed at zero. |
| `node site/scripts/test-button-ownership.mjs` | Of 24 real browser clicks and taps 3 CSS px inside the link edges, 2 reached the link before and all 24 after. Adjacent form submissions fell from four to zero. |
| `node site/scripts/test-tab-focus.mjs` and `test-picker-interruptions.mjs` | Arrows skipped 48 hidden destinations across both reading directions. Explicit host selection remains separate. |
| `node site/scripts/test-surface-lifetime.mjs` with and without `--baseline` | One of four examples visible at 390 × 844. Over 32 frames the opaque fallback called the backdrop painters 128 times by default and 32 with `viewportMargin: 0`. The test counts calls. It does not measure frame rate. |

On an iPhone 17 and iPad A16 simulator (27.3, 24C64), XCUITest tapped standalone and navigation links at 3 and 41 pt inside a 44 pt face in WKWebView. All eight taps activated once. XCTest reported 22 pt text bounds. VoiceOver, physical touch and hardware keyboard input remain unverified.

Scroll between the three [layout examples](../site/src/pages/showcase/layout.astro) at 390, 820 and 1280 CSS px. Each retained one renderer through 20 section visits per browser and GPU backend in Chromium and WebKit. [Layout checks](../site/scripts/test-layout.mjs) compared mouse hits and masks against archived SwiftUI on macOS 27.2.1 (26B131) at 2×. All ten light and dark runs passed on WebGPU and the three opaque fallbacks. Stack edge error peaked at 0.5 pt. Minimum glass circle and capsule mask overlaps were 99.20% and 99.46%. The thin ellipse border reached 95.51%. These checks cover geometry. Moving highlights and refraction remain separate.

#### Web menu input under load

On macOS 27.3.1, `glassloom-6eaecde67489f6f2` passed 792 interruption trials in Chromium 161, Firefox 162 and WebKit 27.2. At 190 ms into a touch or pen reveal, opening a submenu and immediately going Back preserved both the outer mask and the inner motion in 24 cases that failed on `glassloom-7e11bc7863c76c22`. Reusing a pointer ID after a missing release committed only the new row in 48 synthetic trials. This tests recovery after a lost event. It cannot confirm delivery of the lost event.

For selection and dismissal, run `scripts/compare-touch --menus iPhone` and repeat for `iPad`. Move both output directories under one study folder and run `node site/scripts/replay-menu-input.mjs <study-folder> <engine>` with `chromium`, `firefox` and `webkit`. All 84 replays of the 28 SwiftUI simulator gestures matched in light and dark on iOS and iPadOS 27.3, including disabled rows, sliding past the menu and quick selection. See [return timing](#web-menu-return-timing) for the separate geometry comparison.

Run `node site/scripts/test-menu-interruptions.mjs <web-package> --load`. Repeat with `--baseline` and the package from `fe586f050`. On macOS 27.3.1 (26C91), the [replay](../site/scripts/test-menu-interruptions.mjs) improved from 384/600 to 600/600 across Chromium 161, Firefox 162 and WebKit 27.2. It covers synthetic touch and pen input at 402 and 820 CSS pixels, both text directions and both motion settings. A controlled clock checks that a late press inherits its lift, a cancellation can still stop a reveal and a row change delivered 520 ms late skips a settled glide.

Use `node site/scripts/test-menu-ownership.mjs "$MODULE"` with a versioned module directory. In those three browsers, 660 simulated actions and 24 keyboard routes passed. Against the preceding build, hidden rows caused 72 late activations, 72 incorrect arrow skips and 48 selections during touch or pen slides. A hidden toolbar also broke focus return in 24 cases. All 216 failed cases now pass. The extended interruption suite passed 232 cases per browser.

The additional Chromium run uses trusted CDP touch, 4× CPU throttling and capture-phase stalls. We timed pointer down to DOM expansion on an M2 Max. Each median covers two runs at both widths with and without Reduce Motion.

| Stall | Before | 0.3.0 (`glassloom-61f3d92c4bac9481`) |
| --- | ---: | ---: |
| None | 215.5 ms | 204 ms |
| 100 ms | 314.5 ms | 212 ms |
| 160 ms | 378.5 ms | 215 ms |
| 260 ms | 477 ms | 278 ms |

Chromium deferred a zero-delay timer for about 100 ms after the longest stall. When less than 100 ms remains, the next paint checks the original deadline. Ordinary holds use a single timer. The same contacts passed focus, keyboard handoff, drag and single-activation checks. These timings exclude physical input and display latency.

**Consecutive drags on WebKit.** On iPhone 17 and iPad A16 simulators running 27.3 (24C64), XCTest held the trigger for 550 ms, dragged to Lake and lifted. On `glassloom-6eaecde67489f6f2` both document menus received four pointer downs but only one pointer up. A passive UIKit observer on iPhone recorded all four lifts. WebKit delayed the second touch end until the third press. Disabling text selection on the trigger removed the text loupe from the trace and restored the releases. Disabling touch actions alone still lost releases in the shadow tree. The fix retains pinch zoom and leaves text selection elsewhere unchanged.

Run `scripts/check-webkit-menu-shadow <web-package> <new-output> --load 0 100 160 260 --consecutive`. Repeat in a fresh directory without `--consecutive` to insert an outside tap between trials. With `glassloom-4a3b0d54f1362ce7` all 16 consecutive and 16 isolated drags, split across document and closed shadow roots, each produced one pointer release, one selection and one dismissal. DOM expansion took 202–222 ms with up to 160 ms of blocked input and 268–281 ms with a 260 ms stall. This records input delivery and DOM changes, excluding display latency.

**Software recovery on the candidate.** On macOS 27.3.1, Chromium 161 with SwiftShader passed `node site/scripts/test-web-consumer.mjs --measure-recovery --stress` on `glassloom-00ac64d236618d4b`. Across 100 cycles per renderer all 1,000 first frames after rotation, panel, tab or page restoration met the 5,000 ms limit. Page restoration p95 was 831.2 ms on WebGPU and 57.4 ms on WebGL 2. The slowest WebGPU sample spent 768.1 of its 866.3 ms waiting for pixel readback. These times include the verification read. A second software renderer ran concurrently. This reproduces renderer contention, while the original Rust and simulator workload remains unverified.

The full `node site/scripts/test-web-consumer.mjs --stress --chromium-only` replay on the same candidate passed another 1,000 first frames, 100 artwork revocations per renderer and the package identity check. Page restoration p95 was 989.1 ms on WebGPU and 57.6 ms on WebGL 2.

**Recovery during builds.** With `node site/scripts/test-web-consumer.mjs --write`, two Chromium SwiftShader page restores took 5,285 and 6,211 ms on `glassloom-5ec080d90389554f` while Rust compilation and simulator checks ran concurrently. Two subsequent builds including the final package passed the unchanged 5,000 ms check. Load varied between runs. For `glassloom-61f3d92c4bac9481`, `node site/scripts/test-apple-gpu.mjs <web-package> chromium validation <result.json> --build --headless` and its WebKit equivalent passed 100 page, tab, panel and rotation cycles per renderer on the M2 Max. The minimum protected label contrast across the 4,096-color sweeps was 4.6299∶1. Isolate the software restore cost under repeatable contention before closing the performance check.

#### Web menu return timing

The [menu replay](../site/scripts/test-menu-handoff.mjs) compares quick and settled returns with SwiftUI on iPhone 17 and iPad A16 simulators running iOS and iPadOS 27.3. [Restore the comparisons](integration.md#recheck-the-archived-comparisons), run `node site/scripts/test-menu-handoff.mjs <web-package> --timed --light` and repeat with `--dark`. Add `--baseline` for the package built at `1641be55e`. On macOS 27.3.1, Chromium 161, Firefox 162 and WebKit 27.2 passed 108 scripted pointer reversals and 48 timed holds with `glassloom-4a3b0d54f1362ce7`. The largest measured shift on re-grip was below 0.002 CSS px.

As the labels fade, a tall menu pulls its far edge inward before the sides narrow. The extra movement scales with the depth of the panel and the amount of text revealed at release. A wide menu continues to spread briefly on a quick release. A deeper menu narrows as it folds back. Both appearances use the same curve. A reversal preserves the two samples surrounding the handoff and reuses the corner radii from opening.

| Mean absolute error in points | Earlier Web build | Current Web build |
| --- | ---: | ---: |
| Width from peak width, 169 samples per engine | 4.97 | 4.43 |
| Height from peak width, same samples | 4.90 | 4.74 |
| Height from the input marker | 4.62 | 4.25 |
| Width on settled iPad return, light | 6.38 | 4.46 |
| Width on settled iPad return, dark | 3.13 | 2.26 |

Timing remains open. Relative to peak width, the quick light iPad return reached minimum width 9 ms early and the dark return 15 ms late. The dark path still had 15.17 pt mean height error. Aligning to the input marker 27 ms earlier gave 2.70 pt. The quick light path measured from its input marker remained at 6.44 pt. Check physical display timing before adjusting the curve further.

### Desktop glass menu

The [SwiftUI reference](../reference/interaction/MenuReference.swift) uses a four-command `Menu` with button menu style and glass button style. It sits over a solid teal background in a 360 × 340 pt window. The trigger draws like a compact rounded rectangle. Opening it darkens the trigger in Aqua and brightens it in Dark Aqua. A separate native popup appears below it. GPUI draws the [same menu](../crates/glassloom/src/menu.rs) in a deferred layer within the app window.

The [shared replay](../reference/interaction/MenuReplay.swift) posts local events into the host or its popup and captures each state after 340 ms. On macOS 27.2.1 at 2× with Keyboard Navigation enabled, both implementations kept the trigger focused throughout all 30 checkpoints in each appearance. The focus ring remained visible after Return, pointer selection, Escape and outside clicks. This tests focus retention. A sheet that takes focus needs a separate restoration test.

- Down selected Depth contours and skipped the disabled Currents row on the next press. It crossed the divider to Reset view and stopped there. Up returned to Soundings. Return and a subsequent pointer click each invoked Soundings once.
- Hovering or clicking Currents left the menu open with no highlight or action. Escape and an outside click dismissed it. Space reopened it and the next keyboard selection invoked Depth contours once.
- Pressing Depth contours in the open menu, dragging to Reset view and releasing invoked only Reset view. Dragging out cleared the highlight. Releasing outside left the menu open until Escape. The command count stayed at four.
- A separate exploratory drag starting on the trigger highlighted a command in SwiftUI but the synthetic release did not reliably invoke it. The recorded row-to-row result applies to an already open menu. This study leaves physical pointer tracking from the trigger, direct touch, animated presentation and VoiceOver open. Separate studies below cover submenus and Windows.

[Light comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/light.png) · [Dark comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/dark.png) · [Measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/results.json)

| 2× Mac measurement | Aqua | Dark Aqua |
| --- | ---: | ---: |
| Trigger mean absolute RGB error at rest, out of 255 | 6.35 | 6.60 |
| Mean absolute RGB error over open panels, out of 255 | 10.50 | 5.67 |
| Highlight bounds in both implementations | 116 × 24 pt | 116 × 24 pt |

The [verifier](../scripts/verify-menu.py) checks the focus receipt and a ring pixel, measures the highlight at each stop and compares the same 126 × 117 pt panel crop at the native origin. It includes glyphs, dividers and the rim. The three enabled rows had matching centers at 122, 170 and 205 pt from the window top. The light panel is less saturated than SwiftUI’s, and the rim and shadow still differ. These measurements cover Regular on a single backdrop.

Linux runs used the [example](../crates/glassloom/examples/menu.rs) with software Vulkan. X11 and Wayland produced identical pixels at each scale in [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/linux/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/linux/dark/results.json) at 1× and 2×. AT-SPI exposed all four menu items, opened the popup and invoked Soundings once. Currents had no click action. The original adapter exported Currents as enabled. The [new Linux replay](#linux-accessibility-cache-and-disabled-controls) confirmed that the adapter now clears both availability flags. These checks cover accessible actions and settled pixels. They leave keyboard and pointer replay on Linux open.

#### Touch in desktop menus

The [AppKit run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/macos/touch.json) sent simulated direct contacts to the public Layers example and inspected its accessibility peers after each of 26 steps. The [Windows driver](https://github.com/cloakyard/glassloom/actions/runs/49786464803) injected the same sequence with Win32 and inspected UI Automation after each completed gesture. The [12 observations](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/windows/menu/observations.json) produced five distinct images. The disabled row, separator, cancellation and drag all left the open menu pixel-identical to the first opening. Both reported 44 pt command rows and a disabled Currents item. Pressing the separator, dragging from Depth contours to Soundings, cancelling a press and adding a second finger left the menu open. Only the two deliberate taps invoked callbacks, first Soundings and then Depth contours.

The [Wayland](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/linux/wayland-touch.json) and [X11](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/linux/x11-touch.json) runs used simulated contacts in focused GPUI windows. A 40-row root panel included a disabled command, a branch and a separator. The test checked commands after each interaction and compared the final callback order at 1× and 2× on both backends and at 1.25× and 1.5× on X11.

All six runs reported `[0, 1, 3, 99, 2, 39]`. The first three callbacks came from the first touch-sized row, a submenu and the fourth row after a 132 pt scroll. The enclosing view received no scroll events. One outside tap dismissed the menu and only the next reached the outside button. After Escape during a held contact, a fresh tap reached the button underneath (99). Reopening by mouse restored the compact submenu (2). End during a held touch followed by Return chose the last command (39) once.

The test also interrupted a press with another finger, replaced a label during a hold, crossed a row boundary within the movement threshold and reversed a horizontal drag. None invoked a command. These observations cover event routing and layout in the preview. Physical touch accuracy and comparison with a native touch menu remain open.

The [trigger refinement](https://github.com/cloakyard/glassloom/commit/717f4fd6) passed the same 36-step replay at all six scales and backends. In a separate Debian 13 capture at 1.5× under Xvfb with software Vulkan and simulated XInput 2 contacts, a 360 ms press changed 4,783 pixels inside the trigger, up from zero. Cancellation, swiping away and outside dismissal all restored the resting trigger. Previously, dismissal left 1,428 pixels changed around the focus ring. The reveal was slowed sixfold to inspect label clipping, so those frames cannot establish input latency.

#### Nested menu commands

The [three-level example](../crates/glassloom/examples/menu.rs) opens Style and then Weight from Layers. The [menu model](../crates/glassloom/src/menu/model.rs) keeps one open path and a keyboard owner. A preview can extend one level below that owner. Each [panel](../crates/glassloom/src/menu/panel.rs) has its own scroll position and draws through the same calibrated menu lens. A sibling replaces only the levels below the shared parent. Escape returns to the opening command. A leaf closes the whole menu before running its callback.

The [Linux replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/tree/README.md) passed 160 checkpoints across light and dark X11 and Wayland windows at 1× and 2×. The trigger sits near the right edge in the 2× fixture, forcing both panels to open to its left. All eight windows used one ordinary glass pipeline. Holding the trigger, dragging through Style and Weight and releasing over Fine invoked Fine once. Keyboard navigation, prefix search, Return and accessibility clicks used the same commands.

A pointer moving from Style to Weight can briefly cross Unavailable. In the first X11 replay, that single event closed Style, leaving Weight unreachable. The [pointer handler](../crates/glassloom/src/menu/aim.rs) projects a triangle from the last point on Style to the near edge of its child panel. Movement inside that region toward the child keeps the branch open. Resting on the sibling switches rows after 280 ms at most. This provisional interval starts at the first crossed row. Reversing direction, moving into the child, clicking or navigating with the keyboard supersedes the pending hover. The replay also stops on Soundings inside the same region and checks that Weight disappears.

In the Linux accessibility tree, each deferred panel is separate. Attaching the shared focus handle to the panel that owns the keys lets GPUI report its selected command as the active descendant. The pinned AT-SPI adapter omits the expanded flag. The parent row also supplies a description identifying an expanded or collapsed submenu. The replay checks descriptions, focus, role, click availability and selection. It does not measure speech output.

On Windows, the [first nested replay](https://github.com/cloakyard/glassloom/actions/runs/48996667783) stopped before capturing Style. The pinned AccessKit consumer 0.31.0 excludes nodes with an expanded flag from Invoke. The Windows adapter 0.29.2 lacks an ExpandCollapse provider. The menu now exposes branch state through FullDescription and retains Invoke. A local probe against the locked consumer reproduced the lost action in both states and confirmed that the description preserves it. The [Windows replay](../ports/windows/overlays.py) checks all commands and their Invoke availability before opening Style and at each subsequent level.

The [original Windows comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/tree/README.md#windows-ui-automation) passed seven checkpoints per appearance. In the first sample the image showed the closed trigger and the subsequent UI Automation query found the root menu. A second capture without input showed the panel. The saved frames distinguish a late first image from a menu that never opens. The three panel origins in the Weight state were (91, 105), (213, 153) and (303, 212) at 96 DPI. Return invoked Heavy once and restored focus to the Layers button.

The [keyboard preview study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/tree/previews/README.md) pairs SwiftUI with Glassloom on macOS 26.7.3 at 1× with Reduce Motion and Reduce Transparency on and Keyboard Navigation off. SwiftUI shows the child before the user presses Right. The parent keeps focus and turns gray only after entry. Reserving the arrow column across each panel and overlapping the outer 5 pt aligned all three active row widths at 147, 96 and 71 pt. A temporary popup focus handle lets the user navigate without putting a ring on the trigger. Over the same SwiftUI menu pixels, mean absolute RGB error fell from 45.74 to 14.66 in light mode and from 54.45 to 34.53 in dark mode. The opaque dark panel was too light on teal in that study.

The [first paired test after those changes](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/tree/previews/macos/after/results.json) matched 13 of 14 checkpoints in each appearance. When typing “so”, the native menu highlighted Reset view. In an isolated comparison, Quartz-backed events highlighted Soundings. Using those events in both applications matched all [28 focus, action and geometry checks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/tree/previews/macos/quartz/results.json). The desktop example also passed 176 checks on Linux and 14 on Windows. Repeat on a 2× Mac with transparency and Keyboard Navigation on. Repeated letters, unmatched prefixes, opening motion, spoken feedback and physical diagonal movement remain open.

If a frame exactly duplicates its predecessor, the recorder saves the duplicate and waits 180 ms before sampling again, up to twice, without repeating the key. The [Mac replay after the touch changes](https://github.com/cloakyard/glassloom/actions/runs/51311545835) passed all 28 checkpoints without retries. The dark panel fill over teal was within one RGB level of SwiftUI. Across changed pixels in the open panels, mean absolute RGB error was 5.54 in Aqua and 5.30 in Dark Aqua. These checks cover settled states. Opening latency remains unmeasured.

#### Opaque menu colors

On macOS 26.7.3 with Reduce Transparency, six backgrounds from black through white gave the same SwiftUI menu face in each appearance. Red, green and blue changed the face and edge independently. The [solid panel study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/tones/README.md) uses those nine colors to set a neutral tone and a response to chroma. A host with a known uniform color supplies it to `GlassMenu::opaque_backdrop`. The shared renderer uses the current window profile for every panel without reading the backdrop.

On six additional colors, mean absolute error over the full rounded panel fell from 12.266 to 5.496 in light mode and from 33.529 to 5.301 in dark mode, in 8-bit RGB values. The flat face came within one level per channel. Both runs matched the 28 keyboard and focus stops. That first comparison excluded the trigger and desktop shadow.

The [second comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/finish/README.md) measures both trigger states separately. A 19/255 blend at rest and 42/255 when open brought the mean fill error to 0.5 levels or less in each appearance on the same six validation colors. SwiftUI’s label lost contrast over some extreme colors. Glassloom chooses black or white from the relative luminance of the solid fill. It uses translucent ink only when the quantized result still reaches 4.5∶1. The whole-control measurement includes this deliberate difference, text rasterization and the arrow.

Keeping a 13 pt radius and drawing a continuous outer curve reduced corner error from 6.995 to 5.729 in light mode and 6.954 to 6.008 in dark mode. Adding four RGB levels just inside the light rim reduced the straight inner edge error from 3.944 to 0.167. The dark inner edge stayed at 0.111.

The [workbench](integration.md#try-the-calibration-workbench) places a live nested menu beside SwiftUI. A Linux replay changed both trigger blends, face tint, rim and radius, then restored the default rendering with the edits still loaded. Eight solid menu windows passed 22 interaction and AT-SPI checkpoints each without recorded glass worker or pipeline activity. These checks cover software Vulkan on X11 and Wayland and 1× macOS with reduced transparency. Native 2× edges, live refraction over textures, desktop shadow and physical GPU performance remain open.

#### Textured menu backgrounds

The [menu texture study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/textures/README.md) compares the same crop of stripes, shifted stripes, coffee and raster text. SwiftUI and Glassloom record the bare host, an open tree and the result of Escape before changing the scene. A final return to the first pattern checks for stale content. A 7 pt shift gives a separate measure of whether the material responds to a moving pattern. This is a comparison of settled positions.

At 1× with Reduce Transparency, SwiftUI transmitted no stripe movement through the flat face. Over coffee its light and dark faces still carried a warm tint. The sample now uses the mean encoded sRGB value of the source image inside the expected panel bounds. The trigger stays on teal. In the matched Mac replay, mean absolute color error in a clear strip of the coffee panel fell from 7.37 to 0.86 in light mode and 11.79 to 1.13 in dark mode. This is a host-provided hint for the solid material. The live path uses the renderer’s backdrop.

On X11, 104 [paired workbench views](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/textures/workbench/results.json) check live glass at 1× and 2× in both appearances. The custom preview shares the menu’s renderer. It has a fixed width and no commands. Disabling frost and refraction separately changed the stripe pattern inside both panels while keeping the outer shadow unchanged. Reducing saturation to zero over the photograph changed the interactive panel by 33 to 36 RGB levels. Comparing defaults restored every pixel of the paired sample. Native measurements on a 2× Mac with transparency enabled remain open.

#### First menu opening on Windows

The [Windows build patch](../patches/gpui-0.2.2-windows-glass-bytecode.patch) compiles the vertex and pixel shader with the [same D3DCompile helper](../ports/windows/renderer/glass_shader.rs) used by the WARP tests. The opt-in renderer embeds the resulting DXBC in the application. Changing a window’s size still creates a new backdrop texture and device resources. The shader bytes survive resize. Builds targeting Windows from a different host cache the runtime compiler’s output in the process. The choice of compilation path leaves the shared glass calibration and 112-byte parameter buffer unchanged.

In [eight paired trials](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/windows-startup/README.md) at 96 DPI, median input to first visible root fell from 619.4 to 95.1 ms. The 509.2 ms median spent preparing bytecode on the first draw fell to 3 µs. The median cost of creating device resources was 2.6 and 2.5 ms respectively. All paired panel crops matched, including the first visible readback and the resized view. Reopening improved in four of eight pairs.

In the [UI Automation repeat](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/windows-startup/README.md#first-image-after-ui-automation-invoke), the first screenshot now matched the visible root in both appearances. All later screenshots were identical to their earlier counterparts.

The first complete readback includes input delivery and time in PrintWindow. This measures the Windows Server software runner. Display presentation, physical GPUs and other DPI settings remain open.

#### First menu opening on Linux

A closed menu normally paints only its trigger. On software Vulkan the first activation used to compile the ordinary glass pipeline on demand. Visible, enabled glass triggers can now request a private 16 × 16 draw after the first presentation. The switch’s lifted lens has priority if both controls request preparation in the same frame. The renderer skips preparation when an existing pipeline can already draw the control.

In the first experiment, four of twelve prepared X11 windows compiled the pipeline twice when input arrived before the worker finished. The worker and the first real draw now share a single pipeline slot for the same texture format. The renderer takes a finished target if available. An early draw can still wait on compilation of that pipeline, but it can proceed without receiving the worker’s target. All 24 prepared windows built the pipeline once, including two late handoffs.

The [paired capture report](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/first-open/README.md) measures from the AT-SPI action to the first observed panel, including screenshot overhead. Light and dark medians fell from 832 to 393 ms and 763 to 418 ms on X11, and from 726 to 306 ms and 712 to 257 ms on Wayland. All 144 settled frames matched the preceding build on this host. The median from launch to first panel sample fell from 3,320 to 2,920 ms. Two of 24 matched pairs took longer from launch.

One additional X11 pair began with a light trigger in a dark window. Its prepared opening took 1,291 ms against 739 ms cold. We retained the pair, added a check for the trigger appearance and repeated both launches. Black startup frames remain visible in some captures. The test covers a single menu on llvmpipe. It leaves early physical input, hardware GPU behavior and native opening motion open.

#### Linux window appearance at startup

The [first render study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/appearance/README.md) recorded two light draws before dark in each of four baseline windows. All four first nonblack screenshots were already dark. GPUI previously launched the app before dispatching the first queued color scheme. The development renderer now subscribes before reading the preference and consumes timely replies before launch. A single 100 ms deadline bounds startup across the appearance, motion and contrast reads.

All 16 launches with a responsive portal used the requested appearance from the first draw. Eight more opened in light mode while the portal was suspended, then redrew in dark when it resumed. Eight without a session bus drew the light fallback. All 24 connected windows kept their three menu levels open through two appearance changes and selected Fine once. These software Vulkan runs cover X11 and Wayland, 1× and 2×, glass and opaque panels. The earlier first-open timings remain separate.

#### Menus and switches in one window

A menu used to lose its preparation request when a switch painted in the same frame. The switch shader was ready on press, but opening the menu still compiled a second pipeline during input. The [mixed window](../ports/linux/examples/glass_preparation.rs) reproduced this in either paint order.

The scene now collects the distinct shader variants the visible controls request. After presenting the first frame, one worker uses a private 16 × 16 scene to prepare the switch lens. It publishes the prepared target and releases the switch from its temporary tinted face before drawing the menu surface. Each pipeline uses a shared initialization slot. An early menu can build the pipeline itself or reuse the worker’s build. A resize can reuse both slots as long as the texture format matches. The [offscreen replay](../ports/linux/examples/backdrop_regions.rs) checks input before either submission, between them and after both.

The [window replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/mixed/README.md) compares pointer input with the preceding renderer. A window with one glass control and one opaque control requested only one variant. A window with only opaque, disabled, empty, motionless, fully clipped or transparent controls launched no worker. The controls still read calibration and sample the real backdrop at paint time. The worker has no copy of the displayed scene.

#### Controls that appear later

A window may reveal a menu only after the user changes a setting. The first implementation considered the window ready once it had any prepared glass. A switch’s specialized shader handles a lifted lens, so a later menu had to compile its own shader on first use.

On software Vulkan, a newly visible menu now requests the missing surface pipeline. If the switch is still preparing, its worker picks up the request after publishing the lifted lens. Once that worker finishes, a later request can start one separate draw using the same pipeline slot as the live window. The decision to queue or start the draw is synchronized. Shader compilation and submission happen outside the lock. A second reveal reuses the slot. A previously prepared ordinary menu shader also handles a switch, so adding the switch needs no additional work. Hardware GPU drivers continue to use the general pipeline.

The [late control replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/late/README.md) covers windows with a prepared switch, a switch that has already drawn its lifted lens, and a menu followed by a new switch. Offscreen checks exercise requests during preparation and across resizes.

On llvmpipe, a menu that had been hidden and restored opened sooner in all 16 pairs. Median time from pointer press to the first visible panel sample fell from 561 to 259 ms. Clicking as soon as the trigger appeared shortened six of eight openings, with the median falling from 547 to 513 ms. Two openings took 24 and 3 ms longer. These measurements include capture overhead. All 152 paired states matched the previous build pixel for pixel.

#### Immediate menu opening during shader preparation

When the first click arrives during preparation, the live draw can wait for the worker’s pipeline and then spend more time submitting its own commands. The [timing replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/timing/README.md) follows both threads and the pointer from dispatch to the first changed sample inside the panel. All 16 full-source presses arrived while wgpu was creating the pipeline. None overlapped the worker’s private queue submission.

On CPU adapters the renderer now gives wgpu a smaller source for an active standalone surface. The [generator](../scripts/ordinary_shader.py) removes marked blocks from the shared WGSL before parsing. The original specialization constant still applies. Continuous corners, the lifted switch lens and the finish controls use the same formulas. The general shader remains available for buttons, groups and inactive glass.

In 16 llvmpipe pairs the median pipeline build fell from 213 to 82 ms. Median time inside the first live pipeline lookup fell from 168 to 36 ms. The menu appeared sooner in 15 pairs, with median time from press to first observed change falling from 540 to 407 ms. One light X11 2× opening rose from 521 to 886 ms. The smaller source still spent a median 310 ms inside the live queue submission. The private and live submissions overlapped in 12 of 16 windows, so their durations cannot be added.

All 32 first visible panel crops matched the settled panel. The [offscreen sweep](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/timing/regions/summary.json) matched all 372 full-snapshot comparisons, including 36 with custom finish settings. Physical input, hardware Vulkan and SwiftUI opening motion need separate measurements.

A [follow-up experiment](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/handoff/README.md) skipped the private draw when an ordinary live draw arrived during compilation. Nine of 16 openings were faster, but only six of the 13 actual handoffs were faster. For those 13 the median within-pair change was an 18 ms delay. Overlapping submissions disappeared while the live submit cost persisted. The renderer keeps its existing scheduling.

#### Windows bitmap, color and shape comparisons

The Windows Server 2022 client ran the same bitmap, gradient and shape examples as the Mac and Linux studies in light and dark at 96 DPI. The native reference is a key SwiftUI window on macOS 27.2.1 at 2× with standard accessibility settings. The grader converts embedded profiles to sRGB and compares the 1× pixels on the 2× reference grid. Pixel differences use a 0–255 scale. [Windows environment](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/images/windows/environment.json) · [Windows inputs](../ports/windows/drawing.py) · [Drawing grader](../scripts/verify-windows-drawing.py)

##### Bitmap placement and texture edges

A 64 × 40 px coastline filled a 115.2 pt aspect-fit width. Windows originally floored the origin and rounded the width up, placing the leading-aligned right edge at 140 pt and the trailing-aligned left edge at 60 pt. Rounding the two physical edges independently placed them at 139 and 61 pt, matching SwiftUI. The centered asset still differs by up to 0.5 pt between the 1× and 2× grids. Original and double-density assets retained their 64 × 40 and 32 × 20 pt sizes. All six layouts restored correctly. [Light bitmap measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/images/windows/light/results.json) · [Dark bitmap measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/images/windows/dark/results.json)

Linear filtering also sampled neighboring texels outside the image's atlas allocation. In the dark template, the top-center pixel measured RGB (167, 130, 72) on Windows and (240, 181, 89) in SwiftUI. Clamping the sampling coordinates to the first and last texel centers reproduced the native pixel. Across 36 perimeter samples per appearance, the largest channel error dropped from 81 to 1 in light and from 113 to 2 in dark. An intermediate build with only the placement fix preserved the earlier colors on all three integer-aligned tiles. The leading aspect-fit tile's mean error in light went from 3.071 to 1.735 with alignment and to 1.242 after the sampling correction. The Regular glass rim over the artwork still differed by 9.63 in light and 8.99 in dark. [Before, intermediate and final measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/images/windows/alignment.json) · [Placement patch](../patches/gpui-0.2.2-windows-bitmap.patch) · [Atlas patch](../patches/gpui-0.2.2-windows-atlas-edges.patch)

##### Solid colors and gradients

The examples use the same three source colors for solid swatches and six gradient tiles. The replay moved the middle stop from 36% to 68%, shifted the radial centers, rotated the angular sweep and changed the opacity of the stops. Returning to the initial state restored the Windows drawing exactly. The largest average RGB difference in an opaque gradient tile was 1.67 in light and 1.65 in dark. Across translucent tiles it was 3.31 and 1.69. Across the solid swatches it reached 6.67 and 2.00. These fixtures use sRGB with explicit adaptive stops. Other color spaces and desktop high-contrast palettes remain open. [Light measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/gradients/windows/light/results.json) · [Dark measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/gradients/windows/dark/results.json)

##### Shape hits, outlines and moving glass

All 21 presses in each appearance hit the same named shape or background as SwiftUI. The geometric test includes empty circle corners and points inside the capsule but outside a circle. Filled rectangles, rounded rectangles, circles and capsules overlapped their SwiftUI silhouettes by 98.74–100% in the wide and tall layouts. These are intersections divided by unions of binary masks. The circle’s 4 pt inside border overlapped by 90.88% in light and 90.15% in dark at 1×. The 1× grid cannot reproduce every 2× contour. [Coordinates](../reference/interaction/shapes.points) · [Light results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/shapes/windows/light/results.json) · [Dark results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/shapes/windows/dark/results.json)

Across five backdrop positions and a return, clipping 24 pt from each upper lens preserved every compared pixel on its visible side. The exposed strip showed the backdrop, the green foreground stripe remained intact and the moving colors inside each lens followed the SwiftUI reference in the same direction. At rest, continuous corners reduced average rim error across six glass samples from 14.61 to 11.43 in light and from 9.74 to 7.35 in dark. These captures measure settled geometry and color. Frame timing on Windows remains open.

The [Windows path coverage change](#windows-layout-and-range-controls) improved the light ellipse border from [88.45%](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/shapes/windows/before-path-coverage/light/results.json) to 88.75%, clearing the 88.58% target. Dark improved from [88.03%](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/shapes/windows/before-path-coverage/dark/results.json) to 88.81%, still below the 88.89% target. In a later [Windows 11 ARM replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/ellipse-stroke/README.md), the current border reached 88.89% on the light palette and 89.37% on dark at 96 DPI. Both passed. The six clipped frames in each appearance were unchanged. The compact dark gray sample had a rim error of 5.04 with continuous corners and 4.43 with circular corners. Each report retains the target and observation, and `--require-targets` fails while a target is missed. Fractional display scaling and physical GPU runs remain open. [SwiftUI shape fixture](../reference/interaction/ShapeReference.swift) · [Clipping check](../scripts/verify-shape-motion.py)

##### Default lens travel across a horizontal split

On December 30, SwiftUI on macOS 27.3.1 (26C91, 2×) and Glassloom on Windows 11 ARM64 (26300.10251, UTM, 96 DPI) replayed three directions in Light and Dark. All 198 tagged Windows poses matched their independent settled reads. After rotating the color boundary, 222 of 288 half-point changes remained closer to the original SwiftUI response than to a frozen lens. Horizontal motion passed 32/96, vertical 94/96 and diagonal 96/96. At matched 1× sampling, 288/288 passed. The difference survives the rotation, so keep the original 2× comparison and investigate rim sampling before changing refraction.

During 24 sweeps, all 1,829 visible client reads matched their tags. Polling caught 382/384 changes at 30 Hz and 362/384 at 60 Hz. Desktop Window Manager confirmed global frames but returned no display timestamps. Missing observations cannot establish dropped frames or application presentation times.

Rebuild the Windows example with `scripts/build-windows-arm64 -o target/shapes.zip shapes`. Extract it in a fresh Windows checkout with Python and Pillow. Run `python ports/windows/shape_fractional.py shapes.exe windows --matrix --horizontal-split` from that checkout. This sends C key events and restores the original appearance. Copy only the resulting `windows` directory into the fresh Mac run directory below before grading.

```sh
run=$(mktemp -d target/shapes.XXXXXX)
xcrun swiftc reference/interaction/ControlRecording.swift reference/interaction/ShapeMotion.swift \
  reference/interaction/ShapeReference.swift -target "$(uname -m)-apple-macos26.0" -o "$run/native"
for axis in x y xy; do
  for theme in light dark; do
    dest="$run/apple/$axis/$theme"
    mkdir -p "$dest"
    "$run/native" "$dest" "$theme" --fractional "--first-$axis" --horizontal-split || exit 1
  done
done
# Place the guest captures under "$run/windows" before running this command.
python3 scripts/verify-default-sweeps.py --pack "$run" --folder "$run/graded" --horizontal-split
```

#### Windows menu and sheet focus

On Windows Server 2022 at 96 DPI, the standalone examples replayed the keyboard and pointer inputs from the 2× macOS 27.2.1 SwiftUI recordings. Each Windows frame came from the foreground client window. We compared its pixels, the application's callback counts and the focus reported by an external UI Automation client. The SwiftUI references were recorded with Keyboard Navigation on. [Menu input](../reference/interaction/MenuReplay.swift) · [Sheet input](../reference/interaction/SheetReplay.swift) · [Windows runner](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/windows/environment.json)

##### Windows menu activation

All 30 settled states per appearance matched SwiftUI on open or closed state, highlighted command and callback count. Down skipped Currents. Dragging from Depth contours to Reset view invoked Reset view once. Releasing outside left the menu open until Escape. Windows reported the highlighted command to the accessibility client and restored focus to Layers after dismissal. Its highlight measured 112 × 24 pt against SwiftUI’s 116 × 24 pt. Their vertical centers matched at 122, 170 and 205 pt. Across open states the mean absolute RGB difference in the panel crop was 17.80/255 in light and 10.44/255 in dark. The crop includes text, rim and shadow. [Light menu](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/windows/light/results.json) · [Dark menu](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/windows/dark/results.json)

The original Windows Layers button exposed neither Invoke nor ExpandCollapse. It now exposes Invoke. Within the open menu, SetFocus moves the highlight without dispatching a command. Return or Invoke dispatches the chosen command once. The disabled item has no Invoke action. The pinned adapter still lacks ExpandCollapse for the opener. [Before the fix](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/windows/before-invoke/light/rest.json) · [After the fix](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/windows/light/observations.json)

##### Windows sheet dismissal

All 18 settled keyboard and pointer states per appearance matched the SwiftUI focus target and callback counts. Both panels measured 288 × 156 pt. Cancel received initial focus. Tab and Shift-Tab cycled between the two buttons. Space activated the focused button, Return chose Reset and Escape cancelled. A click on the covered opener left the sheet open. Across six presentations, three confirmed and three cancelled, each returning focus to Map options. In four further assistive steps, the client opened and dismissed via each action. While open, the Windows tree exposed only the named pane and its two buttons. [Light sheet](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sheet/windows/light/results.json) · [Dark sheet](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sheet/windows/dark/results.json)

| Sheet region sampled with Cancel focused | Light mean RGB difference / 255 | Dark mean RGB difference / 255 |
| --- | ---: | ---: |
| Standard panel | 8.31 | 8.07 |
| Explicit Regular glass panel | 11.55 | 8.91 |
| Backdrop above the panel | 0.34 | 0.67 |

The comparison converts the native image to sRGB and averages its four device pixels per Windows pixel. It grades the settled geometry independently of the color difference. Windows nested presentations, opening and closing motion, touch, fractional scaling and screen-reader announcements remain open. Regrade both appearances with `python3 scripts/verify-windows-overlays.py light --check-recorded` and the corresponding `dark` command. [Replay](../ports/windows/overlays.py) · [Verification](../scripts/verify-windows-overlays.py)

### Desktop confirmation sheet

The [native fixture](../reference/interaction/SheetReference.swift) presents a SwiftUI `.sheet` over the same solid teal window as the menu. For the first two presentations SwiftUI supplies the background. The remaining four use `.glassEffect(.regular, in: .rect(cornerRadius: 18))` over a clear presentation background. On macOS 27.2.1 the default sheet looked opaque in both appearances. Regular glass produced a subtle tint and brighter edges in Aqua. In Dark Aqua the center of the panel brightened from roughly 42 to 65 out of 255. Both treatments dimmed and desaturated the parent.

[Light comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sheet/light.png) · [Dark comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sheet/dark.png) · [Results by checkpoint](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sheet/results.json)

| Mean absolute RGB error per channel, out of 255 | Aqua | Dark Aqua |
| --- | ---: | ---: |
| Standard sheet, Cancel focused | 1.73 | 2.27 |
| Regular glass sheet, Cancel focused | 4.94 | 3.05 |
| Parent background above the open sheet | 0.33 | 0.33 |

The [replay](../reference/interaction/SheetReplay.swift) sends events to the host or its attached sheet. The [verifier](../scripts/verify-sheet.py) checks window ownership, focus receipts, visible focus rings, centerline bounds and callback counts after a 610 ms settling interval. At 2× both panels measured 288 × 156 pt. The GPUI host is one point taller, so the comparison centers each crop in its own window. The panel score includes text, buttons, focus and edges. It excludes the opener and window chrome. The backdrop score covers a separate strip above the sheet.

SwiftUI and GPUI matched all 18 stops per appearance with Keyboard Navigation on. Cancel received initial focus. Tab moved to Reset and wrapped back to Cancel. Shift-Tab reversed the traversal. Clicking the opener through the modal background left focus on Reset and triggered no action. Return activated Reset even when Cancel had focus. Space followed focus. Six openings produced three confirmations and three cancellations, each followed by visible focus on the opener.

The [GPUI sheet](../crates/glassloom/src/sheet.rs) is an in-window layer. SwiftUI uses a separate attached window. The GPUI treatment draws a neutral backing under the glass, so little backdrop color comes through. Its rim and focus tint still differ. Evidence covers a single background and settled states. [Animation timing](#sheet-motion-and-focus) is measured separately. See [nested review and confirmation](#nested-review-and-confirmation) for a second level. Complex content, VoiceOver, hardware Vulkan and Windows remain open.

On Linux the [example](../crates/glassloom/examples/sheet.rs) exposed a named AT-SPI dialog. The opener had no click action while the dialog was visible. Tab cycled through both buttons, Escape cancelled, Space reopened the dialog and an accessibility click confirmed once. The [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sheet/linux/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sheet/linux/dark/results.json) runs produced identical X11 and Wayland frames at each scale using software Vulkan.

### Sheet motion and focus

The [replay](../reference/interaction/SheetReplay.swift) opens the standard SwiftUI sheet with Space, closes it with Escape, repeats with Return, then opens the explicit Regular glass sheet and cancels. The same six events run against the GPUI control. ScreenCaptureKit records a 320 × 280 pt crop at 2×. Frames keep their original presentation timestamps, including repeats. Both sets of inputs use the host clock.

On macOS 27.2.1 the sheet appeared about 32 pt above its resting position and moved down without a width change. The panel reached full opacity while the parent was still dimming. The blue ring stayed on the opener during entry, appeared on Cancel after settling and returned to the opener on dismissal. With Reduce Motion on the sheet appeared in place. GPUI keeps input inside the overlay during entry and blocks the opener until dismissal. [Motion implementation](../crates/glassloom/src/sheet_motion.rs)

[Light replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sheet/motion/light.mp4) · [Dark replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sheet/motion/dark.mp4) · [Measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sheet/motion/results.json)

| Mean absolute difference from SwiftUI | Aqua | Dark Aqua |
| --- | ---: | ---: |
| Visible focus ring timing before animation | 268.85 ms | 280.73 ms |
| Visible focus ring timing with animation | 9.63 ms | 13.40 ms |
| Vertical position during joint visibility | 1.14 pt | 1.47 pt |
| Panel color per channel, out of 255 | 4.47 | 2.45 |
| Background color per channel, out of 255 | 0.81 | 1.85 |
| Focus ring timing with Reduce Motion | 29.77 ms | 16.75 ms |

The [verifier](../scripts/verify-sheet-motion.py) samples the last presented frame every 10 ms for 400 ms from each key event. It tracks the title by matching signed glyph edges against each implementation’s settled title. Position is compared only when both titles exceed 35% of the reference contrast. Separate blank patches measure face and backdrop differences. Every transition contributes equally. The baseline uses the previous instant GPUI sheet with the new recorder. A separate check verifies that the opener ring remains visible during standard entry.

Focus timing uses the first sustained destination ring in the recorded pixels. The main-loop focus samples in each timeline can lag when AppKit handles a modal transition. Under Reduce Motion both implementations had zero measured travel, but the first Aqua ring appeared about 73 ms earlier in GPUI. The glass fade still differs, particularly over the light backdrop. The clips show the opening and Escape paths at half speed. Return is included in the measurements.

Linux reruns passed the settled X11 and Wayland checks at 1× and 2× in both appearances. Frame timing on Linux and Windows is unverified. Rust tests cover an early reversal and repeated dismissal. The next replay covers keyboard interruptions.

### Interrupted sheet presentation

On macOS 27.2.1 at 2×, both Regular glass sheets passed eight checkpoints per appearance. Escape during entry let the sheet open fully before Cancel dismissed it. Space during dismissal gave Map options focus briefly and opened a new sheet. Removing Map options during the last presentation left Cancel focused. On dismissal, focus moved to Layers. A separate Space activated Layers once. Each app recorded four opens, four cancellations and zero resets.

[Light replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sheet/interruptions/light.mp4) · [Dark replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sheet/interruptions/dark.mp4) · [Measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sheet/interruptions/results.json) · [Verification](../scripts/verify-sheet-interrupts.py)

| Last observed focus change from the first key | SwiftUI light | GPUI light | SwiftUI dark | GPUI dark |
| --- | ---: | ---: | ---: | ---: |
| Early Escape returns to Map options | 597.4 ms | 593.5 ms | 597.4 ms | 609.5 ms |
| Rapid reopen reaches Cancel | 559.5 ms | 579.4 ms | 574.9 ms | 576.4 ms |
| Dismissal reaches Layers | 276.9 ms | 293.4 ms | 271.4 ms | 281.7 ms |

The [recorder](../reference/interaction/SheetReplay.swift) posted the second key to its own process 90–97 ms after the first. This measures posting time. The system may deliver the key later. Main-loop focus polling can also lag during a native sheet animation. GPUI briefly assigns the old handle before checking the repainted host. The fixture has one surviving button. The [multiple-control replay](#nested-review-and-confirmation) below establishes which survivor receives focus when the opener sits between two buttons.

The old GPUI sheet reversed immediately on Escape and swallowed Space during dismissal. The [motion code](../crates/glassloom/src/sheet_motion.rs) now holds the fully open sheet for 45 ms on queued Escape. The [button](../crates/glassloom/src/button.rs) accepts a targeted reopen action after dismissal. If its handle disappears, the queued action is discarded.

We sampled a blank backdrop pixel every 10 ms for 700 ms, scaling its red channel between each app’s idle and open values. The mean absolute difference on early Escape was 2.55 percentage points in light and 5.10 in dark. Rapid reopening differed by 8.82 and 4.10 points respectively. A second GPUI run against the same SwiftUI frames passed, with light reopening down to 2.70 points. The clips still show different button shapes and focus ring timing. These measurements cover standard motion on Mac. Linux checks cover settled behavior only.

### Nested review and confirmation

SwiftUI attached the second sheet to the first. Both occupied the same 288 × 156 pt rectangle at (36, 92) in the 360 × 340 pt window. The backdrop stayed at the same settled brightness. The [GPUI host](../crates/glassloom/examples/sheet/nested.rs) retains both presentations and renders the top one in place. The parent’s actions leave the active view until the child closes.

[Aqua comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sheet/nested/light.png) · [Dark Aqua comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sheet/nested/dark.png) · [Measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sheet/nested/results.json) · [Verifier](../scripts/verify-sheet-nested.py)

The [SwiftUI fixture](../reference/interaction/SheetReference.swift) and GPUI passed 17 checkpoints per appearance on macOS 27.2.1 at 2× with Keyboard Navigation enabled and standard motion, contrast and transparency. A repeat GPUI run produced the same measurements.

| Interaction | Observed result |
| --- | --- |
| Space on Review | Cancel takes focus in the child. Tab reaches Reset, then wraps to Cancel. |
| Click Places behind the child | Neither sheet closes. Places receives no action. |
| Escape in the child | Only the child cancels. Review regains focus. |
| Reopen and press Return | Reset runs once. The parent stays open with Review focused. |
| Escape in the parent | Map options regains focus. |
| Remove Map options from between Places and Layers, then close | Layers receives focus. Tab wraps to Places. Each button responds once to a separate Space. |

The previous fallback picked the first available tab stop. In this three-button layout, that would select Places. Saving the immediate successor fixed this three-button case. The [four-button replay](#focus-after-multiple-removals) shows why the sheet now remembers the remaining order too.

The mean absolute RGB difference per channel across the child panel was 4.80 out of 255 in Aqua and 2.96 in Dark Aqua. After Escape the parent differed by 4.76 and 2.92 respectively. The pictures show remaining differences in the focus tint, panel edge and background button corners. This study checks settled states. The [motion replay](#nested-sheet-motion) measures the transition between them.

Linux passed 15 checkpoints in each combination of X11 or Wayland, 1× or 2× and light or dark. AT-SPI opened Map options, chose Review and activated Reset. Only the active dialog exposed its actions. Keyboard input handled cancellation, reopening, removal and both surviving buttons. The captures were identical between compositors at each scale and appearance on llvmpipe. [Light receipts](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sheet/nested/linux/light/results.json) · [Dark receipts](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sheet/nested/linux/dark/results.json)

### Focus after multiple removals

On macOS 27.2.1 at 2×, SwiftUI sent focus to **Route** when both Map options and Layers disappeared. The earlier GPUI implementation went back to Places. Pressing Space after dismissal therefore activated a different command, even though both runs ended with exactly one activation of each surviving button.

[Light comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sheet/recovery/light.png) · [Dark comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sheet/recovery/dark.png) · [Mac results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sheet/recovery/results.json) · [Verifier](../scripts/verify-sheet-recovery.py)

| Input | SwiftUI and corrected GPUI | Previous GPUI |
| --- | --- | --- |
| Four Tabs from Map options | Layers → Route → Places → Map options | Same |
| Space, then remove Map options and Layers | Cancel in the sheet | Same |
| Escape | Route, no action | Places, no action |
| Space | Route runs once | Places runs once |
| Tab, then Space | Places runs once | Route runs once |
| Tab again | Route | Places |

[GlassSheet](../crates/glassloom/src/sheet.rs) now keeps the tab order from the last paint before presentation. It stores weak handles so controls can be released while the sheet is open. It checks the restored host after repaint and respects focus changes made by the close callback. The surviving control receives no queued action intended for the opener.

All 12 checkpoints matched in Aqua and Dark Aqua. The verifier checks the visible ring independently of the reported focus and compares action counts after each key. The Mac captures still show rounder corners and a different rim on GPUI’s compact buttons. This test covers two adjacent removals with two surviving controls. It leaves a completely replaced tab order unmeasured.

On Linux, the same 12 checks passed on X11 and Wayland at 1× and 2× in light and dark. The keyboard drove the replay. AT-SPI checked which buttons remained and whether their click actions were available. The client’s default cache could still report a disabled button after dismissal, so the test queries the live interfaces with caching off. These results cover the llvmpipe software renderer. [Light results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sheet/recovery/linux/light/results.json) · [Dark results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sheet/recovery/linux/dark/results.json)

### Nested sheet motion

On macOS 27.2.1 at 2×, the Regular glass confirmation travelled roughly 31 pt down over the parent. As it moved, the exposed lower edge of the parent darkened and the backdrop stayed steady. Escape and Return both revealed Review in its original position. With system Reduce Motion on, both SwiftUI and GPUI changed the contents in place.

[Light replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sheet/nested/motion/light.mp4) · [Dark replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sheet/nested/motion/dark.mp4) · [Measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sheet/nested/motion/results.json) · [Verifier](../scripts/verify-nested-motion.py)

| Mean absolute difference from SwiftUI | Aqua | Dark Aqua |
| --- | ---: | ---: |
| Focus ring timing before animation | 281.15 ms | 274.30 ms |
| Focus ring timing with animation | 13.30 ms | 9.13 ms |
| Child position while visible in both | 1.47 pt | 0.84 pt |
| Parent lower edge per RGB channel, out of 255 | 3.31 | 2.98 |
| Focus ring timing with Reduce Motion | 30.38 ms | 26.18 ms |

The [GPUI implementation](../crates/glassloom/src/sheet.rs) copies the parent’s labels, focus cue and material for drawing only. The parent has no active buttons while covered. Fading the glass and neutral backing at the same rate obscured the parent text too quickly. Slowing the backing fade and shading the exposed rim reduced the lower-edge error from 6.18 to 3.31 in Aqua and from 5.06 to 2.98 in Dark Aqua in successive runs. Timing varies between runs.

The [recorder](../reference/interaction/SheetReplay.swift) opens the child, cancels it with Escape, reopens it and confirms with Return. We sample the latest presented frame every 10 ms for 400 ms after each key. To separate overlapping messages, the verifier removes the stationary parent’s signed horizontal glyph edges before matching the moving child against its own settled text. It compares vertical position only above 30% of settled contrast in both recordings. The backdrop and exposed lower edge use separate blank patches. The four transitions carry equal weight.

Focus timing uses the first sustained stroke of the destination ring. The timelines also record main-loop focus and native attachment depth. The baseline is the old instant swap recorded with standard motion. Under Reduce Motion, both implementations measured zero travel, but GPUI showed the ring earlier in every replay. Rim highlights and text tint still differ. Linux repeated the settled dialog and action checks on X11 and Wayland at 1× and 2× in both appearances. Nested motion timing on Linux and Windows remains unverified.

### Interrupted nested sheets

What happens if you change your mind before the confirmation finishes sliding in? On this Mac, Escape let the sheet reach Cancel before returning to Review. When we pressed Space during dismissal, Review took focus briefly and the confirmation reopened with Cancel focused. SwiftUI and GPUI followed that order at both delays.

[Light replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sheet/nested/interruptions/light.mp4) · [Dark replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sheet/nested/interruptions/dark.mp4) · [Measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/sheet/nested/interruptions/results.json) · [Replay code](../reference/interaction/SheetReplay.swift) · [Verifier](../scripts/verify-nested-motion.py)

We posted the second key about 90 ms or 210 ms after the first in a key window on macOS 27.2.1 (26B131) at 2×. Those delays measure posting time. SwiftUI’s main loop could report a new focus target after the key was posted. The verifier checks both the focus sequence and the visible labels because each key pair ends on the same sheet it started on. A dropped pair could otherwise appear to pass.

Each 11-step run opened the parent once and the confirmation six times. Five child cancellations and a single Reset left Review focused. A final Escape closed the parent. Neither Places nor Layers ran. With standard motion the child travelled in both directions over a steady backdrop. With system Reduce Motion on, the first transition had already finished by the time the second key was posted. Both apps measured zero travel in that setting.

| Mean absolute difference from SwiftUI | Aqua | Dark Aqua |
| --- | ---: | ---: |
| Intermediate focus ring, before → after | 22.15 → 17.20 ms | 48.40 → 23.00 ms |
| Returning focus ring, before → after | 18.75 → 15.55 ms | 27.40 → 18.58 ms |
| Child position, before → after | 1.42 → 2.67 pt | 2.00 → 2.03 pt |
| Returning focus ring with Reduce Motion | 20.98 ms | 23.25 ms |

The [Rust transition](../crates/glassloom/src/sheet_motion.rs) keeps the settled frame for 20 ms before handing off a queued child key. Previously the child used the root sheet’s 45 ms hold after changing focus on Escape, and reopened as soon as dismissal finished on Space. Ordinary transitions and Reduce Motion skip the new hold. The timing is an estimate from these recordings.

The ring timings improved on average. Position error increased, especially in Aqua. A repeat GPUI run against the same SwiftUI captures measured 10.00 and 19.73 ms for the returning ring and 2.00 and 2.06 pt for position. The linked frames and clips use the first adjusted run. For each key pair we sample the latest presented frame every 10 ms for 800 ms, using the [same text and edge measurements](#nested-sheet-motion). The intermediate ring must appear with its sheet’s text visible. The returning ring must persist. Linux tests cover settled actions and focus. Interrupted animation timing still needs Linux and Windows measurements.

### Toolbar controls merging and separating

SwiftUI’s `GlassEffectContainer(spacing:)` lets nearby shapes share a material. We measured two plain buttons with circular Regular glass in a custom horizontal toolbar. Their layout gap ran from 48 pt down to contact and back. The first three rows used 44 pt tools on teal with container spacing of 0, 16 and 32 pt. A fourth row used 60 pt tools on plum to check the same geometry at another size. Both apps ran on the M2 Max at 2× in key windows on macOS 27.2.1 (26B131), with standard contrast, motion and transparency. [SwiftUI fixture](../reference/groups/GroupReference.swift) · [Apple’s GlassEffectContainer](https://developer.apple.com/documentation/swiftui/glasseffectcontainer) · [Apple’s custom glass examples](https://developer.apple.com/documentation/swiftui/applying-liquid-glass-to-custom-views)

The values below are **vertical bridge heights** halfway between the two 44 pt tools with 32 pt container spacing. For each row we projected the center-column RGB values onto the difference between the bare background and the interior face. Pixels above 45% of that local difference count toward the height. A 1–2 pt reading at the onset is sensitive to rim color and antialiasing.

| Layout gap | SwiftUI Aqua | GPUI Metal Aqua | SwiftUI Dark Aqua | GPUI Metal Dark Aqua |
| --- | ---: | ---: | ---: | ---: |
| 20 pt | 0 | 0 | 0 | 0 |
| 16 pt | 1 | 1 | 2 | 1 |
| 12 pt | 17 | 18 | 18 | 18 |
| 8 pt | 24 | 24 | 24 | 24 |
| 4 pt | 29 | 29 | 29 | 29 |
| Touching | 32 | 32 | 33 | 33 |

Across all four rows and both sweep directions, the largest discrepancy was 1 pt in Aqua and 2 pt in Dark Aqua. The 60 pt pair stayed within 1 pt in both. Silhouette intersection over union stayed at 97.6% or higher in Aqua and 96.8% or higher in Dark Aqua. Reversing the sweep reproduced the settled bridge heights. Clicking the left tool, bridge and right tool produced cumulative counts of (1, 0), (1, 0) and (1, 1) in both apps. [Aqua filmstrip](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/groups/light.png) · [Dark Aqua filmstrip](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/groups/dark.png) · [All gap and action measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/groups/results.json)

The renderer samples the window once for the pair and blends two rounded distance fields according to the distance and facing direction of their edges. The surface reads the backdrop painted before it, then GPUI draws both controls. Shifting stripes underneath by 8 pt left the white icons sharp. The mean change inside the two faces was 34.34/255 in SwiftUI and 34.70/255 in GPUI in Aqua. In Dark Aqua it was 36.44 and 31.36 respectively. Rim luminance and texture response still differ. The renderer currently copies the full drawable for a pair. These sweeps grade settled frames. The next test follows the same pair through a reversal. [Renderer](../shaders/glass.wgsl) · [Replay and scoring](../scripts/verify-groups.py)

On Linux ARM64 the same public toolbar rendered in X11/Openbox and Wayland/Sway on Mesa llvmpipe Vulkan. An external AT-SPI client pressed plus six times and minus six times. The centers moved from 52 to 76 pt apart and back. At both 1× and 2× the joined bridge measured 24 pt in light and 22 pt in dark. Opening the gap to 32 pt removed it. Returning to the initial gap reproduced the original toolbar pixels. Windows currently uses separate opaque members. [Linux light measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/groups/linux/light/results.json) · [Linux dark measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/groups/linux/dark/results.json)

### Toolbar motion and interruption

We gave the SwiftUI toolbar an explicit `.smooth(duration: 0.35)` animation. The two 44 pt Regular circles kept 32 pt of container spacing while the layout gap moved from 32 to 4 pt, back to 32 pt, then toward 4 pt again. The final approach reversed after a requested 140 ms. The recorded commands landed 142–149 ms apart across two runs in each appearance. This spring describes a choice an app can make for its layout. SwiftUI’s glass container supplies the changing outline. [Apple’s smooth spring](https://developer.apple.com/documentation/swiftui/animation/smooth) · [Native layout](../reference/groups/GroupReference.swift) · [Shared replay](../reference/groups/GroupMotion.swift)

ScreenCaptureKit recorded each app’s own window on the M2 Max at 2×, macOS 27.2.1 (26B131), with standard motion, contrast and transparency. We measured the gap between symbols after subtracting the button diameter. The same center-column measurement as the settled sweep supplied bridge height. A crossing is the first presented frame at or above 4 pt while joining or below 4 pt while separating. Times start at the command, including display latency. Each break after interruption uses the actual reversal command as its origin.

| Recorded event | SwiftUI Aqua | GPUI Aqua | SwiftUI Dark Aqua | GPUI Dark Aqua |
| --- | ---: | ---: | ---: | ---: |
| Bridge forms | 121.5 ms | 118.0 ms | 121.8 ms | 117.8 ms |
| Bridge breaks on full separation | 103.1 ms | 105.1 ms | 102.6 ms | 103.8 ms |
| Peak bridge during interrupted merge | 18 pt | 18 pt | 16 pt | 18 pt |
| Bridge breaks after reversal | 62.5 ms | 71.1 ms | 61.5 ms | 69.2 ms |

GPUI uses a critically damped spring with angular frequency 2π / 0.35 per second. Preserving the full incoming velocity took the first prototype to a 10.5 pt gap on interruption. Reversing from the last rendered gap brought the closest approach within 0.5 pt of SwiftUI across both runs. Each render uses one gap for the layout, hit areas and glass. The example follows macOS Reduce Motion and the Linux GPUI app’s motion flag. A Rust test checks immediate settling. The native recordings used standard motion. [Rust implementation](../crates/glassloom/src/pair_motion.rs) · [Aqua recording](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/group-motion/light.mp4) · [Dark Aqua recording](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/group-motion/dark.mp4)

We compared positions every 1/60 second, holding the last presented frame between samples. Each full transition spans 500 ms and the interrupted sequence spans 650 ms. The table and videos use the first run. The largest phase-average gap error was 0.48 pt on that run and 1.15 pt on the repeat. The bridge broke 7.7–22.8 ms later in GPUI after reversal. One sample differed by 11 pt in height as the bridge disappeared. Display cadence and command delivery contribute to these differences. The Linux AT-SPI replay checks the final positions after repeated activations on X11 and Wayland. Frame timing on Linux and hardware Vulkan remains open. [First run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/group-motion/results.json) · [Repeat](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/group-motion/repeat/results.json) · [Scoring and video export](../scripts/verify-group-motion.py)

### Refining interrupted motion

Six comparisons on the same M2 Max paired a SwiftUI recording with two GPUI runs. We alternated which GPUI version ran first between Aqua and Dark Aqua. A reversal now starts from the most recent layout position with a small velocity toward the new target. The remaining distance follows `(1 + 0.84t) exp(−t)` for a reversal, where `t` is elapsed seconds times 2π / 0.35. Full transitions keep the original coefficient of 1. The coefficient is an empirical fit for this fixture.

Mean absolute error in the time from reversal to bridge break fell from 15.8 to 9.7 ms. Four of six comparisons improved. The largest remaining timing error was 20.3 ms. Mean absolute gap error over the interrupted sequence fell from 0.75 to 0.65 pt. The verifier follows the downward crossing after the peak, including cases where the command arrived just before the first joined frame reached the screen. In a separate replay of the final example, the bridge broke 6.6 ms later in Aqua and 7.8 ms earlier in Dark Aqua. [Six trials](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/group-motion/retarget/trials.json) · [Final replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/group-motion/retarget/results.json) · [Aqua video](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/group-motion/retarget/light.mp4) · [Dark Aqua video](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/group-motion/retarget/dark.mp4)

With motion disabled in the two apps, SwiftUI used a nil animation and GPUI called `finish()`. Both showed only the four requested destinations of 4, 32, 4 and 32 pt after the initial 32 pt gap, with zero intermediate positions in either appearance. The system preference and SwiftUI’s Reduce Motion environment value were both off. [Local motion replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/group-motion/reduced-app/results.json) · [SwiftUI conditions](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/group-motion/reduced-app/light/swiftui/timeline.json)

We then enabled macOS Reduce Motion and ran `--system-reduced` with the app overrides off. SwiftUI read the environment and chose a nil animation. GPUI’s `GlassPairMotion` read the system preference during layout. On macOS 27.2.1 at 2×, both windows went directly from 32 pt to 4, 32, 4 and 32 pt in both appearances. All 196 complete frames showed an endpoint. SwiftUI presented the new positions 17.2–30.5 ms after each command and GPUI took 17.1–25.8 ms. This tests the fixture’s response to the setting at startup. A change during an in-flight merge remains untested. [System replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/group-motion/reduced-system/results.json) · [SwiftUI environment](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/group-motion/reduced-system/light/swiftui/timeline.json) · [GPUI timeline](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/group-motion/reduced-system/light/gpui/timeline.json)

#### Settling under repeated Web input

The [Web pressure controller](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/web-lift/settling/README.md) can continue an animation when a release is pending or a single velocity or displacement component exceeds the tolerance. Only the uncertain case requires the full norm. The button also omits exponential decay calculations when the velocity or grip coefficient is zero. Across 688 contacts at each of two rates, 106,668 layer readings agreed with the previous values and animation decisions.

The [browser comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/web-lift/settling/README.md#browser-cpu-time) timed 1,706,688 readings per sample. The revised loop took less time in 48 of 48 paired rounds. Median elapsed time fell 14.1% in Chromium, 10.6% in Firefox and 19.1% in WebKit. This includes controller setup and response calculations. A separate physical interaction test is needed for touch-to-display latency.

#### Spring position and velocity

On macOS 27.3.1 and both [27.3 simulators](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/README.md#shared-motion), a fifth response with 0.90 bounce brought each comparison to 2,480 position and velocity samples. The worst Rust differences were below 0.00000034 pt and 0.0000102 pt/s. Web stayed below 2.14 × 10⁻¹⁴ pt and 4.55 × 10⁻¹³ pt/s. A long hold must preserve the velocity inherited at release, even if a display frame is skipped. A second press during braking should start at the displayed height and incoming speed. These are separate tests from comparing the solver to SwiftUI.

The [0.3 spring timing study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/springs/README.md) measured one call returning position and velocity for each of those 2,480 inputs. In 12 paired rounds per runtime, the median SwiftUI update time divided by Rust sample time was 13.16 on macOS, 6.53 on the iPhone 18 Pro simulator and 7.25 on the iPad Pro M5 simulator. The Rust method took less time in all 36 pairs. All three ran on the same M2 Max with elevated load after the Xcode tests. Each simulator uses the host CPU. Repeat on an idle host and measure delivery of real frames separately before drawing conclusions about responsiveness.

[Two further sessions](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/springs/launch-order/README.md) reversed device order after compilation finished. All 2,480 numerical samples matched the previous capture on each target. Rust took less time than SwiftUI in 72 of 72 paired rounds. The median ratio of SwiftUI to Rust CPU time was 12.77 on Mac, 6.44 on the iPhone simulator and 6.57 on the iPad simulator. The host load remained high. These numbers describe one scalar spring calculation. Input processing, drawing and presentation require separate measurement.

On macOS 26.7.3 with Xcode 26.6, [SwiftUI Spring](../reference/interaction/SpringSamples.swift) supplied 1,984 samples per solver. Each of four responses (smooth, two levels of bounce and the desktop switch fit) started from four input states, including an impulse at the target. We sampled every 1/120 s through one second, then checked 93 ms, 147 ms and two seconds separately. No display or input device was involved.

| Maximum absolute difference from SwiftUI | Position (pt) | Velocity (pt/s) |
| --- | ---: | ---: |
| [Rust](../scripts/check-springs.rs), nanosecond timestamps | 1.29 × 10⁻⁷ | 6.52 × 10⁻⁶ |
| [Web](../scripts/check-springs.mjs), floating-point milliseconds | 2.14 × 10⁻¹⁴ | 1.71 × 10⁻¹³ |

These upper bounds round up. [Repeat the comparison](../scripts/check-springs) on each OS. A control can constrain speed at the end of its track, blend out a lift on release or suppress motion for accessibility. Check those behaviors in recordings before drawing conclusions about the visible response.

#### Web picker stretch and label alignment

On macOS 27.3.1, Chromium 161, Firefox 162 and WebKit 27.2 replayed 48 [SwiftUI drags](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/picker/travel/README.md) from iPhone 17 and iPad A16 simulators on iOS and iPadOS 27.3. The light and dark traces cover both directions at six speeds. The Web lens now starts widening when the finger moves, even after a long hold. Its center still follows the same spring.

| Absolute width error in points at virtual 60 and 120 Hz | Mean | p95 | Peak |
| --- | ---: | ---: | ---: |
| First 1,347 samples, before → after | 1.12 → 0.71 | 2.79 → 1.54 | 4.55 → 2.29 |
| Other 989 samples at 140, 270 and 420 pt/s | 1.19 → 0.69 | 3.34 → 1.79 | 6.38 → 2.79 |

The second set retained 1.34 pt mean center error. The largest difference came on the light iPhone drag from Far to Near at 420 pt/s. At sample 17 the reference repeated 160.58 pt while Web reached 150.05 pt. Both samples count. The trace alone cannot explain the repeat or measure presentation latency.

Across 60 WebGL 2 images with standard and reduced motion, adjusting the light track, font weights and painted baseline reduced mean absolute RGB error from 6.52 to 5.34 per channel on a 0–255 scale. The raised rim still looks lighter. Across 17,280 virtual ticks, quarter-pixel stretch took 1,458 width writes, up from 1,332 before this change and down from 1,548 with eighth-pixel stretch. All three used 5,628 spring exponentials.

The three-label picker now reuses live computed styles. Across 120 material samples, each browser made 5 style requests, down from 600. Changing typography, appearance and direction and reattaching the picker kept the total at 5. Geometry and events matched over 17,280 virtual ticks. To compare builds, run `node site/scripts/test-picker-motion-work.mjs <current-module> <module-built-from-26a25faf8>`. These counts measure calls to `getComputedStyle`. They do not measure presentation speed.

Under a scaled parent, the picker applied local lift and stretch distances directly to screen pixels. It now uses the same fractional scale calculation as the tab dock. On macOS 27.3.1 (26C91), compare the two package directories with `node site/scripts/test-picker-motion-work.mjs <current-module> <module-from-4a54d1ab1>`. Chromium 161, Firefox 162 and WebKit 27.2 passed all 48 half- and double-scale touch replays at virtual 60 and 120 Hz, including both text directions, reversals and cancellation. The raised face stayed within 0.08 CSS px of the lens. All 17,280 unscaled ticks matched the prior build.

On iOS and iPadOS 27.3, the WebGL 2 fixture below passed ten XCTest drags per simulator. In four scaled drags (½× and 1¼×), the largest difference in center or size across 229 lens frames was 0.038 CSS px on iPhone 17 and 0.035 on iPad A16, rounded up. With the middle radio hidden, all four drags stayed within 0.031 CSS px across 194 lens frames. The 60 WebGL frames against SwiftUI in standard and reduced motion had a maximum center error of 4.66 pt, a maximum width error of 1.34 pt and a mean RGB difference of 5.34 levels. Each drag committed exactly once and the settled picker stopped requesting frames. This measures submitted geometry. Physical touch, display timing and the lighter raised rim still need comparison.

To repeat with the [archived inputs](integration.md#recheck-the-archived-comparisons), use a disposable checkout with site dependencies installed. For a baseline, build `534bb07ae` separately. Use the current travel scripts with `--baseline` and the older checkout’s motion work test.

```sh
python3 scripts/restore-study.py 'evidence/verification/picker/travel/i*.json' \
  'evidence/verification/picker/travel/validation/i*.json' \
  evidence/verification/picker-parity/{iPhone,iPad}/ \
  evidence/interaction/apple-27/{iPhone,iPad}-{motion,results}.json
mkdir -p target
out=$(mktemp -d "$PWD/target/picker.XXXXXX")
export GLASSLOOM_WEB_PACKAGE="$out/web"
node ports/web/build.mjs "$GLASSLOOM_WEB_PACKAGE"
node site/scripts/test-picker-travel.mjs "$out"/web/glassloom-*
node site/scripts/test-picker-travel.mjs "$out"/web/glassloom-* --validation
node site/scripts/test-picker-parity.mjs "$out/frames"
python3 scripts/verify-picker-parity.py --web-only --web "$out/frames"
node site/scripts/test-picker-motion-work.mjs "$out"/web/glassloom-*
scripts/check-webkit-picker-travel "$out/web" "$out/webkit"
```

#### Spring travel in the Web dock

The dock now interpolates position and velocity together between spring samples. In Linux Chromium 161.0.8219.4, seeking a 128 CSS px move over one second reduced the worst difference from the analytical curve from 0.066 to 0.014 CSS px at 60 Hz and from 0.077 to 0.016 at 120 Hz, compared with `da1040b8`. From the repo root, pass the extracted Web package folder to `node site/scripts/measure-editor.mjs path/to/glassloom-web --spring` to repeat. Against the 18 recorded SwiftUI toolbar transitions on macOS 27.2.1, mean and worst errors still round to 1.31 and 5.91 pt. More accurate interpolation alone did not close the recorded gap. Seeking an animation does not measure display latency.

To separate timing from shape, the replay also tries offsets of 0–40 ms in 1 ms steps on the original six transitions, then applies one offset to the 12 repeat and retarget transitions. Both builds selected 21 ms. On those 12 recordings the new dock averaged 1.37 pt of error on the command clock and 0.32 pt after alignment. This diagnostic includes capture and frame scheduling effects. It cannot establish input latency. The controls apply no extra delay.

The [adaptive dock](../ports/web/editor-dock.mjs) uses the toolbar fixture’s 350 ms smooth spring for selection and return. Mouse and pen track directly. [Touch tracking](#touch-tab-selection) uses a separate spring. The dock and [desktop pair](../crates/glassloom/src/pair_motion.rs) carry forward the speed of successive steps, limiting it to keep the lens inside a nearer destination. Reversals use the measured return impulse above.

The [dock replay](../site/scripts/test-editor-consumer.mjs) interrupts a spring with a pen, catches the returning lens with a simulated touch and cancels again. On Debian 13 in Chromium 161, Firefox 162.0.1 and WebKit 27.2, twelve pointer moves in one frame triggered twelve dock bounds reads on [the previous build](https://github.com/cloakyard/glassloom/blob/024e9dba/ports/web/editor-dock.mjs) and at most one on the updated build. Release checks the current layout even within that frame. These counts measure calls to `getBoundingClientRect()` on the dock. Display latency and hardware input rates remain unmeasured.

In Chromium 160 on Linux, the mean absolute gap error fell from 4.97 pt with the previous CSS curve (`11fb26c9`) to 1.31 pt. The worst sample fell from 19.05 to 5.91 pt. The [replay](../site/scripts/measure-editor.mjs) maps the two tabs to a 32–4 pt gap and seeks the indicator at 60 Hz. It gives equal weight to each approach, separation and interrupted approach in the original, repeat and retarget SwiftUI recordings in both appearances. Each turn uses its recorded command time.

This compares the trajectory against an app-selected SwiftUI animation on macOS 27.2.1 at 2×. The recordings include display latency. Seeking the browser animation excludes it. Matching touch input and presentation timing on iOS 27 and iPadOS 27 still need device recordings.

With the Python measurement environment and the site’s Playwright Chromium installed, run from the repository root with a new output directory.

```sh
node ports/web/build.mjs target/web-spring
node site/scripts/measure-editor.mjs target/web-spring --spring
```

### Shared toolbar buttons

The public [GlassToolbarGroup](../crates/glassloom/src/toolbar_group.rs) computes the slot positions and the glass geometry from the same diameter and edge gap. The group owns one backdrop. Each button keeps its own circular hit area, action and accessibility peer.

![SwiftUI and GPUI toolbar buttons approach and merge as the gap decreases](https://raw.githubusercontent.com/cloakyard/glassloom/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/toolbar-group/pair/light.png)

The [pair](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/toolbar-group/pair/results.json) and [trio](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/toolbar-group/three/results.json) each ran 24 scenes per appearance against SwiftUI. The maximum bridge-height difference was 1 pt in light appearance and 2 pt in dark. The three pair probes and five trio probes matched SwiftUI’s action counters in both appearances. These checks include clicking the glass between actions.

The [Mac accessibility client](../reference/interaction/ToolbarAX.swift) focused and pressed eight buttons in the double-buffered example. It saw [all 56 adjacent distances](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/toolbar-group/ax.json) follow the requested gap from 0 to 48 pt. The Linux trio replay checked AT-SPI actions, button spacing and both joins on X11 and Wayland at 1× and 2× in [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/toolbar-group/linux/light/results.json) and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/toolbar-group/linux/dark/results.json) on llvmpipe. The eight-button accessibility test measures positions reported by the app. The optical comparison covers pairs and trios.

### Three-button toolbar

The Metal and WGSL shaders now use the two adjacent centers at each pixel of an equally spaced row. A row shares one backdrop copy. For the native comparison, SwiftUI placed minus, reset and plus in one glass container. Both fixtures reserved side margins to keep the macOS titlebar controls outside the measured 320 pt image. We sampled both joins across all four rows of the original gap sweep, including the larger 60 pt circles on plum.

At 32 pt container spacing, three 44 pt circles formed two 24 pt bridges at 8 pt gaps in both SwiftUI and Metal. The largest error across both joins and directions was 1 pt in Aqua and 2 pt in Dark Aqua. Minimum silhouette intersection over union measured 97.05% and 96.76% respectively. Clicking each button once and both bridge centers left the three counts at one apiece. The dark material’s response to shifted stripes averaged 31.00/255 in GPUI and 35.86/255 in SwiftUI. [Aqua comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/trio/light.png) · [Dark Aqua comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/trio/dark.png) · [Measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/trio/results.json)

In X11/Openbox and Wayland/Sway on Mesa software Vulkan, both bridges measured 24 pt in light and 22 pt in dark at 1× and 2×. AT-SPI presses changed both gaps, restored them with minus, widened them again and used the center reset action. The restored toolbar matched the starting pixels. A four-member WGSL check at 1.5× on Apple Metal covered all three joins and the separated state. Arbitrary placement and hardware Vulkan timing remain open. [Light Linux results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/trio/linux/light/results.json) · [Dark Linux results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/trio/linux/dark/results.json) · [Fractional-scale check](../scripts/check_wgsl.py)

### Vertical and mixed-size toolbars

The first sweep established the baseline for the [join curvature and shading study](#join-curvature-and-shading) below.

SwiftUI and GPUI each rendered four trios in rows and again in columns. The diameters were 44/44/44, 36/60/44, 60/36/52 and 52/40/64 pt. All used Regular glass, 32 pt container spacing and equal edge gaps from 48 pt to contact and back. We held each state for 360 ms before capture on the M2 Max at 2× in key windows on macOS 27.2.1. The Metal and WGSL implementations choose the adjacent circles along the layout axis and compute lighting in screen coordinates. The icons stay upright.

| Layout | Appearance | Worst bridge error | Minimum face overlap | Minimum outline overlap |
| --- | --- | ---: | ---: | ---: |
| Row | Aqua | 1 pt | 97.17% | 96.58% |
| Row | Dark Aqua | 1 pt | 97.41% | 96.00% |
| Column | Aqua | 1 pt | 97.00% | 96.33% |
| Column | Dark Aqua | 2 pt | 94.45% | 95.57% |

We measured each bridge across the midpoint of the **edge gap**. Unequal radii shift this point away from the midpoint between button centers. The 36/60/44 pt row at 8 pt gaps measured 25 and 26 pt in both apps and appearances. The column measured 24 and 26 pt in SwiftUI and 25 and 26 pt in Metal. Returning through the gap sequence reproduced every settled width. Each app registered one action per button and none in either bridge. These are settled measurements. The motion recordings above cover the horizontal pair.

The original teal gave little contrast between the dark face and the backdrop. For these layouts we used deeper teal in the first three lanes and kept the plum lane. The face mask still uses the 45% projection described above. On plum, SwiftUI's side shading approaches backdrop brightness before a dark rim. The vertical dark face fell below the earlier 95% overlap target. We report that score separately from an outline that also includes pixels differing from the backdrop by at least 15 levels in any channel, filling between the outer pixels of each cross-section. This never fills along the axis between buttons. Both overlaps are minimum intersection over union across lanes and frames. The bridge widths still use the face mask.

Metal’s joins look more angular near contact. In the dark column, shifting the stripes changed the sampled interior by 30.25/255 in GPUI and 34.57/255 in SwiftUI. The rim and backdrop response need further work. [Vertical Aqua](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/layouts/vertical/light.png) · [Vertical Dark Aqua](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/layouts/vertical/dark.png) · [Column measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/layouts/vertical/results.json) · [Row measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/layouts/mixed/results.json)

The Linux example kept its original teal background. X11/Openbox and Wayland/Sway on Mesa llvmpipe Vulkan passed both layouts at 1× and 2× in light and dark. AT-SPI actions moved the centers from 56 and 60 pt apart to 80 and 84 pt apart. Both bridges disappeared and both minus and reset restored the original toolbar pixels. A separate WGSL check exercised both orientations at 1.5×. Windows still uses opaque members. [Linux columns](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/layouts/vertical/linux) · [Linux rows](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/layouts/mixed/linux) · [Replay and masks](../scripts/verify-groups.py)

### Join curvature and shading

The earlier width measurement sampled the middle of each gap. It missed a visible corner. For two touching 44 pt circles in Aqua, the middle measured 32 pt in both apps. About 8 pt to the side, SwiftUI measured 36 pt and GPUI measured 39 pt. The new comparison follows both sides of the join. [Aqua close-up](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/contours/light.png) · [Dark Aqua close-up](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/contours/dark.png)

Metal and WGSL blend the two nearest signed distances. Previously the angle between their normals only scaled the depth of the blend. That left a sharp point where the two distances were equal. Now the same angle also shortens the range over which the two shapes blend. We retained the gradient in screen coordinates. On active Regular toolbars at standard contrast, we also adjusted the color falloff from the center to the side. On detailed backdrops the difference between the sharp and blurred samples controls the correction. This uses the existing texture reads. [Metal patch](../patches/gpui-0.2.2-glass-contour.patch) · [WGSL](../shaders/glass.wgsl)

We replayed the same four trios on M2 Max Metal at 2× against the saved macOS 27.2.1 SwiftUI references above. Each of the eight joins contributed 48 half-point cross-sections over a 24 pt strip at gaps of 0, 4, 8, 12, 16 and 20 pt. The table reports mean absolute error before and after the change. Width uses the face mask. Color is mean absolute RGB channel error out of 255.

| Layout | Appearance | Width (pt) | Side color | Center color | Striped backdrop |
| --- | --- | ---: | ---: | ---: | ---: |
| Row | Aqua | 1.671 → 0.122 | 5.58 → 1.10 | 4.06 → 1.61 | 8.70 → 7.76 |
| Row | Dark Aqua | 1.629 → 0.122 | 1.54 → 0.86 | 2.44 → 1.30 | 12.14 → 9.77 |
| Column | Aqua | 1.660 → 0.114 | 4.64 → 2.61 | 3.76 → 1.56 | 8.69 → 7.74 |
| Column | Dark Aqua | 1.531 → 0.146 | 1.85 → 1.69 | 2.15 → 1.28 | 12.32 → 9.95 |

At the 48 pt gap, the side samples cover horizontal sectors 2–8 pt in from the edge. Center samples exclude the icon and the outer 8 pt. Stripe scores compare the inner 65% of each radius across both stripe positions with the icons masked. The dark column’s minimum face overlap rose from 94.45% to 95.11%. The light column’s minimum outline overlap fell from 96.33% to 95.40%. The outer rim and the dark striped backdrop still differ visibly. These are calibration scores on the sampled colors, spacings and sizes. Other artwork and free placement need separate tests. [Full scores](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/contours/results.json) · [Scoring code](../scripts/verify-contours.py) · [Row captures](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/contours/mixed) · [Column captures](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/contours/vertical)

Offscreen WGSL sampled 1,152 cross-sections per appearance on the first two trios at 0, 8 and 16 pt. Both M2 Max Metal and Mesa llvmpipe Vulkan measured 0.135 pt mean width error in light and 0.148 pt in dark. Separate GPUI windows passed the 16 layout, scale, appearance and compositor combinations on Linux software Vulkan. The center reset and minus actions each restored the original toolbar pixels. Hardware Vulkan and Windows glass are still open. [Offscreen results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/contours/offscreen.txt) · [Linux rows](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/contours/mixed/linux) · [Linux columns](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/contours/vertical/linux)

### Uneven gaps and overlapping buttons

Can one side of a toolbar merge while the other stays separate? At 32 pt container spacing, an 8 pt gap formed a bridge while the 32 pt gap on the other side stayed clear. Swapping the gaps swapped the bridge. At −8 pt on both sides, all four trios merged into one surface each. This recording predates the [rim and highlight adjustment](#toolbar-rim-and-highlights).

We replayed [the same gap pairs](../reference/groups/gaps.csv) in SwiftUI and GPUI Metal on an M2 Max running macOS 27.2.1 (26B131). Both windows were key at 2× with standard contrast, motion and transparency. Each appearance and orientation covers 15 settled frames, including the separated controls. We measured 48 cross-sections across a 24 pt interval around each of two joins in four trios per frame. The mean absolute width difference across all 23,040 samples was 0.088 pt. The largest difference at a join midpoint was 1 pt.

| Layout | Aqua mean error | Dark Aqua mean error | Lowest face IoU | Lowest outline IoU |
| --- | --- | --- | --- | --- |
| [Row](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/gaps/horizontal/results.json) | 0.081 pt | 0.059 pt | 99.34% | 96.92% |
| [Column](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/gaps/vertical/results.json) | 0.099 pt | 0.112 pt | 95.04% | 96.88% |

The [pointer replay](../reference/groups/pointers.csv) used 36, 60 and 44 pt buttons with explicit circular hit areas. All 12 clicks and three drags produced the same action counts in both apps, orientations and appearances. The last painted circle won where two circles intersected. A transparent corner passed the press to the circle behind it. Empty glass between buttons triggered no action.

When Increase owned the press, releasing over Reset alone canceled it. Dragging back into Increase before release activated it once. Starting on Reset and releasing where Reset and Increase overlapped still activated Reset. The final counts were two decreases, five resets and four increases. These tests cover action delivery. The settled frames do not measure elastic deformation during the drag.

The [offscreen WGSL test](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/gaps/offscreen.txt) sampled five gap pairs and two trios on both axes. M2 Max Metal and Mesa llvmpipe Vulkan each measured 0.133 pt mean error in light and 0.084 pt in dark across 1,920 samples per appearance. In separate Linux windows, AT-SPI moved the middle button from gaps of −8 and 8 pt to 16 and −16 pt. Minus and Reset both restored the original pixels in all 16 combinations of layout, appearance, compositor and scale. Linux pointer routing and hardware Vulkan remain unverified.

[Row in Aqua](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/gaps/horizontal/light.png) · [Column in Dark Aqua](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/gaps/vertical/dark.png) · [Linux rows](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/gaps/horizontal/linux) · [Linux columns](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/gaps/vertical/linux)

#### Windows grouped toolbar input

The foreground Windows D3D11 replay used two 44 pt buttons at 32 pt container spacing, then three unequal circles (36, 60 and 44 pt) on each axis. Eighteen pair states and ten states per trio gave 38 captures per appearance at 96 DPI. The native reference used the same geometry and backdrop at 2× on macOS 27.2.1. Fresh SwiftUI runs reproduced all 120 original pair and unequal-gap frames pixel for pixel. [Windows environment](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/groups/windows/environment.json) · [SwiftUI input paths](../reference/groups/pointers.csv)

| Layout | Minimum face overlap, light / dark | Largest bridge-height difference, light / dark |
| --- | --- | --- |
| Two buttons | 98.57% / 98.50% | 1 / 2 pt |
| Horizontal trio | 99.38% / 99.59% | 1 / 1 pt |
| Vertical trio | 99.27% / 99.01% | 1 / 1 pt |

Overlap measures the intersection divided by the union of the visible face masks. The verifier compares all 18 pair states and the five states per trio that have the same gaps in SwiftUI. It locates the white glyphs independently to check the other positions. At an 8 pt gap the pair formed a 24 pt bridge in both appearances. Clicking its center left both buttons unchanged. The bridge disappeared on separation and returned to its original silhouette when the controls moved back. [Light measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/groups/windows/light/results.json) · [Dark measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/groups/windows/dark/results.json)

In both trio orientations, pressing inside the 8 pt overlap and releasing on the middle button canceled the action. Moving back into the front button before release activated Increase exactly once. Clicking the same overlap also activated Increase, and the middle button restored the starting gap. UI Automation exposed each action by name. These are settled geometry and dispatch measurements. Interrupted spring timing, press stretch, arbitrary noncircular members, spoken traversal and physical GPU scaling remain open.

### Toolbar rim and highlights

On the Mac, the exposed sides of SwiftUI’s Regular toolbar have a thin dark outline. The reflection across the top keeps the color of the surface. GPUI previously mixed in white and ended at the layout bounds. The [Metal patch](../patches/gpui-0.2.2-glass-rim.patch) and [WGSL shader](../shaders/glass.wgsl) now shade the uncovered area just outside the lens, brighten the face in its own hue and let the reflection fade faster around the sides. The clip stays fixed. Strength scales the change from zero at Clear to full at Regular and back to zero at Frosted. Inactive and increased-contrast rendering keep their existing treatment.

[Aqua comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/rim/light.png) · [Dark Aqua comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/rim/dark.png) · [Measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/rim/results.json)

We compared the previous and revised Metal captures to the same SwiftUI frames on an M2 Max at 2×, macOS 27.2.1 (26B131). Key windows used standard contrast, motion and transparency. The table gives the mean absolute RGB channel error out of 255, using the same embedded display profile for all three images. A 48 pt gap isolates all twelve circles on teal and plum. We measured from 1 pt outside to 2 pt inside their nominal boundaries, independent of pixel brightness. Across 85,824 pixels, error fell from **8.05 to 2.92**, a 64% reduction.

| Layout | Appearance | Outside 1 pt | Inside 2 pt | Combined rim |
| --- | --- | ---: | ---: | ---: |
| Row | Aqua | 11.74 → 2.55 | 7.85 → 3.37 | 9.22 → 3.08 |
| Row | Dark Aqua | 8.98 → 2.04 | 4.88 → 2.64 | 6.32 → 2.43 |
| Column | Aqua | 11.61 → 2.52 | 8.95 → 3.92 | 9.88 → 3.43 |
| Column | Dark Aqua | 9.18 → 2.17 | 5.46 → 3.06 | 6.77 → 2.75 |

For joined buttons, the [verifier](../scripts/verify-rim.py) samples only the two exposed outer semicircles. Across three partial overlaps, two axes and both appearances, mean error fell from 8.08 to 2.97. On shifted stripes the same samples include displacement error. The average fell only from 29.76 to 29.10 across 16 comparisons. Four dark cases regressed, most visibly the second stripe position in the equal-gap column (34.00 to 35.09). This led to the [moving content study](#refraction-under-moving-content).

We rechecked the joins independently. The minimum outline intersection over union across the equal-gap mixed-size sweeps rose from 95.40% to 97.76%. The dark column’s mean face width error rose from 0.146 to 0.252 pt. The face mask depends on shading even when geometry stays fixed. Both join midpoints stayed within 1 pt of SwiftUI in the mixed-size and overlap sweeps. [Join measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/rim/contours.json) · [Overlapping columns](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/rim/uneven-vertical/results.json)

For [offscreen WGSL](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/rim/offscreen.txt) we converted the native images to sRGB to match the render target. On Metal and Mesa llvmpipe Vulkan, inner and outer errors stayed below 4 levels in each appearance. The ordered scene also checks clipping and foreground paint at 1× and 1.5×. In [Linux rows](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/rim/mixed/linux) and [columns](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/rim/vertical/linux), all 16 combinations of compositor, appearance, axis and scale showed a darker pixel immediately outside the side and the original background beyond the margin. These are software Vulkan results.

### Refraction under moving content

The previous shader bent detail too far into small buttons. At 0.25 pt inside an exposed 44 pt circle in Aqua, the stripe moved 17.52 pt in SwiftUI and 35.52 pt in GPUI. The revised Metal capture measured 18.10 pt. In the 36, 60 and 44 pt row, SwiftUI displaced detail by about 16 pt at **both** ends. The smallest member predicted the bend more closely than the individual radii did.

For active Regular groups at standard contrast, the [Metal patch](../patches/gpui-0.2.2-glass-texture.patch) and [WGSL](../shaders/glass.wgsl) now use a common radius for refraction. Equal-size groups use the member radius. Mixed trios use half the smallest diameter. The bend is capped at 1.07 times that radius or the original 45 pt, whichever is smaller. It falls to zero over 0.48 radii. We spread the existing blur taps farther apart and gave the sharp displaced sample more weight on detailed backgrounds. The effect fades toward Clear and Frosted. These coefficients were fitted to the captured toolbars. They do not describe an Apple implementation.

The development [group edge profile](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/README.md#group-edge-control) adds two optional adjustments. One changes the ray near the edge, the other changes the mip level of the detail sample. The original formula remains the default. The new 1 pt study measures both starting phases of the earlier 2 pt sweep. Its measurements come from archived SwiftUI frames and software rendering on Linux.

#### Settled positions

We recorded the [same 33 positions](../reference/groups/texture.csv) in SwiftUI and both GPUI builds on macOS 27.2.1 (26B131), M2 Max Metal at 2×. For each axis and appearance, the first 16 frames move 16 pt orange and blue stripes in 2 pt increments through a 32 pt cycle. The [verifier](../scripts/verify-texture.py) measures the phase of red minus blue relative to an uncovered scanline. It follows the phase from the inside out to distinguish displacements greater than half a cycle. Each exposed end contributes 20 samples from 0.25 to 9.75 pt inside the glass. Across all 640 samples the mean absolute displacement error fell from **8.58 to 0.27 pt**. The outermost sample in some mixed-size groups still differs by about 2 pt.

We calibrated on horizontal 16 pt bands. The columns and narrower and wider bands test how well the change transfers. The 10 and 20 pt cases also overlap two buttons by 8 pt. Color scores are mean absolute channel differences out of 255 in the shared display profile. The face excludes icons and the outer 2 pt. The rim covers 1 pt outside and 2 pt inside the exposed semicircles. The last column compares successive changes in face color against the corresponding changes in SwiftUI.

| Pattern | Positions per run | Face | Rim | Frame-to-frame change |
| --- | ---: | ---: | ---: | ---: |
| 16 pt stripes | 16 | 15.57 → 5.15 | 26.96 → 8.37 | 10.28 → 2.22 |
| 10 pt stripes | 4 | 20.35 → 6.19 | 20.54 → 8.78 | 25.85 → 5.84 |
| 20 pt stripes | 4 | 13.37 → 5.45 | 25.94 → 9.96 | 17.95 → 3.98 |
| Eight colors | 8 | 14.45 → 9.24 | 24.96 → 11.07 | 13.91 → 5.60 |

The last capture repeats the first pattern. This exposed a 1 pt startup shift in the initial light row in both GPUI builds. We allowed 750 ms for the first layout and repeated both captures. Each accepted replay checks registration and the return to the initial image. Retesting the original two stripe positions reduced average rim error from 29.10 to 9.09 across 16 comparisons, including improvements in all four earlier dark regressions. [Aqua](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/refraction/texture/light.png) · [Dark Aqua](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/refraction/texture/dark.png) · [Rows](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/refraction/texture/results.json) · [Columns](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/refraction/texture-vertical/results.json) · [Original positions](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/refraction/legacy/results.json)

#### Continuous scroll and reversal

We moved the background 64 pt forward and back in 1 pt steps, requesting a change about every 16 ms. ScreenCaptureKit recorded the two fixed 44 pt buttons in each window. The [scroll verifier](../scripts/verify-scroll.py) reads the visible stripe position above the glass, distinguishes the two directions and pairs matching presentations. The half-speed videos preserve the timing of each app relative to its first command.

| First recording | SwiftUI positions | GPUI positions | SwiftUI median delay | GPUI median delay | Face error |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Aqua](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/refraction/scroll/light.mp4) | 128 | 128 | 16.2 ms | 17.3 ms | 5.96 |
| [Dark Aqua](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/refraction/scroll/dark.mp4) | 128 | 127 | 13.2 ms | 15.1 ms | 4.57 |

The first dark GPUI recording missed the second requested position. Both apps showed all 128 positions in both appearances on a second run. Comparing GPUI one position late increased the error to 8.82 in Aqua and 7.83 in Dark Aqua on the first run. This supports the match between the face and the moving background. Two runs cannot establish a stable frame rate or input latency. [First run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/refraction/scroll/results.json) · [Repeat](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/refraction/scroll-repeat/results.json)

The [offscreen stripe tests](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/refraction/offscreen.txt) converted the native captures to sRGB. Both M2 Max Metal and llvmpipe Vulkan measured under 5.7 levels of face error and 9.7 at the rim. Separate [Linux windows](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/refraction/linux) passed the layout and action checks on X11 and Wayland. Continuous Linux scrolling and hardware Vulkan remain open.

### Scrolling text, photographs and separate groups

A stripe can reveal how far light bends without revealing whether letters look too sharp. We used the same pair of 44 pt circles, 8 pt gap and 32 pt container spacing as the scrolling stripe test. In a key 2× window on macOS 27.2.1 (26B131), SwiftUI and GPUI moved [one photograph](../THIRD_PARTY.md) and the same [rasterized page](../reference/groups/Typeset.swift) up 64 pt and back in 1 pt steps. The page isolates filtering from differences between text engines. This is a small calibration set, with the earlier stripes and the independent group layout used as checks.

The [Metal patch](../patches/gpui-0.2.2-glass-content.patch) and [WGSL](../shaders/glass.wgsl) soften fine detail on near-neutral light and dark backgrounds. On saturated backgrounds, the shader estimates how much hue varies across its existing nine blur samples. Where the samples agree, dark glass picks up more of the surrounding color and light glass retains more local detail. No additional texture reads were added. These fits apply to active Regular groups at standard contrast. The effect tapers off toward Clear and Frosted. The cost of the extra arithmetic still needs measurement.

The [verifier](../scripts/verify-content.py) identifies each position by correlating uncovered columns against all 65 source crops. It separates the two directions, checks the symbols and return frame, and scores only steps seen in SwiftUI and both GPUI builds. The face spans radii 6–20 pt. The rim covers the outer semicircles from 2 pt inside to 1 pt outside. Change compares consecutive matched steps. All errors are mean absolute RGB channel differences out of 255 in the recorded display space. The original GPUI baseline used the renderer at `91ff332`.

| Scene and half-speed recording | Matched steps | Face | Rim | Change |
| --- | ---: | ---: | ---: | ---: |
| [Text, Aqua](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/content/text/light.mp4) | 127 | 5.98 → 2.87 | 8.80 → 8.39 | 2.64 → 2.50 |
| [Text, Dark Aqua](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/content/text/dark.mp4) | 123 | 16.82 → 3.86 | 12.68 → 8.45 | 6.03 → 3.44 |
| [Photo, Aqua](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/content/photo/light.mp4) | 126 | 10.01 → 6.83 | 10.89 → 9.92 | 3.42 → 2.86 |
| [Photo, Dark Aqua](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/content/photo/dark.mp4) | 128 | 13.93 → 8.24 | 13.08 → 9.42 | 3.97 → 3.20 |

GPUI showed 128 of 128 commands in three recordings and missed command 34 on dark text. SwiftUI missed one light text position, three dark text positions and two light photo positions. Comparing the current SwiftUI image with the preceding GPUI position increased face error in all four runs. The [text](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/content/text/results.json) and [photo](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/content/photo/results.json) reports retain the misses and command-to-capture delays. The video plays each recording on its own timeline relative to its first command.

We discarded replays that lost focus. In a second complete [text](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/content/text/repeat.json) and [photo](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/content/photo/repeat.json) run, GPUI missed only command 29 on the light photo. All four mean face errors stayed within 0.05 of the first run. The [second layer sweep](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/content/layers/repeat.json) reproduced the four rim correlations. These short recordings cannot establish a sustained frame rate.

We repeated a light row that lost focus. On the accepted [row](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/content/stripes-horizontal.json) and [column](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/content/stripes-vertical.json) sweeps, the 16 and 20 pt stripe scores held steady against the prior refraction study. The 10 pt stripes and eight-color pattern were less consistent. Face error rose by up to 0.64 and change error by up to 0.95. Compare the `after` fields with the [prior rows](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/refraction/texture/results.json) and [prior columns](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/refraction/texture-vertical/results.json). Both reports retain the same pre-refraction `before` baseline.

#### Independent groups

Two separate pairs sit 72 pt apart horizontally and 16 pt apart vertically. We swapped their paint order over two positions of the coffee photo. A green square drawn last remained sharp. Subtracting the two orders isolates the rim where it crosses the other pair. The correlation between GPUI and SwiftUI rim changes ranged from 0.796 to 0.915 across the four conditions. Reversing the expected order increased the rim error in each case.

The [interior scores](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/content/layers/results.json) tell a different story. One [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/content/layers/light.png) order regressed from 5.04 to 5.46. On the shifted [dark photo](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/content/layers/dark.png), overlap error fell from 17.23 to 13.29 with the right pair in front and from 19.74 to 14.82 with the left pair in front. In four of eight comparisons, the reversed image was closer in interior color. The crossing rim establishes paint order. Interior color alone cannot establish how SwiftUI samples a layer beneath another.

The [offscreen checks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/content/offscreen.txt) compare five positions per scene in sRGB on M2 Max Metal and Mesa llvmpipe Vulkan. Text face error stayed below 4.3 and photo face error below 9.2. These samples cover the portable shader. Continuous Linux scrolling and hardware Vulkan still need testing.

The [Layers workbench](integration.md#compare-overlapping-toolbars) uses the [field photographs](../reference/groups/field.csv) for the same two paint orders. The [Linux comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/README.md#overlapping-toolbars) tests the edge controls separately. In light mode the filter alone increased the mean error in the difference between paint orders from 10.130 to 10.434 channel levels. In dark mode it reduced that error from 7.547 to 7.309. The moving gap checks use paused positions and do not establish the native animation curve.

The [paired layer sweep](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/README.md#paired-layer-sweep) also checks the first 6 pt below the isolated right group. Across the nine original positions in each appearance, SwiftUI darkened this band more than Glassloom on either backend. This is a difference from each renderer’s own bare control. The [native capture sequence](../reference/groups/layer-sweep.csv) adds matching raster text, negative gaps and return positions for a follow-up on a 2× Mac.

The [group shadow study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/README.md#group-shadow) separates the outer arcs from the first point of edge coverage. On the same photos, the shadow-only profile reduced mean absolute error in the change from the bare backdrop from 0.427 to 0.128 out of 255 in both appearances. Isolated faces were unchanged. The two paint orders expose a tradeoff. The next group samples the earlier shadow, and overlap error rose slightly in both appearances. The [Metal replay](#reflections-on-grouped-controls) confirmed the tradeoff in dark mode. The [moving Metal sweep](#both-paint-orders-in-motion) checks for bleed into the second toolbar. Keep the shadow opt-in pending a live SwiftUI comparison.

### Live type and layered glass

The original dark overlap lost color where a second surface sampled the first. The [Metal](../patches/gpui-0.2.2-glass-shadows.patch) and [WGSL](../shaders/glass.wgsl) change uses the existing nine samples to restore some surrounding color in dark, moderately saturated regions. The adjustment fades out on flat fills, very saturated areas, neutral pages and boundaries between strongly different hues. It applies to active Regular groups at standard contrast, including single pairs. It adds no new texture reads. It does not detect another toolbar or inspect the content type.

We used only the coffee scene to choose the coefficients. In the original [48 pt shift](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/field/coffee-shift.png), mean absolute error inside the overlap dropped from 13.29 to 7.16 with the right pair on top and from 14.82 to 6.88 with the left pair on top. The unshifted dark scores held at 4.12 and 5.03. On the [scrolling photo](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/field/photo-scroll.json) the dark face error fell from 8.24 to 7.40. [Both orders](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/field/coffee-shift.json) · [Previous recording](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/content/photo/results.json)

#### Two photographs held out of the fit

The [new sweep](../reference/groups/field.csv) uses the same key 2× Mac windows and accessibility settings as the earlier reference. Every scene runs at 0, 32 and 64 pt, with a bare background, each pair alone and both orders. The original shifted 48 pt case above is separate. We discarded a pilot where image DPI changed the coffee scale and the launch JPEG's embedded profile changed the colors. We now use the bitmap dimensions, one source pixel per device pixel, and [sRGB photo fixtures](../THIRD_PARTY.md). Every measured bare photo matched between apps. Comparisons use mean absolute channel differences out of 255 in the shared display profile. The earlier renderer is from `1e4921f`.

| Background | Light overlap | Dark overlap before → after | Dark single pair before → after |
| --- | ---: | ---: | ---: |
| Coffee, calibration | 6.00 | 5.83 → 5.37 | 7.29 → 6.75 |
| Cat, held out | 6.20 | 4.79 → 4.72 | 4.87 → 4.74 |
| Launch, held out | 13.62 | 11.84 → 11.23 | 5.12 → 4.69 |
| Live Menlo text | 9.56 | 7.04 → 7.04 | 3.83 → 3.83 |

Across the two held-out photographs, dark overlap error fell from 8.32 to 7.97. On the launch photo at 64 pt it rose by 0.02. The launch tower remains visible through the overlap where SwiftUI diffuses it. Light scores stayed unchanged. Reversing the pair order produced rim changes correlated with SwiftUI by at least 0.83 across the 24 combinations. The green square painted last remained unchanged. [Aqua](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/field/light.png) · [Dark Aqua](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/field/dark.png) · [All positions](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/field/results.json)

The [offscreen test](../scripts/check_wgsl.py) draws each pair separately, adds its symbols and builds the next backdrop from that result. The [M2 Max Metal and Mesa llvmpipe Vulkan runs](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/field/offscreen.txt) measured rim correlations above 0.81 for every photo and appearance. The shader tests use sRGB and a CPU round trip between passes. They do not measure window performance or hardware Vulkan.

#### Scroll live text in both directions

SwiftUI and GPUI each lay out [ten lines](../reference/groups/live.txt) in 14 pt Menlo on a 20 pt line height. The [verifier](../scripts/verify-content.py) follows the exposed glyphs separately in each app. The exposed text itself differs by 6.48 in light and 5.60 in dark. The glass score includes those font-rendering differences. Keep the rasterized page in the previous study as the optical control.

| Recording | Matched commands | Face error | Error using the previous GPUI position |
| --- | ---: | ---: | ---: |
| [Aqua](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/live-text/light.mp4) | 128 of 128 | 3.20 | 5.51 |
| [Dark Aqua](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/live-text/dark.mp4) | 125 of 128 | 3.81 | 7.08 |

GPUI missed dark command 11 and SwiftUI missed 60 and 107. On the repeat, GPUI presented all commands and SwiftUI missed light command 17. In both runs the exposed page returned to its starting pixels. In Aqua the SwiftUI face changed by 4.34 and 4.52 between first and last frame. Across all matched positions on the outbound and return legs, the corresponding means were 1.09 and 1.17. GPUI repeated its original pixels in both appearances, as did SwiftUI in Dark Aqua. The next experiment separates elapsed time from capture method. [First run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/live-text/results.json) · [Repeat](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/live-text/repeat/results.json)

#### What changes when scrolling stops?

We recorded the same key window two ways on macOS 27.2.1 (26B131), M2 Max, 2×, standard contrast. During an active ScreenCaptureKit stream, the [shared driver](../reference/groups/GroupMotion.swift) also asked `SCScreenshotManager` for an independent still at each of [15 stops](../reference/groups/settle.csv). The stops include a 2.2 second idle interval, jumps of 16 and 64 pt and two full scrolls in 1 pt steps. The verifier matches exposed glyphs, excludes the foreground symbols and compares each still with the last complete stream frame before the request. An idle stream can reuse a frame. Each report includes frame indices and actual hold durations.

Both runs gave the same Aqua result. The SwiftUI stream and still already differed by 3.06 out of 255 at rest. The first 16 pt jump and return changed the streamed face by 4.34 relative to its initial frame. The stills returned exactly. At that point the two methods differed by 7.40. The longer jump and both subsequent scrolls returned to those same values. Matched positions on the continuous trips had zero mean face difference between directions, with 60–64 positions paired per trip across the runs. In Dark Aqua, and in GPUI under both appearances, the two capture methods agreed at every stop.

These observations do not establish a time constant or which capture best represents the display. We kept the renderer independent of elapsed time. A separate display capture and another Mac would help identify the source of the difference. [First run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/settle/results.json) · [Repeat](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/settle/repeat/results.json)

### Fine lines through two layers

A pale line on blue stayed vivid through overlapping SwiftUI buttons in Aqua and became much fainter in Dark Aqua. A dark line on sand showed the opposite tendency. In the [paired study](../reference/groups/lines.csv) the line is 1, 2, 4 or 8 pt wide. Each width has a bare background, each pair alone and both paint orders. Each scene also has an identical control without the line. The bare pixels matched between apps, including the later green square. These are active Regular groups at 2× under the same conditions as the scroll test.

For each renderer we subtract the no-line control from the corresponding RGB image. We compare these signed differences at the same pixels in the lens intersection, excluding symbols and the green square. The score captures both the strength and spread of the line. The single-pair measurement uses the same region. Values are mean absolute channel errors out of 255, averaged equally over widths and backgrounds, relative to SwiftUI. The previous build was `4abf678`.

| Appearance | Single pair | Two layers | Two layers outside the original line | Two layers, total color error |
| --- | ---: | ---: | ---: | ---: |
| [Aqua](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/lines/light.png) | 7.96 → 5.49 | 10.75 → 5.71 | 10.78 → 5.71 | 11.95 → 6.77 |
| [Dark Aqua](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/lines/dark.png) | 9.22 → 5.46 | 10.28 → 6.01 | 10.39 → 6.25 | 11.76 → 6.96 |

The [Metal patch](../patches/gpui-0.2.2-glass-lines.patch) and [WGSL](../shaders/glass.wgsl) compare local brightness and color with the wider sample. They adjust how strongly isolated detail contributes to Regular glass, with opposite signs for the two appearances. The correction fades on neutral paper and mixed hues and adds no texture reads. It also affects single groups. The 1 and 4 pt dark lines on sand under two layers in Dark Aqua regressed by 0.23 and 0.92. [Scores by width](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/lines/results.json)

We used the existing photos to evaluate candidate settings, so they are regression checks for this change. Average overlap error on the launch image fell from 13.62 to 12.22 in Aqua and 11.23 to 10.22 in Dark Aqua. The cat and live text changed by less than 0.01. The coffee photo regressed from 6.00 to 6.58 in Aqua and improved from 5.36 to 4.93 in Dark Aqua. On the stripe sweeps, mean displacement error stayed between 0.25 and 0.29 pt. Relative to the earlier content study, light 10 pt stripe face error rose by up to 0.04. [Photos and live type](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/lines/photos/results.json) · [Rows](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/lines/stripes-horizontal.json) · [Columns](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/lines/stripes-vertical.json)

The [offscreen WGSL checks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/lines/offscreen.txt) scored 5.76 and 6.13 on Apple Metal, and 5.80 and 6.13 on Mesa llvmpipe Vulkan. These use both paint orders and the same display profile and mask as the Mac line test. Hardware Vulkan, Windows and a second Mac remain open.

### Reduce Motion

On the [27.3 simulators](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/README.md#shared-motion), Reduce Motion kept the switch and slider caps white during touch travel. The button stayed 118 pt wide on both devices. The reduced picker and slider recordings sample the first movement and release boundaries, so the exact hold timing remains open.

The earlier 26.2 simulator reported Reduce Motion through UIKit before each replay. With it enabled, the button measured 118 pt throughout. The picker kept its 75.3 pt resting highlight on press. During the drag it faded the selection, leaving no clear traveling rim to grade in the two sampled moving states. The slider still enlarged from 35 to 56 pt on press and returned to 35.3 pt on release. GPUI's thumb accepts a host-supplied motion preference and skips velocity-driven stretch at reduced motion. The 460 pt/s saturation speed and 120 ms decay window are implementation choices. These five samples constrain the visible widths but do not uniquely determine the timing curve. The probe reads the live macOS preference. The [Mac toolbar replay](#refining-interrupted-motion) covers reduced motion for a pair of buttons. Desktop slider and picker captures with that preference enabled and physical touch tests remain open. [Reduced-motion replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/ios/reduced/gestures.mp4) · [UIKit conditions](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/ios/reduced/conditions.json)

### Liquid Glass behavior coverage

| Property | Evidence in this project | Further comparison |
| --- | --- | --- |
| Lensing, diffusion, edges and material strength | Live backdrop, shifted survey lines, tonal steps, Clear, Regular and the project’s composed Frosted preset. Regular pairs track photos, rasterized text and live type | Independent display capture in light mode, other surface sizes, GPUs and scales |
| Press illumination and elasticity | [Corner presses and drags](#button-corners-and-drag-tracking) match SwiftUI across five desktop button sizes. The darkest outline stayed fixed. The segmented picker previews a drag and its reversal at a fixed width. The GPUI thumb enlarges, stretches horizontally during movement and settles when held | Touch selection in GPUI, pointer-local illumination, continuous motion and release trajectories |
| Disabled text and rims | [Paired captures](#disabled-labels-and-button-rims) cover five sizes and four solid backgrounds in both appearances. X11 and Wayland agree at each scale | [Photographs and lines](#button-refraction-over-photographs-and-lines) cover three distinct positions and the return. [Continuous scrolling](#continuous-scrolling-behind-a-button) covers three calibration photos. The [contrast comparison](#contrast-across-a-button-and-redraw-timing) passed on Astronaut. [Local input replays](#drag-and-wheel-events-behind-a-button) passed on Brick. [Moving stripes](#moving-grayscale-stripes-and-display-cadence) still miss the label, interior and motion limits |
| Button focus | [Click and Space](#button-focus-after-a-click) and [removal and restoration](#disabling-and-removing-a-focused-button) cover pointer, keyboard, rings and action delivery. GPUI blocks Space on disabled buttons | [Several removals](#focus-after-removing-several-buttons) cover wraparound, explicit host focus and an empty grid. Linux still reports disabled controls as enabled |
| Switch travel and release | [Paired desktop recordings](#desktop-glass-switch) cover midpoint preview, reversal, release, overshoot and settling. Mac and Linux accessibility actions changed the value | [Rapid turns and Reduce Motion](#switch-reversals-and-reduce-motion) exposed different Mac and iPhone behavior. [First press on Linux](#first-switch-press-on-linux) still depends on startup timing. Check physical touch and late turns across displays |
| Sheet focus and dismissal | [Mac comparison](#desktop-confirmation-sheet) covers standard and Regular glass sheets. Linux verifies accessible controls and keyboard traversal | [Mac motion](#sheet-motion-and-focus) covers entry, exit and Reduce Motion. [Interrupted presentation](#interrupted-sheet-presentation) covers early keys and one surviving tab stop. [Nested sheets](#nested-review-and-confirmation) cover two levels and two surviving buttons. [Nested motion](#nested-sheet-motion) covers four transitions on Mac. [Interrupted confirmations](#interrupted-nested-sheets) cover two delays on Mac. [Focus recovery](#focus-after-multiple-removals) covers two missing controls with two survivors |
| Menu selection and dismissal | [Mac comparison](#desktop-glass-menu) covers keyboard, pointer, disabled rows, drag cancellation and focus retention. Linux also checks [three-level menus](#nested-menu-commands), trigger drags and command focus | Native opening motion, physical trigger-origin drag, submenus and disabled announcement on Linux |
| Materialization, merging and morphing | Rows and columns share a backdrop. Mixed-size trios support unequal gaps and partial overlaps. Timed pair recordings cover a full merge, separation and mid-merge reversal. Separate groups reverse their paint order | Color inside overlapping groups, animated identities and menu or popover transitions |
| Light, shadow, vibrancy and tint | Dark Aqua, standard contrast and increased contrast were measured on static specimens | Adaptive foreground over moving content, tinted controls, content-sensitive shadows, directional highlights and device motion where applicable |
| Placement and hierarchy | Paint-order and clipping fixtures keep foreground content sharp | Concentric geometry, scroll-edge legibility and transitions between toolbar, sidebar, sheet and content |
| Accessibility and input | Native Reduce Motion touch replay, GPUI slider input, macOS contrast and focus transitions, external accessibility focus and press on the desktop glass button | VoiceOver navigation and announcements, Reduce Transparency, desktop motion captures and platform-specific keyboard and touch behavior |

Apple's design sessions describe how light, shadows, motion and size depend on the control and its surroundings. Use each platform's system component as its reference when advancing an item in this table. [Meet Liquid Glass](https://developer.apple.com/videos/play/wwdc2025/219/) · [Adopting Liquid Glass](https://developer.apple.com/documentation/technologyoverviews/adopting-liquid-glass) · [SwiftUI custom views and morphing](https://developer.apple.com/documentation/SwiftUI/Applying-Liquid-Glass-to-custom-views) · [UIKit control behavior](https://developer.apple.com/videos/play/wwdc2025/284/)

## Framework plan and decision gates

1. **Introduce one ordered backdrop operation in current GPUI.** Give it a source region, a clip, device scale and a group identity. Split painting into regions of paint order, including the opaque-quad prepass. A later opaque widget must never appear in an earlier capture. Capture the padded union of a group's lenses once, reuse its textures across frames, and handle partial clipping, scroll, overlap, resize and device loss. Keep native desktop wallpaper sampling optional.
2. **Check Linux and Windows against the same fixture.** For 0.3 use the Ubuntu ARM64 guest with Mesa lavapipe and the Windows 11 ARM64 guest with D3D11. Capture the stripe positions against the native SwiftUI baseline at 1×, 1.5× and 2×. Require correct ordering, sharp foreground text and clean recovery after a resize before building the widget library.
3. **Define the public Rust controls around a shared material.** Start with a button and a toolbar group, then a draggable switch, slider and segmented selection. Give each control keyboard focus, an accessible role/value/action, a cancellation path and a disabled state. Use an opaque high-contrast treatment for reduced transparency and a stationary transition for reduced motion. For the 0.3 port, use upstream’s AccessKit integration. [GPUI 0.3 element accessibility](https://github.com/zed-industries/gpui/blob/v0.3.0/crates/gpui/src/elements/div.rs)
4. **Keep SwiftUI as the visual reference for every component change.** Add matched size and radius fixtures, light and dark appearances, active and inactive windows, text, photos and scrolling high-contrast edges. Capture press, drag, release, merge and separation at matched timestamps. Check the rim, center frost, tint, shadow and foreground separately. Record the OS build, scale, appearance and accessibility settings with each baseline. Re-capture when macOS changes.
5. **Decide on framework release after integrated measurements.** Profile one, eight and 24 visible controls with shared and independent groups on integrated GPUs. Measure warm GPU time, full-frame p95, missed refresh deadlines and idle redraws at 1080p and 4K. A proposed initial target is 60 Hz within 16.7 ms end to end, and 120 Hz within 8.3 ms on hardware that supports it. These are acceptance targets. The present benchmark covers one capsule on one Mac.

The repository now includes an experimental `GlassSurface` backed by the tested renderer. The [0.3 renderer checks](roadmap.md#release-milestones) cover Metal, Linux Vulkan and Windows D3D11. Physical Linux and Windows GPU measurements are follow-ups. The guest results apply only to the recorded adapters.

## The Settings window

A native SwiftUI `Settings` scene and `SettingsLink` share four preferences with two library windows. The Rust example uses one `GlassSettingsWindow` and one preferences entity. A keyboard shortcut opens Settings, and two more shortcut presses leave the same window in front. The replay enters “atlas”, turns off previews, chooses Large and drags the glass strength from 50% through 75% while held to 100% on release. Closing Settings returns to the requesting library. A second library inherits the edits and starts with its own unfiltered list. [SwiftUI reference](../reference/interaction/LibraryReference.swift) · [Rust example](../crates/glassloom/examples/library/settings.rs)

Each of the 12 configurations has 13 window captures with independent text readback. The Mac runs used macOS 27.2.1 (26B131), 2×, standard contrast and Keyboard Navigation off. X11 and Wayland ran at 1× and 2× on llvmpipe. SwiftUI and every Glassloom configuration showed four places after close, four after typing P and one after explicitly invoking Find and typing P. In the first Glassloom replay, typing immediately after close filtered the list. Returning focus to the library fixed it. On Mac the first link is clicked and the second receives AXPress. On Linux both links receive AT-SPI click. The final Mac replay received a successful AXPress response in each appearance after window creation moved to a separate foreground task. [Mac results and earlier measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-settings/results.json) · [Linux light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-settings/linux/light/results.json) · [Linux dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-settings/linux/dark/results.json)

The native window measures 440 × 250 pt. The Metal example went from 440 × 343 pt to 440 × 251 pt. The dominant body pixels match in light (255, 255, 255) and dark (37, 36, 36). Window contents, slider painting and focus still differ. SwiftUI keeps the text field’s focus ring during the drag. Glassloom outlines the slider. Mac accessibility reports the Glassloom field as part of the window, while Linux exposes an entry. SwiftUI reused the same native window ID after close. Glassloom creates a new window and restores the preferences from app state. Pane navigation, screen-reader speech, frame-by-frame drag deformation and return, and storage across app launches remain open.

On the Windows Server 2022 desktop at 96 DPI, a light 440 × 218 client area held the four Settings controls. An independent text readback of all 13 screenshots matched the SwiftUI preference summaries. The captured slider read 50%, 75% under the pointer, then 100% on release. The second library inherited the four edits and opened an unfiltered list. Find narrowed four places to one after closing Settings. Windows opened a new Settings handle after close, while SwiftUI reused its window identifier. This run covers pointer activation and keyboard routing. Windows dark appearance, drag recoil and screen-reader focus still need comparisons. [Windows screenshots and readback](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-settings/windows/light)

Reproduce with `./scripts/compare-library --settings` on Mac and `GLASS_APPEARANCE=light ./scripts/compare-linux --library --settings` on Linux, repeating with `dark`. The replay checks the frontmost window at capture time. The verifier checks window identity, shared preferences, visible search counts and the intermediate drag value. The archived image readbacks carry the PNG hashes. [Integration](integration.md#share-a-settings-window)

### Keyboard focus when returning to a library window

On a prepared Linux desktop, run the two Library studies directly from the checkout. Each run starts isolated X11 and Wayland sessions at 1× and 2×. The first checks four preference edits and window reuse. The second checks the filtered places and the AT-SPI focus role before and after each close. Set `ATSPI_PYTHON` to a Python interpreter with PyGObject, AT-SPI and Pillow if these are separate from your grading environment.

```sh
for theme in light dark; do
    GLASS_APPEARANCE="$theme" scripts/compare-studio-linux --library-settings
    GLASS_APPEARANCE="$theme" scripts/compare-studio-linux --library-settings-return
done
```

To reuse a build, pass the directory containing `library` and `fixture_pointer` after the option. The live check uses the accessibility tree. The archived checks also verify the text read from each screenshot and its hash.

On macOS 27.2.1 with Keyboard Navigation off, the first window showed Pine for `p` and the second showed Lake, Lagoon and Larch for `la`. Opening Settings from the second window and pressing ⌘W returned to its three results. Typing `z` did nothing until the next Find command. After filtering the second window to Lake, another ⌘W returned to Pine in the first window. A bare `z` left Pine visible. [SwiftUI and Glassloom observations](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-settings-return/results.json)

The earlier Glassloom example ignored ⌘W outside Settings. Adding the library close shortcut alone exposed a second difference. The first window still accepted typing into its previous search, reducing Pine to zero results. Opening a sibling now moves focus off an active search field and preserves a focused list. In the separate list replay, SwiftUI restored its Sidebar outline to Pine. Linux restored the tree item. Mac GPUI kept the selection but reported window focus through Accessibility. Both apps matched at eight checkpoints in each appearance. The verifier checks window identities, counts and accessibility focus on return, then reads the result names from the captured pixels. SwiftUI reported a text field during editing. Mac GPUI reported its window even while editing. VoiceOver announcements and other keyboard settings remain open. [Replay](../scripts/compare-library) · [Verifier](../scripts/verify-library-settings-return.py)

On software Vulkan the same eight checkpoints passed on X11 and Wayland at 1× and 2× in light and dark. AT-SPI reported an entry while editing and a frame after both closes. Screen text confirmed Lake in the refocused second window and Pine in the first. The first X11 screenshot after filtering could be black. The replay retains that image separately and checks the settled capture. These results cover keyboard routing on llvmpipe. Hardware rendering, fractional scale and presentation timing remain open. [Light receipts](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-settings-return/linux/light/results.json) · [Dark receipts](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-settings-return/linux/dark/results.json)

Windows Server 2022 passed all eight checkpoints at 96 DPI. Ctrl+W returned to the expected library after both closes. UI Automation reported the Place Library window on each return and the Find places editor after Ctrl+F. When the Places list held focus before opening its sibling, UI Automation reported the Places tree again after closing that sibling. Independent screen text matched the SwiftUI result sets. The separate Narrator probe started, found zero wave output devices and returned no usable spoken phrases for Find places or Places. [Windows observations](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-settings-return/windows/light/results.json) · [Narrator receipt](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-settings-return/windows/narrator-search-list.json) · [Desktop run](https://github.com/cloakyard/glassloom/actions/runs/48493173554)

### Orca speech in the Place Library

After filtering with “p”, Tab now announces “Places tree” and Down announces “Pine” on X11 and Wayland. The [SwiftUI reference](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library/light/swiftui/observations.json) exposed a Sidebar outline and the selected Pine row. VoiceOver speech remains open. The [earlier X11 capture](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-speech/linux/x11-1/list.flac) announced only “tree”. The Linux AccessKit tree now takes its name from the single nonblank section title, just as the Windows tree does. Lists with multiple sections retain the headings for each section.

The Linux window replay passed all 13 states in light and dark at 1× and 2× on both backends. [AT-SPI focus](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-speech/named/navigation.json) moved from the search field to Places, then Pine, and returned to Pine after closing the second window. This run used Mesa software Vulkan on Debian 13 x86-64. It checked the accessible state and window captures without a new Vision text readback.

The separate light-mode Orca 48.1 replay records the focused role and name, the reader’s speech requests and PulseAudio monitor output for each keyboard action. A passing checkpoint requires matching focus, the expected words and at least 50 ms of active audio. A missing key echo and an interrupted reader each fail the replay, even if the other steps pass.

| Client and reader display | Results at both scales | Recordings at 1× |
| --- | --- | --- |
| X11 | All six checkpoints passed, including “Library Settings frame” and “Profile entry Home selected”. [1×](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-speech/named/x11-1/results.json) · [2×](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-speech/named/x11-2/results.json) | [Places](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-speech/named/x11-1/list.flac) · [Settings](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-speech/named/x11-1/settings.flac) |
| Native Wayland with Orca on Xwayland | The filter key lacked echo. At Settings, Orca exited with SIGSEGV during modifier registration while the app stayed open. The audio captured the Place Library frame. [1×](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-speech/named/wayland-1/results.json) · [2×](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-speech/named/wayland-2/results.json) | [Places](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-speech/named/wayland-1/list.flac) · [Interrupted Settings](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-speech/named/wayland-1/settings.flac) |
| Native Wayland with Orca on a separate Xvfb display | Orca stayed alive, announced Settings and the selected Home value, and AT-SPI reported focus on Profile. The filter key still lacked echo. [1×](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-speech/named/isolated-wayland-1/results.json) · [2×](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-speech/named/isolated-wayland-2/results.json) | [Places](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-speech/named/isolated-wayland-1/list.flac) · [Settings](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-speech/named/isolated-wayland-1/settings.flac) |

To reproduce the original input method, run `scripts/compare-linux --library --orca wayland --wtype` on a disposable desktop. For the separate display control, run `scripts/compare-linux --library --orca wayland --isolated-keymap`. Only Orca gets a separate X display for keyboard mapping. The app and wtype stay on Sway and share the accessibility bus with the reader. The control isolates a difference in the test environment. The [original Wayland interruption](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-speech/linux/wayland-1/results.json) remains reproducible with shared Xwayland. Regrade the saved reports with `python3 -m unittest discover -s scripts -p test_library_speech.py`.

#### Wayland keyboard mapping and echo

We repeated the speech test on Debian 13 with Orca 48.1, Sway 1.10.1 and software Vulkan. Glassloom and a small GTK 3 control each opened a second window titled Library Settings. Both used native Wayland while Orca read the shared Xwayland keyboard map. We checked which modifier symbols the reader could see after each action. Each row combines 1× and 2×. [Recordings and reproduction steps](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-speech/keymap/README.md) · [Results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-speech/keymap/summary.json)

| Application and Settings action | Keyboard | Filter key echoed | Settings announced with Profile and Home |
| --- | --- | ---: | ---: |
| Glassloom, shortcut and accessible button | One temporary wtype device per gesture | 0 / 4 | 0 / 4 |
| Glassloom, shortcut and accessible button | One persistent US keyboard | 0 / 4 | 4 / 4 |
| GTK, shortcut | Temporary devices | 2 / 2 | 0 / 2 |
| GTK, shortcut | Persistent keyboard | 2 / 2 | 2 / 2 |
| Glassloom on X11, shortcut | Xvfb with xdotool | 2 / 2 | 2 / 2 |

At startup the reader’s display exposed Insert, keypad Insert, Caps Lock and left Control. All four disappeared from its keymap after the first wtype gesture. At Settings, Orca exited with SIGSEGV in all six temporary-device runs. Both applications stayed open with Profile focused. The button reproduced the interruption without a Ctrl-comma event. With a [persistent keyboard](../ports/linux/examples/fixture_keyboard.rs), all four symbols remained available and the reader announced Settings in all six runs. This isolates the failure to the tested input setup. It does not establish which change to the map or device lifetime caused it.

Key echo varied by toolkit. For GTK on Wayland and Glassloom on X11, Orca processed a key press, spoke “p” and classified the insertion as typing. In all eight Glassloom runs on Wayland, Orca saw the text insertion, classified its cause as unknown and made no speech request during that step. Find later announced the selected query. The fixture keeps the missing echo open. Compare AT-SPI key delivery in ordinary fields on a physical desktop and check that secure and composed input stay protected before changing the input path.

#### Orca key delivery and focus after Settings

What lets Orca distinguish a typed letter from a text change? We compared the same Glassloom binary with a persistent keyboard on Sway. We varied the app’s connection and whether the reader process could see `WAYLAND_DISPLAY`. In every Sway run Orca still used XWayland for its modifier map. The [probe](../ports/linux/orca_delivery.py) checked the focused surface with Sway and the window owner on X11. During the synthetic “p” step it recorded AT-SPI message names and their order without message bodies.

| App | Reader setup | Orca recognized typing and spoke “p” |
| --- | --- | ---: |
| Glassloom on native Wayland | Wayland visible | 0 / 2 |
| Glassloom on XWayland | Wayland visible | 0 / 2 |
| Glassloom on native Wayland | X11 only | 0 / 2 |
| Glassloom on XWayland | X11 only | 2 / 2 |
| GTK on native Wayland | Wayland visible | 2 / 2 |
| Glassloom on X11 | Default device | 2 / 2 |
| Glassloom on X11 | Legacy device | 0 / 2 |

All fourteen runs reported `TextChanged`. In GTK, `NotifyListenersSync` and the registry’s `NotifyEvent` came before the text change. Glassloom reported only the text change on all tested backends. In the separate Xvfb comparison, changing only Orca’s `ATSPI_USE_LEGACY_DEVICE` setting to `1` removed the echo. The default X11 reader recognized a printable key without any notification from the app. The tested reader needs that key context to classify the edit as typing. Switching just the application to XWayland did not restore it.

All twelve Glassloom runs announced the Profile field with Home selected. Ctrl-W returned focus to the Place Library frame and Ctrl-F announced the selected query in Find places. The GTK control ends at Settings. We graded the original key echo, selection and return separately. [Recordings and offline player](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-speech/delivery/README.md) · [Results at both scales](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-speech/delivery/summary.json)

These observations cover headless Sway and Xvfb with Orca 48.1 and AT-SPI 2.56.2. The [library example](../crates/glassloom/examples/library.rs) can opt into X11 through GPUI’s windowing modes. The default app and reader settings are unchanged. Check a physical Wayland session with compositor support for assistive keyboard access next. Include secure input, composition, paste and disabled key echo before considering any change to the toolkit input path.

#### Linux accessibility cache and disabled controls

The Linux development build moved from `accesskit_unix` 0.22.1 to 0.24.2. The [control comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/atspi/README.md) covered 480 observations across two appearances, two scales, X11 and Wayland. The earlier adapter exposed all 144 disabled observations as enabled. The new adapter cleared both `ENABLED` and `SENSITIVE` each time and removed the click action. All 336 enabled observations had both flags and a click action.

During the original 2× XWayland replay the library emitted 31 additions and five removals with flattened arguments. Two clients reported 72 signature warnings. A probe scoped to the library’s bus name now requires one structured argument per signal. Across six new sessions, all 114 additions and 30 removals passed. No signature warnings remained. Orca still missed the typed letter in both native Wayland sessions. All six announced Settings, returned to the library and read the selected query. [Signals, speech and focus](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/atspi/speech.json)

The [early frames](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/atspi/README.md#early-frames) show that a control can report its new state before its pixels change. The settled checks use the original action once, retain the first sample and grade the later frame separately. Initial display timing remains open.

### Assistive editing in Settings

With two Place Library windows already open, an external client changed Profile to Atlas, turned off Show previews, selected Large and set Glass strength. SwiftUI accepted these changes through macOS Accessibility. Glassloom accepted them through Windows UI Automation. The captured summaries agreed at 50%, 75%, 80% and 100%. Closing and reopening Settings preserved all four edits. The second library still showed four places, and the original search for “p” still showed only Pine. [SwiftUI frames and accessibility values](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-settings-access/light/swiftui) · [Windows frames and automation values](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-settings-access/windows/light)

Windows exposed a toggle button, three radio buttons in a named selection group, and a writable slider with a zero-to-one range. Left moved focus from Large to Medium while the group still reported Large as selected. Space committed Medium. Right moved the focused slider from 75% to 80%. The native replay reached Medium by pressing the segment through accessibility and reached 80% with the slider’s increment action.

Keyboard traversal exposed a bug that direct accessibility actions had missed. Starting at Profile, Tab jumped straight to Glass strength and back to Profile. Both the switch and the picker were missing from the Windows tab order. After the fix, four Tabs from Profile reached Show previews, the selected Large segment, Glass strength and Profile. The selected size and all four preferences stayed unchanged. On the reference Mac, with Keyboard Navigation off, all four presses kept focus on the profile field. [Windows tab order before the fix](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-settings-access/windows/before-tab-order.json)

The accessible switch measured 54 × 24 on both systems, in Mac points and Windows device-independent pixels. The slider measured 408 × 16 on SwiftUI and 408 × 26 on Windows. In the recorded light appearance, UI Automation and the screenshots agreed about each preference. Narrator speech, dark appearance and higher Windows display scales still need their own runs. [Control bounds and focus by state](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-settings-access/windows/light/results.json)

Reproduce the native baseline with `./scripts/compare-settings-access` on a Mac. The Windows workflow runs `python ports/windows/library.py --settings-access target/debug/examples/library.exe target/windows-study/settings-access` on its interactive desktop. A separate Mac reads the screenshots and compares them with the control values and SwiftUI baseline. The archive includes 21 shared states plus the Windows frame with Medium focused and Large selected. Regrade the archive with `python3 scripts/verify-library-settings-access.py --check-recorded`.
