# Spacing between Search and the retreating tabs

The two inner glass rims now draw closer as Search opens. Across 342 comparisons with SwiftUI, **mean spacing error fell from 1.962 to 1.551 CSS pixels**. The improvement held in all three browser engines on all three recorded taps.

The [SwiftUI recordings](../../search-apple/repeats/README.md) include a nearly closed seam as the tab group retreats. For example, at 25 ms the original take measured 0.67 pt between the rims. The Web spacing fell from about 8.82 to 3.05 px. [Rust](../../../../../crates/glassloom/src/navigation/search.rs) and [Web](../../../../../ports/web/editor.css) extend the rail by at most the initial 8 pt gap. The existing inward pull eases this extra width in over its first eighth. The extension falls smoothly to zero as the return button forms. This keeps the field, keyboard, destination slots and spring velocities on their original paths.

## Results

All values are mean absolute errors in CSS pixels. The [before](before.json) and [after](after.json) reports keep each browser and take separate. Each row covers 38 timestamps in each of three browsers. We compared the gap between the inner rims and the positions of all four edges separately.

| iPhone 17 capture | Gap before | Gap after | Four edges before | Four edges after |
| --- | ---: | ---: | ---: | ---: |
| [Original](../../search-apple/expansion.csv) | 1.770 | 1.413 | 1.837 | 1.802 |
| [Repeat 1](../../search-apple/repeats/1/expansion.csv) | 2.372 | 1.940 | 2.902 | 2.832 |
| [Repeat 2](../../search-apple/repeats/2/expansion.csv) | 1.744 | 1.300 | 1.682 | 1.674 |

The largest gap error fell from 8.44 to 6.67 px. Across 1,368 edge comparisons the largest position error fell from 36.25 to **34.28 px**. That miss remains at 50 ms on the first repeat. The recorded rail edge stayed at x = 204.33 pt through that frame, then moved to 171.67 pt at 53.3 ms. The other recordings had different presentation times. We kept every measured frame and left the spring clock alone. Some individual positions were less accurate, including the original rail edge at 33.3 ms.

## Conditions and limits

The native fixture used portrait iPhone 17 simulators, iOS 27.3, Light, 402 × 874 pt at 3×, and XCTest taps. On December 30, 2026, Playwright ran Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 on macOS 27.3.1 (26C91), Apple M2 Max. The [browser replay](../../../../../site/scripts/test-tab-search.mjs) selected Search programmatically at 402 × 874 CSS px and 3×. It advanced a controlled clock from selection without simulating the initial physical press. The measurements compare DOM bounds to thresholded native outlines at one CSS pixel per point.

The same replay tested 820 × 1180 at 2×, left-to-right and mirrored input, early Back and Close routing, missed frames, reduced motion and interrupted focus changes. The [Rust replay](../../../../../crates/glassloom/tests/tab_search.rs) passed the shared ten interruptions in both directions at both sizes. A separate Rust test checked 150 successive milliseconds in each direction with the maximum resting press lift and turned the animation around at 25 and 50 ms. The [browser pressure check](../../../../../site/scripts/test-search-pressure.mjs) also passed in all three engines.

These recordings guided the change. New device recordings, physical touch, display timing, dark appearance, optical overlap under live refraction and native reversals remain unverified here.

## Live WebKit and keyboard checks

XCTest exercised the packaged WebGL 2 module `glassloom-9cca15fa4e3f2d93` on [iPhone 17](iPhone-17.json) and [iPad A16](iPad-A16.json) simulators running 27.3. On both, selecting Search, entering “lake”, submitting and returning to tabs preserved 8 pt of clearance above the keyboard at all five measured points. The [layout and zoom example](../../../../verification/search-parity/frames/README.md) gave the correct target width within 0.5 pt. With a transformed host, the old accessibility discrepancy remained. On the combined transform, XCTest reported widths of 247 and 290 pt for visible widths of 77.5 and 124 pt respectively. These runs checked interaction and layout. Only the controlled browser replay measured the intermediate gaps.

A [later Search fix](../../../../verification/search-parity/frames/README.md) corrected those accessibility frames while retaining press feedback. On `glassloom-984ea35dee8773e1`, rerunning the three-engine trajectory produced the same measurements as [the earlier package](after.json).

## Reproduce

With the Web dependencies and Playwright browsers installed, run from the current repository root. The first replay records the earlier package. The second enforces the tighter spacing and position limits.

```sh
old=$(mktemp -d)
git archive 72d41f822 LICENSE ports/web shaders crates/glassloom/src/calibration.rs | tar -x -C "$old"
node "$old/ports/web/build.mjs" "$old/web"
GLASSLOOM_WEB_PACKAGE="$old/web" node site/scripts/test-tab-search.mjs --measure-opening before.json
node site/scripts/test-tab-search.mjs --trajectory after.json
node site/scripts/test-search-pressure.mjs
python3 scripts/check-webkit-search-frames --check-recorded
cargo test --locked -p glassloom --lib --test api_0_3 --test tab_search
```
