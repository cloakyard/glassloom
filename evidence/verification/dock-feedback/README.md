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

## Scaled tabs and pickers

A developer scaling an entire editor could see its selection fly beyond the dock. The controller measured buttons in the viewport and then applied the same distance inside the scaled container. On a 286.5 CSS px bar at twice its usual size, the right edge missed the last tab by 565 CSS px. The selected label also stayed at its original size in the glass texture.

The shared controller keeps release tests in viewport coordinates and moves the marker, grip and spring in local CSS pixels. The artwork scales the text to the same coordinates as the symbols. The [replay](../../../site/scripts/test-dock-scale.mjs) compares the four edges of the marker with the intended button before input, on a pen drag to the last button, after reversing to the middle, after Escape and a late release, and after a fresh touch selection.

| Ancestor scale and direction | Largest edge error [before](scale/before.json), CSS px | [After](scale/after.json), CSS px |
| --- | ---: | ---: |
| 1×, left to right | 0 | 0 |
| 2×, left to right | 565 | 0 |
| 1.375× horizontal and 1.25× vertical, right to left | 145.667 | 0 |
| 0.875×, right to left | 30.904 | 0 |

Each of the 96 sequences also changed the scale to 1.125× horizontally and 1.25× vertically during a second pen drag. The stale release never changed the selection. The sixth measurement in each row compares the restored marker with that selection. The largest miss fell from 39.717 CSS px to zero. All 576 edge comparisons matched to 0.001 CSS px. The selected lettering in the actual canvas texture was within two texture pixels of its expected scaled width and height.

With motion enabled, the test also caught the moving selection 40 ms into a return. The old marker had no button under its center in 12 of 48 attempts. The largest jump among the other 36 was 117.5 CSS px. All 48 revised grips stopped the animation with at most 0.016 CSS px of displacement.

We compared `76a9d463e` with the development Web package `glassloom-bf13aa11951f6755` on macOS 27.3.1 (26C91), M2 Max, using Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1. Each browser exercised tabs and dock pickers at 688 and 834 CSS px wide, device scale 2, in light appearance with motion and dark appearance with Reduce Motion. Escape used the browser keyboard. Pen and touch events were synthetic. The smaller scale is a stress test. Hosts should keep touch targets at least 44 CSS px across.

These measurements cover positive, axis-aligned scaling of the supplied border-box dock. They leave physical touch and pen, rotated ancestors, GPU refraction and comparison with an equally scaled SwiftUI control open. The [SwiftUI recordings](../../interaction/convergence/desktop/ordinary/) still show differences with the standard unscaled Web tap animation. The three browsers passed the existing landing replay with mean center errors of 1.20 CSS px on 243 original samples and 1.55 CSS px on 227 independent samples. A single independent sample missed the width by 55.5 CSS px.

Run from the repository root with site dependencies and Playwright browsers installed. Use a fresh directory for the archived comparison.

```sh
before=$(mktemp -d)
git archive 76a9d463e ports/web | tar -x -C "$before"
node site/scripts/test-dock-scale.mjs "$before/ports/web" --baseline
node site/scripts/test-dock-scale.mjs
node site/scripts/test-dock-scale.mjs target/unpacked/glassloom-web/glassloom-*
node site/scripts/test-tab-landing.mjs
```
