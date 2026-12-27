# Control states on macOS 27.3.1

The 0.3.0-dev.1 probe and SwiftUI ran in light and dark on the same M2 Max, 2× display and macOS build 26C91 on December 27, 2026. The fixtures sent local events and checked state, pixels or external accessibility actions as specified below. These comparisons leave physical touch, screen reader navigation and untested settings open.

## Stepper

[Before the symbol change](stepper/before/diagnostic.json), 24 of 28 faces exceeded the mean absolute channel error limit of 3 on the blue background. Glassloom's resting face matched its previous recording. The native face changed between macOS 27.2.1 and 27.3.1. In particular the chevron occupied a smaller area. Its horizontal and vertical spreads on the light upper arrow were about 82% of the old drawing.

One mirrored outline now uses a common 0.82 scale and center offset on macOS 27.3 and later. Both accessible arrow rectangles remain 20 × 12 pt. We inferred the minor-version boundary from those two systems. Future versions, 1× and unobserved minor versions need fresh checks. macOS 26, the earlier 27 profile and the other platforms retain their original drawings.

| Appearance | Previous peak error | Current peak error | States under 3 | Median repeat, Rust | Median repeat, SwiftUI |
| --- | ---: | ---: | ---: | ---: | ---: |
| Light | 5.124 | 1.218 | 14/14 | 98 ms | 100 ms |
| Dark | 5.582 | 1.895 | 14/14 | 98 ms | 97 ms |

The [rerun](stepper/results.json) checks the upper and lower halves, disabled and blocked directions, hold, release outside, cancellation and accessibility. Both runs supplied identical SwiftUI face pixels at all 28 stops. The original failing frames are preserved. The first verifier command below passes. The second reproduces the original failure.

```sh
d=evidence/interaction/apple-27/ordered-input/controls
python3 scripts/verify-stepper.py "$d/stepper" --check-recorded
python3 scripts/verify-stepper.py "$d/stepper/before" --check-recorded
```

## Switch

The [standard replay](switch.json) delivered seven changes in 36 phases per appearance. Across eight drag legs, the largest mean center error was 0.806 pt and the largest mean rim span error was 0.458 pt. The first midpoint crossing was still about 19 ms later in both appearances. Peak rim width reached 52.5 pt on both implementations during that move.

The [interruption replay](interrupt.json) covered 15 more phases per appearance. Three changes of direction at nominal delays of 90, 150 and 230 ms led into cancellation, another grip and two committed changes. The largest peak center difference came after the 150 ms dark turn. Glassloom reached 6 pt from center and SwiftUI reached 4.5 pt. Matching the action sequence leaves a visible difference to investigate.

## Checkbox and picker

- [Checkbox](checkbox.json) matched selections in all 44 states and checked six accessibility operations per appearance. Worst matched face error was 2.879 in light and 3.264 in dark.
- [Segmented picker](picker.json) passed 23 stops per appearance, including reversal, cancellation, keyboard movement, accessibility and disabled input. The largest measured center error was 0.25 pt. The largest segment width difference was 1 pt.

## Menu and window recovery

The first menu run lacked the required keyboard focus. With the temporary preference enabled, the original harness restored Keyboard Navigation between the SwiftUI and Rust processes. The first SwiftUI stop had focus in both themes while GPUI started unfocused. The corrected [capture script](../../../../../scripts/compare-menu) keeps both processes under the same setting. [All 60 stops](menu.json) passed with four actions per appearance. The global keyboard mode was 0 before and after the rerun. The largest panel error was 11.392 in light and 6.028 in dark, below the existing limit of 13.

The [Metal recovery check](recovery.json) recreated surfaces before, during and after a resize. All 12 recovered control regions were pixel-identical to their matching pre-replacement frames.

## Repeat

The stepper and paired menu reruns used the `f013b4ded` release probe, SHA-256 `44724bd1cb8a690fdcb8b75b56cf6c48da6d02f60790b937317e8c700c9ff233`. Other reports used [the preceding probe](../../../../performance/metal/ordered-input/README.md) at `9f54b08f9`. The stepper folder includes the original and revised captures. Other JSON files are verifier summaries. Follow the [Mac build instructions](../../../../../docs/integration.md#run-the-metal-study) for fresh captures. The menu command temporarily turns on Keyboard Navigation. Its exit handler restores the initial setting.

```sh
probe="${CARGO_TARGET_DIR:-target}/release/glassloom-probe"
./scripts/compare-switch "$probe"
./scripts/compare-switch --interrupts "$probe"
./scripts/compare-checkbox "$probe"
./scripts/compare-picker "$probe"
./scripts/compare-stepper "$probe"
./scripts/compare-menu --keyboard-navigation "$probe"
./scripts/compare-recovery "$probe"
```
