# Web picker focus, interruption and disabled labels

On December 28, 2026, we compared the [previous package](before.json) (`glassloom-d47075c66f395a34`) with the [new package](after.json) (`glassloom-f18bd4cb0992eea8`). Headless Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1 ran on macOS 27.3.1 (26C91). Playwright delivered mouse and keyboard input in a 390 × 844 CSS px viewport at 2×. Each browser tested the segmented strip and dock with ordinary and reduced motion in both light LTR and dark RTL. That gives 24 traces per build. The corrected source replay produced the same traces as the new package.

## Results

| Observation | Previous | Current |
| --- | ---: | ---: |
| Unintended changes when Far became unavailable before Enter or Space | 48 / 48 | 0 / 48 |
| Directly focused Far activated once on Enter | 0 / 24 | 24 / 24 |
| Focus stayed on the editor chosen by the host’s blur handler | 16 / 24 | 24 / 24 |
| A disabled radio still held focus when the entire picker was disabled | 16 / 24 | 0 / 24 |
| Stationary dock requested a repaint when Mid became unavailable | 0 / 12 | 12 / 12 |
| Disabled Mid label opacity in CSS, strip and dock | 1.00 and 0.60 | 0.45 and 0.45 |
| Disabled Mid alpha in the raised lens artwork | 1.00 | 0.45 |

The first check starts with Near selected but disabled. Mid is the Tab stop. An arrow previews Far, then the host sets `aria-disabled` on Far. The previously shipped control interpreted Enter or Space as a request for Mid. The revised control checks the actual radio receiving the key. It keeps Near selected and returns focus to Mid without sending a change. In Chromium, disabling a preview also triggered a blur handler while changing the tab stops. The picker now respects the host’s focus transfer. Firefox and WebKit needed explicit blur when every option became disabled.

The [ink check](../../../site/scripts/test-picker-interruptions.mjs) samples the actual canvas label draws before GPU composition. With ordinary motion all 12 grips drew the dimmed label. A dock paints both ordinary and accent variants, giving 18 samples across the two styles. The stationary dock repainted once after the change and reused the new texture on the next sample in all 12 dock cases. Reduced motion omits the raised face. This measures the source artwork and CSS, excluding final display luminance.

## Selection and cancellation

All 24 revised traces kept the committed value during an arrow preview, skipped the disabled middle option, restored focus on Escape and committed Far once on a new arrow and Space. No pointer release after Escape or over a disabled segment changed the value. All 24 fresh drags crossed Mid and selected Far once.

The [SwiftUI comparison](../../../docs/research.md#desktop-segmented-picker) establishes the separation between focus, pointer tracking and committed selection. The [additional Mac replay](../../../reference/interaction/PickerReplay.swift) disables Mid through the public segmented control mounted by SwiftUI. On macOS 27.3.1, the late release after a posted Escape changed the native selection. Web keeps its documented explicit cancellation behavior. The direct focus, blur redirect and changing availability tests exercise Web host integration. Physical touch, spoken announcements, other picker styles and matching native animation timing remain open.

## Packaged replay

Two builds of `glassloom-f18bd4cb0992eea8` produced the same ZIP with SHA-256 `ee3022799631fa7cca7323e29b3c169d6068b4b38d085e5002323c2913d7cd61`. All 84 manifest entries passed. The extracted picker produced the same 24 traces as the source. On the M2 Max, [Chromium](package/chromium-validation.json) and [WebKit](package/webkit-validation.json) passed 2,000 WebGPU and WebGL 2 recovery checks. Regrade them with `node site/scripts/check-apple-gpu.mjs evidence/verification/picker/package --validation-only`. These observations concern recovery. The [timing measurements](../hardware/README.md) refer to an earlier ZIP.

The [later Web build](../stepper/README.md#packaged-web-control) includes the Stepper changes. It reproduced the same 24 picker traces.

## Repeat

Run from the repository root after installing the site’s dependencies and Playwright browsers. The optional argument is the versioned module directory of an unpacked Web build.

```sh
node site/scripts/test-picker-interruptions.mjs > target/picker-traces.json
node site/scripts/test-picker-interruptions.mjs /path/to/glassloom-web/glassloom-f18bd4cb0992eea8
```

Each focus sample contains the active element ID, three tab indices, selected index and list of change callbacks. Pointer samples keep the final two fields. An empty ink array means no new label draw occurred on that sample.
