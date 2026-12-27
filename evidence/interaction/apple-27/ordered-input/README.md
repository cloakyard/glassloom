# Input on the Mac display queue

On December 27, 2026 we ran the 0.3.0-dev.1 probe and native SwiftUI on an Apple M2 Max, macOS 27.3.1 (26C91), Xcode 27.3 (27C47). The studies used simulated local input in focused 2× windows with light and dark appearances. Only the fixture windows were recorded. These numbers describe this Mac and these motions.

## Reversing the image under a button

All 48 wheel trials returned to the requested position. The [earlier transaction path](../mac-0.3/button/order.json) also reached its endpoints but showed two older frames after newer ones. The new path accepted all 1,536 hints and presented 1,536/1,536 distinct steps in Metal. **The window and Metal traces contained no backward steps or mixed-step presentation ties** in either [forward](button/order.json) or [reverse](button-reverse/order.json) order.

| Order | Path | Window steps | Window median, ms | Window p95, ms | Metal steps | Metal p95, ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Forward | SwiftUI | 761/768 | 18.168 | 23.740 | — | — |
| Forward | Standard GPUI | 767/768 | 26.905 | 33.852 | 768/768 | 40.318 |
| Forward | Shared input queue | 768/768 | 14.910 | 21.070 | 768/768 | 28.843 |
| Reverse | SwiftUI | 753/768 | 17.648 | 23.684 | — | — |
| Reverse | Standard GPUI | 768/768 | 27.970 | 33.822 | 768/768 | 40.320 |
| Reverse | Shared input queue | 766/768 | 14.752 | 21.195 | 768/768 | 28.562 |

The image moves one point per step for 48 steps out and 48 back. Four trials per appearance compare the same image. The independent window stream saw 1,534 of 1,536 steps with the input hint and 1,514 with SwiftUI. GPUI submitted 3,487 drawables with the hint and 5,532 on its usual schedule, including repeats. That is a 37.0% reduction. The `layer` folder retains the fixture name. Its new runs use the normal command buffer for every presentation.

Delay runs from the local command to the first observation of that position. Missing positions have no latency sample. Metal timestamps are available for GPUI only. A window sample cannot identify a specific drawable or measure panel scanout. Use the window columns for comparison with SwiftUI. These measurements describe scrolling under a button, separate from button press latency.

The [first queue experiment](repeats/button/order.json) and its [reverse](repeats/button-reverse/order.json) also cleared both ordering checks, but had much slower slider movement.

## Slider motion

[Twenty windows](slider/results.json) covered light and dark appearances and both launch orders. Each configuration crossed all 104 measured midpoints. The 16 GPUI windows delivered all 720 value changes, including the rounded re-press. The final frame agreed with an independent still. The optical checks also cover the shape of the lift, stretch, recoil and second grip.

| Path | Median midpoint delay, ms | Mean travel error, pt | Mean width error, pt |
| --- | ---: | ---: | ---: |
| SwiftUI | 20.38 | Reference | Reference |
| Standard GPUI | 35.16 | 8.991 | 0.456 |
| Three drawables with the input hint | 15.04 | 4.429 | 0.411 |
| Two drawables | 29.06 | 5.799 | 0.408 |
| Two drawables with the hint declined | 27.18 | 5.989 | 0.419 |

Delay is the median of the four run medians at commanded half-steps. Travel error compares the first 20 sampled positions of each fast, outward and return stroke with its matched SwiftUI recording. Width uses the common motion score. The hinted slider reached midpoints 5.34 ms earlier than SwiftUI in this fixture. Timing and center position remain distinct. A lens that arrives early can be several points away from the native position.

The [previous AppKit path](../mac-0.3/slider/results.json) reached 15.06 ms and 4.862 pt. Removing the layer transaction and [limiting only repeats](repeats/slider/results.json) regressed to 35.72 ms and 8.603 pt. A second experiment [waited on presentation](held-callbacks/slider/results.json), reaching 14.39 ms and 4.794 pt, but [delayed wheel callbacks](../../../performance/metal/ordered-input/README.md). The current path can hold animation notifications while still running application callbacks. The release budget still requires independent end-to-end checks.

The [control audit](controls/README.md) covers switch interruption, both stepper directions, checkbox selection, segmented picker tracking, menu interaction and drawable replacement. The [separate GPU measurement](../../../performance/metal/ordered-input/README.md#gpu-execution-of-a-single-capsule) times a single capsule.

## Inspect or reproduce

Run the following from the repository root to regrade the stored frames. The [interactive viewer](review.py) writes `target/button-order.html`. Use the arrow keys to inspect each sample around steps 79 and 92. Switch between the captured pixels and the actual Metal drawable sequence. Each run is aligned to its own command time.

```sh
d=evidence/interaction/apple-27/ordered-input
python3 scripts/button_order.py "$d/../mac-0.3/button" --check-recorded
for run in button button-reverse; do
    python3 scripts/verify-button-presentation.py "$d/$run" --check-recorded
    python3 scripts/button_order.py "$d/$run" --queue-only --check-recorded
done
python3 scripts/verify-slider-tracking.py "$d/slider" --check-recorded
python3 "$d/review.py"
```

[Build the release probe](../../../../docs/integration.md#run-the-metal-study) with presentation tracing. The [wheel study](../../../performance/metal/ordered-input/README.md) lists source revisions and SHA-256 digests for each binary. The main slider comparison used `34bf4dfa7`. The subsequent button runs used `9f54b08f9`, which also declines requests made inside a frame callback. Slider edits here came from local pointer events. The `repeats` recordings used `da3aa76d1` and `held-callbacks` used `375966f1f`.

```sh
probe="${CARGO_TARGET_DIR:-target}/release/glassloom-probe"
./scripts/compare-slider-motion --tracking "$probe"
./scripts/compare-button --presentation "$probe"
./scripts/compare-button --presentation --reverse "$probe"
```

Use `python3 scripts/button_order.py "$capture" --queue-only` for each new button capture. The check rejects mixed presentation paths, ordering regressions and unresolved ties in the GPUI paths. The [broader offline checks](../../../../scripts/check-preview) preserve the historical failures as well.
