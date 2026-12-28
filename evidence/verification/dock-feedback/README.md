# Tab feedback during a host update

A host can redraw the same view many times while a finger is down. The Web dock now preserves the gesture when an observed attribute keeps its value. If the destination actually becomes unavailable, lifting must leave the previous selection in place, even if the app re-enables the target in the same task.

The [replay](../../../site/scripts/test-dock-feedback.mjs) mounted the public tab dock in Chromium, WebKit and Firefox on macOS 27.3.1. Each engine ran at 390 and 820 CSS pixels wide, 2×, light LTR and dark RTL, with both standard and reduced motion. [Before](before.json) used the extracted `glassloom-22a8ab0343c0ae09` package. [After](after.json) used the updated controls.

| Observation | Before | After |
| --- | ---: | ---: |
| Disable and restore each woke an idle surface once | 0/120 | 120/120 |
| CSS dimmed the tab to 45% | 0/120 | 120/120 |
| Canvas labels and icons dimmed and recovered | 0/120 | 120/120 |
| Disabled artwork stayed dim during a press | 0/24 | 24/24 |
| Taps committed once despite an identical attribute write before lift | 0/24 | 24/24 |
| Drags committed once after 32 unchanged writes | 0/24 | 24/24 |
| Dock bounds reads during the 768 unchanged writes | 1,536 | 0 |

The five changes were disabled, aria-disabled and inert on a button, and aria-disabled and inert on its section. Clicking an unavailable item never selected it. Requesting the same canvas again produced no further icon or label draws. A disable followed immediately by a restore canceled every pending tap. The next tap succeeded.

Each write in the drag test has its own mutation delivery. The counter records `getBoundingClientRect()` calls on the dock and its descendants during those deliveries only. It excludes input, release and frame callbacks. These are operation counts. The fixture dispatches synthetic touch pointer events and observes production canvas drawing calls. It does not measure physical touch latency, GPU time or display cadence.

## Run the comparison

With the site dependencies and Playwright browsers installed, run from the repository root. Pass an extracted module directory as the first argument to test a packaged copy. Reserve `--baseline` for collecting the old failing counts.

```sh
node site/scripts/test-dock-feedback.mjs
node site/scripts/test-dock-feedback.mjs target/unpacked/glassloom-web/glassloom-*
```

The [tab comparison](../tabs/README.md) covers keyboard activation, accessibility and the earlier SwiftUI motion measurements.

## Package checks

Two preview builds of `glassloom-69954b62a612c035` produced identical ZIPs with SHA-256 `cef7db7bae15fd829a3db35b464b5e45e5fc3cadbd23915a0370c7769e7a3fbc`. All 84 files passed the manifest check. The extracted controls matched the source report above and the 24 recorded [picker replays](../picker/after.json).

On the same M2 Max, [Chromium](package/chromium-validation.json) and [WebKit](package/webkit-validation.json) each passed 1,000 restores across WebGPU and WebGL 2. These checks cover recovery on the Mac. Physical mobile GPUs and presentation timing remain open.

```sh
node site/scripts/check-apple-gpu.mjs evidence/verification/dock-feedback/package --validation-only
```
