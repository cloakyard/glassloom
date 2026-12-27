# Frame delivery after launch

An active GPUI window traditionally keeps presenting its current scene for one second after opening, even before it receives input. The [Metal implementation](../../../../patches/glass_pacing.rs) now waits for confirmation of a startup repeat. Once Metal reports a positive presentation timestamp, subsequent speculative repeats of the same startup scene stop. A missing or zero timestamp keeps retries available. A new scene, resize, layer replacement or cancellation drops the receipt. Any dispatched input ends startup. Dirty or requested draws still run. The [platform patch](../../../../patches/gpui-0.2.2-metal-startup.patch) keeps the previous behavior on other backends.

## Combined build

[32 release windows](product/results.json) compared `a21a2cb84` with `51ff3e1f0` on December 27, 2026. Each drew a moving photo under 24 controls at 1080p and 4K with individual lenses and shared rows. This scene omits the vector chart to separate scheduling from the [geometry comparison](../compact-paths/README.md). Both optimized builds used standard pacing and three synchronized drawables. The second half reversed both workload and launch order. The [receipts](product/captures.json) identify the two binaries and each recorded trace.

Timings in ms are medians of eight window p95s per row. Counts sum the same windows. Lower estimated misses mean more evenly spaced first presentations at the requested rate.

| Hz | Build | Enqueue to display | Handler to display | Drawable wait | GPU end to display | Estimated misses | Repeats |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 60 | Earlier | 29.089 | 28.974 | 0.133 | 24.384 | 66 | 0 |
| 60 | Revised | 29.069 | 28.941 | 0.132 | 24.431 | 82 | 0 |
| 120 | Earlier | 44.642 | 40.354 | 7.641 | 29.812 | 2 | 8 |
| 120 | Revised | 29.131 | 29.099 | 0.131 | 26.523 | 5 | 2 |

**At 120 Hz, enqueue to display improved in seven of eight pairs.** The forward 1080p shared trial went from 40.481 to 40.586 ms. The revised forward individual 1080p trial reached 45.666 ms and accounted for four of the five estimated misses. All four reversed 120 Hz trials finished between 29.10 and 29.14 ms. The order effect warrants another run. At 60 Hz the median changed by only 0.02 ms, with more uneven spacing. All 3,840 measured updates reached presentation and the final idle seconds had zero submissions. Every update took longer than one requested refresh period.

The [separate alternating GPU test](product/timing.txt) used `python3 scripts/measure.py "$after"` with the revised probe. Across three launches per mode, the glass scene took 1.137–1.212 ms at p95 and the bare scene 0.944–1.099 ms. Each sample includes a full command buffer. This test excludes input and presentation.

## Isolating startup

A [single instrumented probe](probe.patch) built from `a21a2cb84` compared both startup policies in 32 windows. It retained the older geometry layout in both arms. Each trial counted photo submissions up to the first handled wheel event, including the initial draws and repeats. Input started after a 450 ms pause. These counts measure submitted work, not the number of visible frames. Each arm had 16 windows, half with two drawables and half with three. The 1080p scene used 24 individual lenses and the 4K scene used three shared rows. Use the combined build above to compare both layouts at each size.

| Hz | Drawables | Startup | Median pre-input submissions | Enqueue to display p95 | GPU end to display p95 | Estimated misses |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| 60 | 3 | Previous | 57 | 28.617 | 24.379 | 29 |
| 60 | 3 | Confirmed | 6 | 28.617 | 24.587 | 33 |
| 60 | 2 | Previous | 56 | 28.496 | 24.302 | 82 |
| 60 | 2 | Confirmed | 6 | 28.794 | 24.196 | 57 |
| 120 | 3 | Previous | 54.5 | 44.653 | 30.023 | 2 |
| 120 | 3 | Confirmed | 6 | 29.105 | 25.670 | 1 |
| 120 | 2 | Previous | 54 | 40.565 | 21.898 | 1 |
| 120 | 2 | Confirmed | 6 | 29.115 | 21.782 | 1 |

Across the 16 matched pairs, initial submissions fell **from 878 to 93**. All eight 120 Hz pairs improved from both enqueue and the app handler. Each policy displayed all 1,920 measured changes. Both drawable limits benefited. The product keeps three by default.

