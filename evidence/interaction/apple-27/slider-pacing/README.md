# Tracking on two Metal drawables

A smooth slider can ask GPUI to advance a frame on the same main-queue source the display link uses. The [window patch](../../../../patches/gpui-0.2.2-glass-input-frame.patch) avoids AppKit transaction presentation on the two-drawable layer. The [presentation check](../../../../patches/glass_pacing.rs) permits one early request at a time. While a submitted frame awaits confirmation, at most one clean animation tick can merge into it. A dirty scene or explicit presentation still draws. If encoding fails before a presentation callback can be installed, the next tick remains available. Replacing the display link clears the request.

This changes scheduling only for smooth tracking on a two-drawable key window with standard pacing. It leaves the opt-in easing curve, callback values, defaults, reduced motion and public layer request policy in place. A separate earlier study found [stale frames with AppKit transactions](../../../../docs/research.md#slider-position-after-a-reversal) after rapid reversals.

## Full comparison

We ran the same light and dark fixtures at 2× on macOS 27.3.1 (26C91), reversing launch order on the second pass. The continuous measurement compares each rendered center with SwiftUI during fast travel, the outward turn and the return. The stepped trace includes 32 drags per mode and four samples per command interval plus the first 40 ms after the last command. Timing measures the first recorded half-step crossing from each pointer command. Dispatch and capture both contribute to the delay.

| Recording | Continuous mean error | Stepped mean error | Continuous median delay |
| --- | ---: | ---: | ---: |
| SwiftUI, earlier | Reference | Reference | 20.30 ms |
| SwiftUI, new | Reference | Reference | 19.75 ms |
| Smooth, three drawables, earlier | 3.097 pt | 2.878 pt | 13.43 ms |
| Smooth, three drawables, new | 3.824 pt | 2.961 pt | 12.46 ms |
| Smooth, two drawables, earlier | 7.238 pt | 6.110 pt | 27.57 ms |
| Smooth, two drawables, new | 5.205 pt | 4.257 pt | 23.20 ms |

The [new continuous run](continuous/results.json) recorded 104 of 104 half-step crossings in each GPUI mode. SwiftUI rounded one turn short of a midpoint and recorded 103. All 16 GPUI recordings delivered 45 changes apiece. The last stream sample and a separate still showed the released thumb centered. The [stepped run](stepped/results.json) checked all 256 edits per mode and the held and released shape. The 16 additional reduced-motion drags used a GPUI override. No reduced SwiftUI reference was captured.

The two-drawable thumb still peaked late on reversal, a median 19.3 ms from the first reverse command against 1.8 ms for SwiftUI. The mean absolute timing difference at half width on stationary release grew from 3.1 to 9.8 ms across four pairs. The unchanged three-drawable mode also varied between passes. Treat this as a travel improvement on this Mac. These recordings do not establish a general latency or release improvement.

## Matched builds

To distinguish scheduling changes from differences between the two full runs, the [paired replay](../../../../scripts/compare-slider-pacing) placed a fresh SwiftUI reference between two GPUI windows in each group. It alternated which probe launched first. The probes used the source of `10b9d3e8` and the tracking implementation committed in `d824d923`. Both used standard pacing, smooth tracking and two Metal drawables. The [recorded results](paired/results.json) include the binary hashes and individual legs.

| Mean absolute center error | Earlier build | Revised build | Groups closer to SwiftUI |
| --- | ---: | ---: | ---: |
| Continuous | 7.473 pt | 5.502 pt | 4 of 4 |
| Stepped | 5.900 pt | 4.254 pt | 4 of 4 |

Continuous median half-step delay fell from 28.89 to 24.82 ms. SwiftUI measured 19.71 ms. The median turn arrived 20.9 ms after the first reverse command on the earlier build, 16.4 ms on the revised build and 3.0 ms on SwiftUI. The mean absolute difference at half width grew on release, from 4.5 to 8.7 ms after holding still and from 5.9 to 18.7 ms during travel. Each release comparison covers four groups. Inspect release separately before extending the scheduling change to another interaction.

The last dark stepped group contained an [interrupted hold](interrupted/README.md). The on-screen width had not settled in the last available frame and a subsequent command interval reached 145.2 ms. We preserved all three recordings and repeated that group in the same order once the other foreground tests finished. The table includes the repeat. No timing or shape threshold changed.

## Regrade the recordings

Each archive keeps the 400 px RGB measurement row from every frame, the clock and input trace, and an independent settled screenshot. The [earlier continuous](before/results.json) and [earlier stepped](../slider-stepped/results.json) archives supply the other half of the offline comparison. The viewer draws the last recorded frame at or before the chosen time.

```sh
p=evidence/interaction/apple-27/slider-pacing
python3 scripts/verify-slider-travel.py "$p/before" --check-recorded
python3 scripts/verify-slider-travel.py "$p/continuous" --check-recorded
python3 scripts/verify-stepped-swiftui.py "$p/../slider-stepped" --check-recorded
python3 scripts/verify-stepped-swiftui.py "$p/stepped" --check-recorded
scripts/compare-slider-pacing --check-recorded "$p/paired"
python3 scripts/review-slider-motion.py --paired "$p/paired" --continuous "$p/before" --stepped "$p/../slider-stepped" \
  --candidate-continuous "$p/continuous" --candidate-stepped "$p/stepped"
```

For fresh recordings, run `scripts/compare-slider-motion --travel` and `scripts/compare-slider-motion --stepped` with a 2× key window. Each verifier accepts `--pack DIRECTORY` to save the measurements and check that the result survives the conversion.


To repeat the matched study, build `glassloom-probe` in two separate checkouts with `scripts/prepare` and `cargo build --locked -p glassloom-probe`. Use the same build profile for both probes. Run from the revised checkout.

```sh
scripts/compare-slider-pacing --probes "$prior/target/debug/glassloom-probe" \
  target/debug/glassloom-probe --pack target/paired-rows
```
