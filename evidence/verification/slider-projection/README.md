# One release projection for Rust and Web

On a 252 pt continuous slider, drag from 63 to 98, hold still and release. With 10 pt of pickup the lift value is 88. A valid hold keeps the last moving speed and lands at 101.86. If the release timestamp predates the stationary hold sample, the last velocity is stale and the slider should stop at 88. [The earlier Web build](before.json) moved another 13.86 pt in all three browsers.

The [Rust tracker](../../../crates/glassloom/src/slider_control/momentum.rs) supplies eight scalar defaults for the [Web slider](../../../ports/web/slider.mjs). Delivered input records both a movement clock and a last-seen clock. A missing or regressing timestamp clears the old speed even when the finger stays still. Two fresh moving samples can start a new throw.

## Cross-runtime replay

December 29, 2026, macOS 27.3.1 (26C91), ARM64, Rust 1.101.0 and Node 26.15.1. [The replay](../../../scripts/check-slider-projection.mjs) runs the actual Rust pickup and release functions without GPUI and sends synthetic touch PointerEvents to mounted browser ranges. One input point corresponds to one CSS pixel. Each trial resets the range and delivers the same contact positions and timestamps. The virtual display clock advances monotonically through stale input.

| Check | [Before](before.json) | [Revised](revised.json) |
| --- | ---: | ---: |
| Strokes with a mismatch per engine | 4 of 15 | 0 of 15 |
| Largest landing difference | 13.86 pt | Below 0.001 pt |
| Largest sampled difference with default response periods | 13.86 pt | 0.510 pt or less |
| Largest sampled difference with both periods set to 350 ms | 13.86 pt | Below 0.001 pt |

The 540 comparisons cover Chromium 161, Firefox 162 and WebKit 27.2, 15 strokes, two spring configurations and six observations per release (0, 50, 100, 250, 449 and 450 ms). Every comparison checks the value and whether the edit is still moving. Both normal and simultaneous lifts, slow travel, speed and distance limits, reversal, clock recovery and endpoint clamping are included. Additional Web checks verify that cancellation and lost capture restore the original value without a commit, and a custom 3 px travel limit still wins.

The desktop fast spring uses 350 ms. The delivered Web profile retains its configurable response of 80% of the 450 ms editing period, or 360 ms by default. For the same response as the desktop control use `touchMomentum: {sampling:"delivered", response:350}` with `touchThreshold:10` on a compact continuous Web slider. The smoothed Web profile is separate.

## Recorded SwiftUI checks

Replaying [the iOS and iPadOS 27.3 simulator contacts](../../interaction/apple-27/sliders/README.md) with delivered pickup and momentum put all 32 landings per browser within 0.5 pt. Mean absolute error was 0.500 pt at lift, 0.154 pt during release and below 0.000002 pt at rest.

Rust retained [all 80 landings within 0.5 pt](../../macos/inspection/handoff/scrubbing.md) across the earlier four recordings and the separate dispatch study. The known iPhone dark forward stroke still misses the early bound at 2.331 pt against 2.1 pt. The separate dispatch checks passed. This replay does not measure physical touch, display latency, native pointer capture, visual alignment or accessibility.

## Repeat

From a development checkout with the site dependencies, Playwright browsers and Rust installed, run the following commands. The first accepts an optional extracted Web module directory. A mismatch prints the first divergent sample for each stroke and exits unsuccessfully.

```sh
node scripts/check-slider-projection.mjs
for engine in chromium firefox webkit
do
  node site/scripts/replay-control-input.mjs evidence/interaction/apple-27/sliders "$engine" --delivered-landings
done
python3 scripts/compare-slider-scrubbing.py
python3 scripts/compare-slider-scrubbing.py --traces evidence/macos/inspection/handoff/traces.json --check
```

To reproduce the earlier failure, extract `ports/web` from revision `e03525f30` into a separate directory and pass that module directory to the first command. All four disagreements concern stale or missing timestamps.