Eight additional 1080p windows used three drawables and the older startup policy. Asking for zero minimum duration for the preceding frame displayed all 480 changes but still missed the p95 budget in all four windows. **Turning off display synchronization lost 17 updates** across four windows, including 14 at 120 Hz. Its latency statistics include surviving steps only. Neither diagnostic mode ships. The [study](results.json) preserves missing identities, ordering checks and [capture hashes](captures.json).

## Reproduce

The host was an Apple M2 Max running macOS 27.3.1 (26C91), Metal driver 363.5.5, Xcode 27.3 and Rust 1.101.0. All windows used light Aqua, 2×, ordinary transparency and contrast. The built-in 3456 × 2234 display supports up to 120 Hz. The 4K drawable extended past the edges. Scripted AppKit wheel events move the photo by one point each. After 24 warmup events each window measures 120 changes, then pauses for 2.5 seconds. The idle count covers the last second. Each latency ends at the first positive presentation of the matching scene. The two clocks begin at wheel enqueue and handler entry. A long interval is an estimate relative to the requested cadence on a variable-refresh display. Physical input, panel scanout and long-running application interactions require separate tests.

From a checkout with Python 3, run the following commands. Open `target/frame-delivery.html` to inspect a single event or select either diagnostic. An orange dot marks a missing update. Individual p95 values cannot be summed.

```sh
d=evidence/performance/metal/startup
python3 scripts/ordered_depth.py "$d" --startup --check-recorded
python3 scripts/ordered_wheel.py "$d/product" --check-recorded
python3 "$d/review.py"
```

For a fresh run on a quiet 2× Mac, use disposable trees for the two revisions above. Run `./scripts/prepare` then `cargo build --release --locked --features presentation-trace` in each and copy the release probes to separate files. For the diagnostic build, use a separate prepared tree at `a21a2cb84`. Run `git apply --unidiff-zero "$study/probe.patch"` there after preparation and before building. Set `study` to the absolute path of this folder. Keep the instrumented tree separate from app builds. From the current checkout with absolute probe paths and two new destinations, run the following.

```sh
python3 scripts/ordered_depth.py target/my-startup --startup --capture "$diagnostic"
python3 scripts/ordered_wheel.py target/my-product --capture "$before" "$after"
```

## Native button comparison

After the combined build we repeated the [Mac button comparison](../../../interaction/apple-27/confirmed-input/README.md) with fresh SwiftUI and Glassloom recordings, in light and dark. Each schedule ran four Brick reversals per appearance in each order. Each trial moved 48 steps out and 48 back. The second invocation reversed the two GPUI schedules. SwiftUI ran first in each appearance. The helper used local scripted wheel events. The clocks start at input and end at the first observed matching position in the corresponding stream.

| Order | Schedule | Window steps | Window median, ms | Window p95, ms | Metal steps | Metal p95, ms | Submissions |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Forward](buttons/forward/results.json) | SwiftUI | 749/768 | 17.767 | 23.964 | — | — | — |
| Forward | Standard GPUI | 767/768 | 27.487 | 34.255 | 768/768 | 40.318 | 2,796 |
| Forward | Input hint | 767/768 | 15.434 | 21.089 | 768/768 | 28.249 | 768 |
| [Reverse](buttons/reverse/results.json) | SwiftUI | 757/768 | 17.923 | 23.279 | — | — | — |
| Reverse | Standard GPUI | 767/768 | 27.921 | 34.075 | 768/768 | 40.362 | 2,841 |
| Reverse | Input hint | 766/768 | 15.373 | 20.916 | 768/768 | 28.361 | 768 |

All 48 trials returned correctly. The [forward](buttons/forward/order.json) and [reverse](buttons/reverse/order.json) audits found no regression in position order, ambiguous Metal timestamps or pending callbacks. With the input hint, window p95 was 12.0% and 10.2% lower than SwiftUI in the two runs. The standard GPUI schedule was slower. Metal confirmed the three hinted updates absent from the window samples. There is no corresponding Metal clock for SwiftUI. These results concern wheel movement over one button fixture. They do not establish touch latency, overall parity or a speedup caused by the startup change.

Run `./scripts/compare-button --presentation "$after"` and `./scripts/compare-button --presentation --reverse "$after"` to capture both schedules. Recheck the archived images, timelines and ordering with the measurement Python environment.

```sh
for order in forward reverse; do
    d="evidence/performance/metal/startup/buttons/$order"
    python3 scripts/verify-button-presentation.py "$d" --check-recorded
    python3 scripts/button_order.py "$d" --queue-only --check-recorded
done
```
