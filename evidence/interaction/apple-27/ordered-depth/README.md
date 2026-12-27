# Slider response on the Mac display queue

With ordinary app callbacks and three Metal drawables, the slider crossed a requested half-step in **13.46 ms** after the [slider began requesting a frame](../../../../crates/glassloom/src/slider_control.rs), down from 37.05 ms. In the same series SwiftUI took 19.93 ms. A second comparison measured 14.00 ms for direct movement and 15.21 ms for smooth tracking. Smoothing kept the thumb closer to the native position during the drag.

These are medians for recorded windows on one Apple M2 Max. A visible change in a window stream can precede physical presentation. The [separate Metal measurements](../../../performance/metal/ordered-depth/README.md) still exceed the release latency budget.

## Compare the recordings

From the repository root, run the following with the Python evidence dependencies installed. Open `target/slider-response.html` in a browser. The [viewer](review.py) checks the measurements again and embeds the lossless 2× crops. It works offline.

```sh
python3 evidence/interaction/apple-27/ordered-depth/review.py
```

Choose **Redraw** to compare ordinary app callbacks before and after automatic scheduling. The SwiftUI reference comes from the second series. Each build's error measurements below use its own reference. Choose **Tracking** to compare the direct and smooth controls from the third series. In this view the queue depth selector changes the smooth window only. Switch appearance and pass to see the individual recordings. Each row shows the latest actual frame by the selected time relative to that window's first command in the phase. No frames are synthesized.

## Direct drags

Both builds use the same ordered queue. In the [first series](slider/results.json), the host could request an earlier frame after changing the binding. The [second series](automatic/results.json) adds a request inside the slider after a changed drag callback. An application can keep its existing request. The queue can combine the two. The delay improved in all four matched appearances and passes at each depth with the ordinary callback.

| Window | Drawables | Before, ms | Automatic, ms | Center error before → after, pt | Width error before → after, pt |
| --- | ---: | ---: | ---: | ---: | ---: |
| SwiftUI | Native | 19.77 | 19.93 | — | — |
| Ordinary callback | 3 | 37.05 | 13.46 | 8.283 → 4.803 | 0.438 → 0.392 |
| Extra host request | 3 | 14.63 | 13.14 | 4.796 → 4.949 | 0.384 → 0.388 |
| Ordinary callback | 2 | 28.19 | 14.74 | 5.756 → 4.297 | 0.382 → 0.389 |
| Extra host request | 2 | 13.57 | 14.45 | 4.766 → 4.400 | 0.373 → 0.387 |

The recordings use `normal` and `double` for ordinary callbacks and `layer` and `both` for extra requests. The latter two accepted or combined every host request at both depths. The refusal counter measures only the host's explicit calls. The first SwiftUI series observed 104/104 crossings. The second observed 103/104, with one missing on the second light pass. All Glassloom rows observed every crossing. The table retains small regressions, including the width difference for two drawables.

## Smooth tracking

The [third series](smooth/results.json) used the same optimized application as the second. A frame counts as intermediate when its center is more than 0.75 pt from the commanded grid during the fast drag or either leg of the reversal. That threshold allows for raster differences. Direct tracking follows discrete input coordinates. Smooth tracking eases between edits while publishing the same binding values immediately.

| Window | Drawables | Delay, ms | Center error, pt | Width error, pt | Intermediate frames |
| --- | ---: | ---: | ---: | ---: | ---: |
| SwiftUI | Native | 20.18 | — | — | 147/181 |
| Direct | 3 | 14.00 | 4.239 | 0.388 | 0/156 |
| Direct with extra host request | 3 | 14.70 | 4.615 | 0.410 | 0/157 |
| Smooth | 3 | 15.21 | 3.893 | 0.394 | 129/160 |
| Smooth | 2 | 22.66 | 5.401 | 0.345 | 152/178 |

All five observed 104/104 crossings. Three-drawable smoothing produced the lowest center error and an intermediate fraction of 80.6% against 81.2% in SwiftUI. The two-drawable smooth slider had the closest average width and the highest delay. Faster arrival can also put the thumb ahead of SwiftUI. These results support keeping three drawables as the default and offering [smoothing](../../../../docs/integration.md#add-a-glass-slider) separately.

## Where the thumb leads or lags

The [direction check](direction.json) uses the same 20 positions per moving leg per recording as the center score. Each window is sampled at equal fractions of the time from the first to the last command in that leg. The sign follows the direction of the commands, so positive means farther along than SwiftUI and negative means behind. Opposite signs can cancel in a signed mean. The table includes mean absolute error separately. All units are points. Each cell covers 80 paired samples from the third series.

| Gesture | Direct, 3 signed | Smooth, 3 signed | Smooth, 2 signed | Direct, 3 absolute | Smooth, 3 absolute |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fast drag | +2.09 | −0.90 | −4.32 | 3.68 | 3.45 |
| Outward | +1.18 | −3.80 | −5.12 | 4.19 | 4.81 |
| Back | +2.70 | −1.50 | −3.16 | 4.84 | 3.42 |

With three drawables, smoothing helped most on the return. The outward leg got worse. Two-drawable smoothing trailed the native center on average in every leg. A single timing adjustment across all paths could hide that difference. Repeat the outward stroke and reversal at controlled refresh rates before changing the shared response.

## Scope and reproduction

On December 27, 2026, macOS 27.3.1 (26C91), Xcode 27.3 (27C47), the fixture sent local scripted mouse events to focused 2× windows with standard contrast, transparency and motion. Each series reversed launch order across light and dark and again on the second pass. The two Rust revisions ran in sequence. Load and event timing can vary across launches.

The [grader](../../../../scripts/verify-slider-tracking.py) finds the first observed halfway crossing within 100 ms of each of 26 commands per window. The reversal starts after the observed peak. Unobserved crossings have no timing estimate. The delay is the median of four window medians. Center error averages absolute differences at the first 20 sample times of each of three moving legs. Width uses the [shared motion score](../../../../scripts/verify-slider-motion.py). All 48 Glassloom windows delivered 45 changes each, including the rounded second press, for **2,160 edits**. All 60 windows finished at 5,000 with a centered 19 pt thumb. The independent final screenshots agreed with the final streams.

```sh
study=evidence/interaction/apple-27/ordered-depth
python3 scripts/verify-slider-tracking.py "$study/slider" --check-recorded
python3 scripts/verify-slider-tracking.py "$study/automatic" --check-recorded
python3 scripts/verify-slider-travel.py "$study/smooth" --check-recorded
python3 "$study/direction.py" | diff -u "$study/direction.json" -
```

For a new comparison, build the first probe from `14e1978e0` and the second from `e5f9460d3` in separate checkouts. Keep the foreground window unobstructed. Use the current graders for both. Run the travel command only with the second probe.

```sh
./scripts/prepare
cargo build --release --locked --features presentation-trace
probe="${CARGO_TARGET_DIR:-target}/release/glassloom-probe"
./scripts/compare-slider-motion --tracking "$probe"
./scripts/compare-slider-motion --travel "$probe"
```

| Probe | SHA-256 |
| --- | --- |
| First | `1fa6eb92a008d94bd6893a2f3ec508e0934dc7a52e1af8b6e78d4e449349f884` |
| Second | `b809711a7ac3928669ed18d7e685c35a16cb04a57038fc4444a597a933cd094c` |

Still open are physical input, display scanout, reduced motion, rapid live resize, competing animations and cancellation while a drawable is outstanding. The [simulator touch recordings](../slider-retaps/README.md) address a separate interaction.
