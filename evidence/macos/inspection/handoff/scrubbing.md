# Slider pickup and release from recorded contacts

The [comparison](../../../../scripts/compare-slider-scrubbing.py) replays SwiftUI XCTest drags from iPhone 17 and iPad A16 simulators on iOS and iPadOS 27.3 (24C64), in Light and Dark appearances. Each run has four consecutive strokes, right and left at requested speeds of 120 and 320 pt/s. The [Rust runner](../../../../scripts/compare-slider-scrubbing.rs) uses the production [pickup](../../../../crates/glassloom/src/slider_control/pickup.rs) and [release](../../../../crates/glassloom/src/slider_control/momentum.rs) code.

Both models start at 25% and carry their own settled value into each subsequent drag. Only viewport dimensions, delivered touch times, horizontal positions and probe times enter the calculation. SwiftUI bindings are used for scoring. The centered 252 pt rail has a 20 pt Mac thumb. Each model tests the press against its own predicted thumb, including the left edge and excluding the right. A bare rail press uses absolute tracking without momentum. On a grip, both models enable momentum. Direct tracking maps the finger to the rail, while relative tracking preserves the grip offset and allows movement during pickup. Recognition begins beyond 8 pt of horizontal travel.

## How the grip works

The desktop control chooses a layout when it claims the drag. A compact window normally takes up 10 pt before moving the value. In a window at least 700 pt wide and over 560 pt tall, the default is 12 pt. A first crossing between 10 and 21 pt can set the wide pickup distance to the observed travel. One more outward move of at most 10 pt within 25 ms can extend it. A repeated sample at the same time cannot extend pickup, and a lift cannot extend it either. Both layouts limit pickup near an endpoint so the user can reach the end.

After travel reaches twice the pickup distance, the mapping eases back through the starting value on reversal. Shorter adjustments can change the value without launching a glide. These are Glassloom model choices drawn from the recordings. The traces do not establish SwiftUI’s internal thresholds.

## Results

The first four sets informed the implementation. They include the [original and repeat](../../../interaction/apple-27/sliders/README.md), [release study and later validation](../momentum/README.md). The [new dispatch recording](README.md) is reported separately. The table shows mean absolute errors in rail points at lift and the first observations at least 100 and 600 ms later.

| Recording | Mapping | Thumb grips | Lift | ≥100 ms | ≥600 ms |
| --- | --- | ---: | ---: | ---: | ---: |
| Earlier four | Direct | 24/64 | 18.589 | 13.070 | 11.087 |
| Earlier four | Relative | 64/64 | 0.625 | 0.302 | 0.000001 |
| New dispatch | Direct | 6/16 | 18.618 | 13.412 | 11.201 |
| New dispatch | Relative | 16/16 | 0.563 | 0.150 | 0.000001 |

All 80 relative landings were within 0.5 pt. Both editing probes matched on every stroke. The earlier validation still fails one check. On the slower iPhone Dark forward stroke, SwiftUI had not advanced at the first probe, while Rust had moved 2.331 pt. The limit is 2.1 pt. The two quick releases with [grouped final moves](../momentum/packets.json) each differed by 5 pt at lift and agreed at rest. The separate [release comparison](../momentum/README.md) anchors both models at the observed lift binding. Its release errors remain relevant even where the full path lands correctly.

The new recording passed the same limits. The maximum relative error was 1.000003 pt at lift, 0.279 pt at the first probe and below 0.000004 pt at the second.

## When the binding moves

Across 1,376 earlier move readings, the mean absolute difference from the current relative prediction was 2.505 pt. Comparing each observation to the preceding prediction reduced it to 0.068 pt. All 32 differences above 0.001 pt in that diagnostic occurred at the first iPhone pickup change. The new recording had 353 moves, with means of 2.446 and 0.066 pt and eight such differences. The gap at pickup reached 5 pt. These diagnostics do not shift the scored observations.

The comparison models horizontal drags with stationary lift. It cannot establish when a frame reached the display, the right pickup behavior for tiny adjustments or accuracy on physical touch hardware. Coalesced positions without a separate delivery are excluded.

## Reproduce

From the repository root with Python and Rust installed, run each command separately. Both print JSON. The first exits unsuccessfully for the earlier validation miss. Omit `--check` for a report alone.

```sh
python3 scripts/compare-slider-scrubbing.py --check
python3 scripts/compare-slider-scrubbing.py --check --traces evidence/macos/inspection/handoff/traces.json
```

Each recording must meet the [release probe limits](../momentum/README.md#rust-release-comparison). Each settled relative value must also be less than 0.5 pt from the recorded value. Pass another four-run study export or archive directory to `--traces` to check it separately.

The input checks require the two portrait simulator profiles above with standard motion, transparency and contrast. Every drag must follow the slider row, 80 pt below the viewport center, with 1 pt allowed for coordinate rounding. For [dispatch recordings](README.md), the checker also verifies packet membership, display-link coverage and summary counts. The four earlier recordings lack these extra readings. Run `python3 -m unittest scripts.test_slider_scrubbing` to exercise the input checks without Rust or a simulator.

## Addendum on four repeat trials

The [cadence study](../cadence/README.md) added 64 strokes on the same simulator profiles. It recorded model writes and continued observing display callbacks for at least 550 ms after lift. The table uses the same mean absolute errors in rail points as above. It includes delayed probes.

| Mapping | Thumb grips | Lift | ≥100 ms | ≥600 ms |
| --- | ---: | ---: | ---: | ---: |
| Direct | 25/64 | 18.473 | 13.666 | 11.382 |
| Relative | 64/64 | 0.516 | 0.393 | 0.000001 |

All 32 slower releases moved after lift. Their largest early relative error was 0.212 pt. Trial 4 repeated the grouped final move on iPhone Dark, yet the binding advanced another 2.033 pt by the first probe. Grouping alone cannot explain the earlier miss.

**Trial 1 failed both early limits.** The quick iPad Light return differed by 13.925 pt at 293.09 ms. No binding write occurred between 45.79 and 313.49 ms after lift. The trial mean reached 1.060 pt. Trials 2–4 passed. Across all four trials, every relative landing was within 0.000008 pt and both editing probes agreed on every stroke. These shared-host observations leave the cause of the delay open.

Follow the [per-trial replay steps](../cadence/README.md#reproduce) to check each set independently. Run `python3 -m unittest scripts.test_slider_cadence` to verify the timing analysis and saved observations without Xcode or Rust.
