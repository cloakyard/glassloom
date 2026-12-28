# Stepper on four platforms

On December 28, 2026, we regraded the stored desktop captures, input logs and accessibility observations. The representative case is the [SwiftUI Quantity stepper](../../../reference/interaction/StepperReference.swift), a 20 × 24 pt vertical pair of arrows on teal. Its range runs from 0 to 20 by twos. The [Web control](#web) uses a horizontal pair of symbols, measured against the [iPhone and iPad fixture](mobile/README.md).

## Appearance and input

The [grader](../../../scripts/verify-stepper-parity.py) compares eight shared values directly with the native sequence on each desktop. Pressing Up changes 10 to 12 before release. Releasing adds no second change. Down returns to 10. A hold reaches 20, attempts beyond either limit stay blocked and restoration returns to 10. The exit tests begin at different values. Each host retains the initial change and stops repeating outside.

| Platform | Evidence and observations |
| --- | --- |
| macOS 27.2.1 and 27.3.1, 2× | [Earlier appearance](../../interaction/stepper/results.json) and [smaller chevrons](../../interaction/apple-27/ordered-input/controls/stepper/results.json) each matched SwiftUI values and callback counts at 14 checkpoints in light and dark. Worst face error was 2.402 and 1.895 RGB levels out of 255 respectively. First repeat differed by at most 12 ms and the median later interval by at most 4 ms. |
| Linux, X11 and Wayland at 1× and 2× | [Light](../../interaction/stepper/linux/light/results.json) and [dark](../../interaction/stepper/linux/dark/results.json) archives contain 112 AT-SPI value observations across eight runs. The scripted mouse held to the limit and moved outside. Each restored image includes the keyboard focus change. Mesa 25.0.7 llvmpipe used software Vulkan. |
| Windows, 96 DPI | [Light](../../interaction/stepper/windows/light/results.json) and [dark](../../interaction/stepper/windows/dark/results.json) cover 28 UI Automation readings with scripted pointer and keyboard input. The upper half dimmed at maximum and the lower at minimum. The other half changed by less than one mean level. Restored faces matched the initial state within two mean levels. |

The [portable profile](../../../crates/glassloom/src/stepper.rs) retains SwiftUI 27.2.1’s larger symbols. At half local contrast the original native chevrons measured 11.5 × 6.5 pt. Across all 20 Linux and Windows arrows the centers agreed within 0.5 pt per axis and dimensions within 1 pt. This comparison uses local contrast because backdrop colors differ. The newer Mac symbol is 9 × 5.5 pt. Absolute RGB agreement across desktop GPUs and adopting the smaller portable symbol remain separate questions.

## Focus and accessibility

The Mac AX client operated Quantity and its two arrow children, confirming names, roles, limits, hit frames and value changes. In the [hidden Metal window](../../macos/inspection/stepper/README.md), all four focus transfers cleared the pressed state. Five live repeat traces covered Down Arrow, Escape, blur, deactivation and cancellation. The repeat stopped on interruption. The inspector used injected events and simulated activation.

[Moving the arrows](../stepper-relocation/README.md) during a press cancelled the highlight and any repeat on Mac. The [Linux resize test](../stepper-linux-move/README.md) also stopped repeat when the control moved. Reusing arrow geometry preserved all 238 Mac and 28 Linux frame pairs.

[Disabling an active hold](../stepper-disable/README.md) on macOS 27.3.1 produced a difference. Both implementations exposed a disabled value of 12 to the external client before repeat. SwiftUI then continued to 20. Glassloom stopped at 12. The window kept accessibility focus throughout. Re-enabling accepted a new decrement once in both appearances.

Linux exposed a focused spin button and Windows an editable vertical spinner. Both tested snapping, Up, Down, Home and End. [Linked controls](../../interaction/ranges/) additionally checked focus moving to the slider when the stepper became disabled, rejection of blocked edits and keyboard recovery. These cover 72 X11 observations at four scales and 66 Windows observations across two appearances. A [Windows 11 ARM64 UTM replay](../../windows/arm64/README.md#native-controls) adds 33 UI Automation observations, 17 injected touch states and 13 pen states across the linked controls. Windows scale messages simulate changes on a 96 DPI desktop.

The standalone Windows captures do not identify the OS build. The standalone Linux logs identify Mesa and the compositor protocol. Neither standalone portable archive measures precise repeat intervals. Repeat with keyboard focus already on the Mac stepper. Spoken feedback and physical high-DPI timing remain open.

## Web

The [browser replay](../../../site/scripts/test-stepper-parity.mjs) mounted the shipped module with a labelled number input and two named buttons. It used macOS 27.3.1 with Chromium, Firefox and WebKit at 390 × 844 CSS pixels and 2×, with simulated taps, mouse presses and keyboard input. The SwiftUI references used iOS and iPadOS 27.3 simulators. One CSS pixel is compared with one point after adjusting each image for display scale.

| Resting face | Before | After | iPad |
| --- | --- | --- | --- |
| Light | ![Before](web/chromium/light/before.png) | ![After](web/chromium/light/rest.png) | ![SwiftUI](mobile/iPad-light.png) |
| Dark | ![Before](web/chromium/dark/before.png) | ![After](web/chromium/dark/rest.png) | ![SwiftUI](mobile/iPad-dark.png) |

All six browser captures measure 93 × 32 with a 24 px divider, up from 14 px. The plus grew from 10.5 to 13 px high. At half local contrast the two symbol centers and divider center were within 0.5 pt of each native reference per axis, and sizes within 1 pt. On white and black the sampled face colors matched and the center divider differed by at most two RGB levels per channel. Each button retains a 47 × 44 CSS pixel target.

The standard symbols use rounded strokes. For both symbols we compared fixed 17 × 17 pt crops at 2× with the iPad image, without registration or color correction. Mean absolute RGB error across the six pairs of crops fell from 30.36 to 11.51 levels out of 255. The [grader](../../../scripts/verify-web-stepper.py) checks the rounded minus tip and looks for gaps or doubled ink in the disabled plus. Each browser also replaced both labels, restored them and removed the controller. Chromium checked its native text fallback under emulated forced colors.

Each of the [Chromium](web/chromium/light/trace.json), [Firefox](web/firefox/light/trace.json) and [WebKit](web/webkit/light/trace.json) traces has 15 checkpoints per appearance. Increment and decrement matched the native 10 → 12 → 10 sequence. Space and Return changed the field once each. Holding reached 20 by twos without an extra release edit. Both limits rejected further activation. Disabling mid-hold stopped repeats and the next tap after re-enabling worked.

The [keyboard ring](web/webkit/dark/focus.png) disappears on [mouse press](web/webkit/dark/down.png) and returns at the [upper limit](web/webkit/dark/limit.png) with only the symbol dimmed. We compare total contrast above the face with the enabled ring, allowing 2% for rasterization. The [Web repeat study](../../interaction/apple-27/stepper/README.md#web-replay) covers timing. Device touch, spoken feedback, other fonts and backdrops remain unverified.

In a separate [Chromium touch replay](web/handoff.json), nine input sequences ran inside a scrolling container. Fast, slow and late vertical moves produced no edits. Crossing to the other button redirected both repeat ticks. Reversing after two ticks gave 1 → 2 → 1 → 0 → −1 → −2. Cancellation and a second contact both left the field at zero. See [the simulator comparison](../../interaction/apple-27/handoff/README.md) for gesture handoff limits.

## Packaged Web control

Two builds of `glassloom-22a8ab0343c0ae09` produced the same preview ZIP with SHA-256 `ea69c1ba4f7793b09b5e04e3818d36ccf2fb38dfe6cd066d9147112a64ed92be`. All 84 manifest entries passed. Replaying the extracted module produced identical stepper screenshots, traces and all 24 [picker traces](../picker/after.json). On Apple M2 Max, [Chromium](package/chromium-validation.json) and [WebKit](package/webkit-validation.json) passed 1,000 recovery checks each across WebGPU and WebGL 2. These results cover restoration, surface order, scale and fallback. They do not measure latency or mobile device behavior.

## Repeat

From the repository root with the Python measurement dependencies installed, run the following commands.

```sh
python3 scripts/verify-stepper-parity.py
python3 scripts/verify-web-stepper.py
python3 -m unittest discover -s scripts -p test_stepper.py
node site/scripts/check-apple-gpu.mjs evidence/verification/stepper/package --validation-only
node site/scripts/replay-stepper-input.mjs --check-recorded evidence/verification/stepper/web/handoff.json
```

To capture new browser observations, install the site dependencies and Playwright browsers. Run on macOS to compare with the original browser environment.

```sh
node site/scripts/test-stepper-parity.mjs target/stepper-web
python3 scripts/verify-web-stepper.py --web-dir target/stepper-web
node site/scripts/replay-stepper-input.mjs
```
