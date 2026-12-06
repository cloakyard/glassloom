## Where the project stands

Applications can use the experimental surface on macOS Metal and on the separately pinned Linux wgpu port. It supports an adjustable Clear–Regular–Frosted scale and an explicit opaque treatment. The target is consistent optics, interaction and accessibility on macOS, Linux and Windows. Native SwiftUI on a recorded macOS build is the comparison for each milestone.

| Phase | Work | Evidence required to advance |
| --- | --- | --- |
| 0 · Feasibility — complete for the baseline | Render one live surface, isolate refraction, compare both materials with SwiftUI and AppKit. | Eighteen matched macOS captures, six material comparisons against SwiftUI, two line-position tests and timings for one capsule. |
| 1 · Developer preview — available | Share the calibrated Rust surface, a consuming example, integration instructions, contributor skill and an Astro showcase of the genuine captures. | Clean checkout builds, example consumes the same GPUI, and the extracted API reproduces the native comparison scores. |
| 2 · Renderer portability — in progress | The first ordered Linux wgpu surface runs in Wayland and X11 windows. Next, exercise hardware Vulkan and surface recovery, measure the cost of larger shared groups, and integrate Windows D3D11. | Correct clip and paint order across overlap, scroll and resize. Recovery after resource loss. Verify a live app on Linux Wayland and X11 and on Windows D3D11. Compare fixtures at 1×, 1.5× and 2× where supported. |
| 3 · Controls and system behavior — in progress | SwiftUI button, picker and slider fixtures run on Mac and iPhone simulator. GPUI’s slider thumb follows the Mac drag response. The desktop glass button has measured press, cancellation, keyboard and accessibility behavior on macOS. The GPUI segmented picker now matches the sampled Mac drag, reversal, release and keyboard selection. Its radio group has live macOS, X11 and Wayland checks. Rows, columns and mixed-size circle trios share one backdrop on Metal and Linux wgpu. Both joins matched SwiftUI within 2 pt in the settled Mac sweeps. In six comparisons, mean absolute timing error after a reversal fell from 15.8 to 9.7 ms. Both apps skipped travel with animation disabled locally. Next, refine side shading and the curve of the joins, test uneven gaps and measure system Reduce Motion. Switches, menus, sheets and spring settling follow. | Match equivalent SwiftUI controls at rest, press, release, drag, cancellation and group merge. Verify keyboard, focus restoration, accessibility tree, system motion and transparency preferences on each OS. |
| 4 · Public release — planned | Stabilize the API and dependency distribution. Publish the supported configurations with reproducible visual and performance results. | One, eight and 24 controls at 1080p and 4K. Measure p95 end-to-end frame time, idle redraws and missed refreshes. Target 16.7 ms at 60 Hz and 8.3 ms at 120 Hz on supported hardware. |

## The parity test

For every optical or control change, pair the GPUI sample with a native SwiftUI implementation at matching size, shape, foreground and backdrop. Record the OS build, scale, key-window state, appearance, contrast and transparency settings. Keep an independent scene out of the material fit. Compare both renderers before updating a baseline, and retain the previous evidence in Git.

- **Optics.** Grade the material interior and outer 2 pt rim separately. Track the displaced orange line in logical points. Include uniform colors and gradients as well as text, photos and moving content. Capture macOS 27 system-slider positions under a controlled test profile to measure how the OS preference affects each SwiftUI style. On the active Clear tonal steps, the standard-contrast rim error is 31.10/255. With Increase Contrast enabled the calibrated Metal rim scores 16.10/255.
- **Ordering.** Moving the backdrop must change the glass while foreground text remains sharp. Add clips, overlapping groups, fractional scale and a later opaque sibling to the ordering tests.
- **Motion.** Sample matched timestamps for lift, delay, spring settling and group merging. Repeat in Reduce Motion. Record interactive input sequences so another backend can replay them.
- **Accessibility.** Exercise keyboard and assistive technology, active and inactive windows, dark appearance, Increase Contrast and Reduce Transparency. Check both the semantic tree and the resulting image.
- **Performance.** Compare the same scene with glass on and off. Separate GPU command buffer timing from end-to-end frame latency. Record device, adapter, driver, resolution and sample counts.

Use the [behavior coverage table](research.md#liquid-glass-behavior-coverage) to track optics, motion, system controls and accessibility separately.

## Platform evidence

| Platform | Verified | Next measurement |
| --- | --- | --- |
| macOS | M2 Max, Metal, GPUI 0.2.2. Clear, Regular and composed Frosted references, in key windows, inactive windows and background apps. Verified 21 strength stops in each state in Aqua and Dark Aqua at 2×. The Metal material follows Increase Contrast across 21 strengths in key and inactive windows. Idle windows picked up the real preference in both directions. | Measure Reduce Transparency against SwiftUI and repeat the contrast and rim checks on another GPU and OS build. Measure larger groups, overlapping controls and animation timing. |
| Linux | Wayland and X11 GPUI windows rendered the same 18 states in light and dark at 1× and 2× on Mesa llvmpipe Vulkan, including an idle-window theme round trip. A second client took and returned keyboard focus for all three presets. Paint order, clipping, overlapping lenses, backdrop motion, fine strength adjustment and resize were checked. | Connect desktop contrast preferences and measure on hardware Vulkan, including fractional desktop scaling, suspend/resume or device loss, scroll and grouped-surface cost. |
| Windows | The shader translated to shader-model-5 HLSL in the study. The crate selects an opaque fallback for Windows. | Build for the GPUI D3D11 shader target and inspect a running Windows app on hardware. |
