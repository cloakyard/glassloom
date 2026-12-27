# Mac controls on the restored display path

On December 27, 2026, an Apple M2 Max running macOS 27.3.1 (26C91) compared the 0.3 Rust app against native SwiftUI. The tests captured only the fixture windows at 2× in light and dark appearance. They used simulated local events with standard motion, contrast and transparency. The optimized Rust probe was built from `6901527d2` with `presentation-trace`. Its SHA-256 is `5adb710eb39d8e65f4e343256b18f929093fd0839659785247e1acb5e007d01b`.

## Reversing a backdrop under a button

The [recording](button/results.json) includes four reversals per appearance for each path. Each trial sent 48 positions out and 48 back. All 24 trials ended at the requested position. One had a visible ordering failure on the way back.

| Path | Distinct steps seen by the stream | Median, ms | p95, ms | Correct returns |
| --- | ---: | ---: | ---: | ---: |
| SwiftUI | 753/768 | 17.866 | 23.531 | 8/8 |
| Standard GPUI | 768/768 | 27.634 | 33.665 | 8/8 |
| GPUI with an AppKit hint per event | 746/768 | 14.808 | 26.651 | 8/8 |

The stream measures the delay from a local command to the first captured frame at that step. Missing steps have no latency sample. Comparing only the medians would favor the additional hint while overlooking its lower coverage and two regressions. The standard path displayed more steps than the reference and had a longer p95. SwiftUI does not expose the matching Metal timestamps here. Stream latency and drawable presentation time are separate measurements.

In the [second light trial](button/light/layer/brick-2/timeline.json) with hints, the stream and Metal both reported a reversal of presentation order. The Metal trace contains two one-step regressions. At 1,512.194 ms the transaction presented offset 17. An older ordinary drawable at offset 18 appeared at 1,520.526 ms. At 1,745.524 ms the same pattern occurred at offsets 4 and 5. The ordinary draws were encoded earlier and appeared later. Preserve this case when changing the interaction between display ticks and layer transactions. The test requests the hint on every wheel input, which is different from an ordinary single button press.

## Slider travel, press and release

The [slider recordings](slider/results.json) cover 20 windows, reversing launch order between runs and alternating light and dark. The verifier detected all 104 midpoint crossings for each configuration. Each of the 16 GPUI windows delivered exactly 45 changes, including the rounded re-press. Final stream frames agreed with independent stills. The checks also saw intermediate widths during lift, release and re-grip, and verified stretch and recoil.

| Path | Midpoint delay, ms | Travel error, pt | Width error, pt |
| --- | ---: | ---: | ---: |
| SwiftUI | 19.73 | Reference | Reference |
| Standard GPUI | 34.98 | 7.696 | 0.459 |
| Layer hint | 15.06 | 4.862 | 0.397 |
| Two drawables | 29.00 | 6.655 | 0.418 |
| Two drawables with hint declined | 28.05 | 5.841 | 0.421 |

Delay is the median of the four run medians, from a command until the captured thumb crosses the corresponding midpoint. Travel compares centers during the fast, outward and reverse legs. Width includes the press and release phases. Errors are mean absolute differences from the matched SwiftUI run. The layer path crossed earlier than SwiftUI in all four comparisons. Earlier travel still differs from the reference, and the button test shows why using this hint for every redraw is unsafe. The two-drawable path declined all 45 requests per window as intended.

## Repeat and inspect

Use an active 2× Mac display and follow the [optimized probe build steps](../../../../docs/integration.md#run-the-metal-study). The two commands below capture independent studies. The first exits unsuccessfully if the button ordering failure recurs. It saves the result for inspection.

```sh
probe="${CARGO_TARGET_DIR:-target}/release/glassloom-probe"
scripts/compare-button --presentation "$probe"
scripts/compare-slider-motion --tracking "$probe"
```

The archive includes the original timelines, lossless RGB crops, frame indices and final stills. These commands reproduce the recorded measurements offline. A match includes the original button failure.

```sh
study=evidence/interaction/apple-27/mac-0.3
python3 scripts/verify-button-presentation.py "$study/button" --check-recorded
python3 scripts/verify-slider-tracking.py "$study/slider" --check-recorded
```
