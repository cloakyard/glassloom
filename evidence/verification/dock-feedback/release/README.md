# Lifting between a tap and a hold

Keeping the same finger still for one additional millisecond could change the width of a returning selection by **13.435 CSS px**. The [Web controller](../../../../ports/web/editor-dock.mjs) previously switched return periods at exactly 65% of the dock spring duration. On a tablet the trailing edge could also inherit the full inward bend, even when the pressure had only just started to settle.

The return now uses the same gradual handoff as [taking over a tap](../../../interaction/convergence/desktop/ordinary/README.md#starting-the-drag-one-millisecond-later). From three quarters to five quarters of the press period, the release spring eases from the quick tap duration to the stationary hold duration. At the default 350 ms setting that handoff runs from 170.625 to 284.375 ms. The optical delay of the quick switch fades through the first half. The second half allows progressively more of the inward bend to continue, starting from its exact value at lift. The app still commits the destination immediately on release. The [Rust dock](../../../../crates/glassloom/src/navigation/lens.rs) uses the same normalized transition time.

## One millisecond apart

The [test](../../../../site/scripts/test-dock-release.mjs) held a stationary contact for 227 ms and 228 ms. The table reports maximum absolute differences between these two returns at equal times after lift. All distances are CSS px. The test measured the transformed face before clipping. Each row includes both dock tabs and dock pickers.

| Layout and contact | Center before → after | Width before → after | Height before → after |
| --- | ---: | ---: | ---: |
| 390 px, two slots away | 0.217 → 0.217 | 5.072 → 0.039 | 6.091 → 0.100 |
| 390 px, already selected | 0.017 → 0.017 | 6.167 → 0.083 | 6.304 → 0.083 |
| 820 px, two slots away | 6.618 → 0.077 | 5.473 → 0.167 | 11.483 → 0.183 |
| 820 px, already selected | 0.017 → 0.017 | 13.435 → 0.183 | 11.967 → 0.167 |

Across all 240 pairs, 72 previously exceeded 0.5 CSS px on at least one dimension. All revised pairs stayed below that limit, with a maximum of 0.477 px. The largest difference can occur away from the midpoint. For instance, at 256 vs 257 ms on the tablet, the peak two-slot width difference rose from 0.233 to 0.418 px. The continuous handoff spreads the change over a longer interval. All 108 pairs with a measurement immediately before an uncancelled release kept their geometry on the first release frame. The fixed 120 ms release, cancelled contact and Reduce Motion checks had identical deltas before and after.

[Earlier](earlier.jsonl) uses `glassloom-066328ab721bf001` at `728c1cd46`. [Revised](current.jsonl) uses `glassloom-fb60cbe1003c52bd` with only the dock change at `3e675e95d` applied to that baseline. The full Web package `glassloom-3e1c07acfba1c294` at `3e675e95d` reproduced the revised results. Each JSON line has the shorter duration in `time`, the maximum center, width and height differences in `delta`, and the largest change on lift in `jump`. A null value indicates a skipped press paint or cancellation.

## What this checks

Headless Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1 ran on macOS 27.3.1 (26C91), Apple M2 Max. Each tested 390 and 820 px viewports at 2×, three 81 px slots and a 4 px optical inset. The light left-to-right cases sampled the press at 120 Hz and at lift. The dark right-to-left cases skipped intervening press paints. The 73 samples from 0 through 600 ms after release used a manual 120 Hz clock and synthetic primary touch. Every run also checked event counts, final selection, resting bounds and absence of pending frames at two seconds. The sweep includes the start, midpoint and end of the handoff, two intermediate releases and a custom 400 ms dock with a 260 ms threshold.

The [separate replay](tab-landing.json) retained identical error summaries in all three browsers against 243 original and 227 independent [SwiftUI iPadOS 27.3 tab samples](../../../interaction/convergence/desktop/ordinary/README.md#agreement-with-swiftui). The independent peak width error of 55.5 pt remains on the trace whose first measured release frame was 310 ms after lift. Those recordings cover quick taps. The new sweep measures consistency through intermediate holds. Direct native comparisons at these hold durations, physical input, optical pixels and presentation timing remain open.

## Reproduce

Use the site dependencies and Playwright browsers. Run from the project root.

```sh
set -eu
work=$(mktemp -d)
mkdir "$work/source"
git archive 728c1cd46 LICENSE ports/web shaders/glass.wgsl crates/glassloom/src/calibration.rs | tar xf - -C "$work/source"
node "$work/source/ports/web/build.mjs" "$work/before"
git archive 3e675e95d ports/web/editor-dock.mjs | tar xf - -C "$work/source"
node "$work/source/ports/web/build.mjs" "$work/after"
node site/scripts/test-dock-release.mjs "$work/before"/glassloom-* --baseline > "$work/earlier.jsonl"
node site/scripts/test-dock-release.mjs "$work/after"/glassloom-* > "$work/current.jsonl"
GLASSLOOM_WEB_PACKAGE="$work/after" node site/scripts/test-tab-landing.mjs --compare "$work/before" "$work/tab-landing.json"
node site/scripts/test-dock-release.mjs
```

## Dragging the combined package on Apple simulators

On December 29, 2026, Xcode 27.3 drove WKWebView with XCTest on the [iPhone 17](scale/iPhone-17.json) and [iPad A16](scale/iPad-A16.json) simulators running 27.3 on macOS 27.3.1. Both builds used WebGL 2. The phone used 1.25× CSS scaling and the tablet 2×. Each build received a drag from Home to Saved and a mirrored picker drag from Clear to Frosted, crossing the center choice and pausing at the destination before release.

In all eight drags the selected value stayed put until release, the face expanded under the held contact, and focus followed exactly one change. Before and after, the largest held marker error was 0.0094 pt on the phone and 0.3125 pt on the tablet. All markers settled on target. The earlier package was `glassloom-066328ab721bf001` and the updated package including the menu handoff was `glassloom-8ea27363203d77e8`. These drags cover behavior and geometry. Their timestamps cannot resolve a one-millisecond release difference or physical display latency.

Run `python3 scripts/check-webkit-dock-scale --check-recorded` to check these recordings and the [original scale regression](../README.md). For a new comparison of two working packages, run `python3 scripts/check-webkit-dock-scale --regression "$previous" "$current" "$new_output"`. Both builds must track the target within 2 pt. The original comparison still requires the known error in the older build.
