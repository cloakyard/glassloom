# Which display clock delivered each update sooner?

**Keep the existing GPUI clock.** Neither Core Animation preference improved update-to-display p95 in any of 16 matched comparisons per preference. Both improved the regularity of the 60 Hz stream on this Mac. The 120 Hz experiments missed five distinct updates. All 48 runs exceeded the one-refresh latency budget.

## Results

Every cell includes eight windows. The timing columns give medians of the individual window p95s, in milliseconds. GPU time covers the command buffer of the first displayed drawable for each update. Post-GPU time runs from command completion on the GPU to the drawable's presentation timestamp. These quantiles come from different samples and cannot be added.

| Rate requested | Driver | Displayed | GPU | Post-GPU | Update to display | Estimated missed slots |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 60 Hz | CVDisplayLink | 960/960 | 1.724 | 28.205 | 35.559 | 90 |
| 60 Hz | Metal preference 1 | 960/960 | 1.708 | 38.981 | 41.614 | 0 |
| 60 Hz | Metal preference 2 | 960/960 | 1.688 | 38.968 | 41.610 | 0 |
| 120 Hz | CVDisplayLink | 960/960 | 2.120 | 30.184 | 38.895 | 0 |
| 120 Hz | Metal preference 1 | 959/960 | 2.058 | 38.592 | 41.600 | 1 |
| 120 Hz | Metal preference 2 | 956/960 | 2.045 | 38.532 | 41.599 | 4 |

All 5,760 measured updates were submitted. The 5,755 displayed updates each exceeded one requested period. The [one-frame](reverse-1920-shared-120-1.json) and [two-frame](reverse-1920-shared-120-2.json) preferences lost one and four distinct updates respectively in the reverse-order shared 1080p runs at 120 Hz. Every submission had a presentation callback, including the five with zero presentation timestamps. All 3,835 first presentations on the experimental path used the exact drawable provided by the driver. No measured submission required a fallback. All windows stopped submitting during the final idle second.

The slot estimate counts long gaps between first presentations, relative to the requested cadence. It can grow when all distinct updates are displayed. The requested rate does not fix the panel's actual refresh rate. Preference 1 and preference 2 request [Core Animation frame latency](https://developer.apple.com/documentation/quartzcore/cametaldisplaylink/preferredframelatency). Both use the native callback on the main run loop and present through the same command buffer path as the control.

## Conditions and reproduction

On December 27, 2026, one optimized 0.3 probe from `e94c081d3` moved a photograph under 24 stationary controls. The Apple M2 Max ran macOS 27.3.1 (26C91), driver 363.5.5. The 3456 × 2234 screen reported a 120 Hz maximum. All runs used light appearance, 2× scale, standard contrast and transparency, synchronized triple buffering and standard pacing. The 4K drawable extended beyond the physical screen. Each window discarded 24 warm-up updates and measured 120. The second half reversed both workload and driver order. A pause between the final two windows occurred outside their sampling intervals.

Follow the [Mac instructions](../../../../docs/integration.md#compare-mac-display-links) to repeat the experiment. Inspect the [48 runs](results.json) and [ordered probe and trace hashes](captures.json). Regrade archived data without a GPU from the repository root.

```sh
python3 scripts/metal_link.py evidence/performance/metal/display-links --check-recorded
```

The [separate wheel experiment](../layer-reuse/README.md) exercised explicit AppKit hints. This clock comparison issued none. These traces do not time a SwiftUI app, physical input or scanout.
