# Settling overlapping shadows

The first full run after the [capture fix](../../../../../site/scripts/inspect/scroll-scene.mjs) passed **112 replays and 13,816 checks across 658 screenshots**. All 56 normal scroll comparisons, 56 shadow-free comparisons and 14 resize comparisons before touch cancellation matched fresh pixels exactly. Each wheel scroll scheduled one automatic update.

| Path | Replays | Screenshots | Checks | Exact normal pairs |
| --- | ---: | ---: | ---: | ---: |
| [Apple Metal WebGPU](metal.json) | 64 | 376 | 8,000 | 32/32 |
| [Software renderers and opaque fallback](software.json) | 48 | 282 | 5,816 | 24/24 |

On December 27, 2026, the same Apple M2 Max ran both matrices on macOS 27.3.1 (26C91) with Chromium 161.0.8219.4 and `glassloom-64e6fbbd5caeb8aa`. The hardware run verified the active canvas used Apple `metal-3`. The software run requested SwiftShader for WebGPU and WebGL 2. These checks use browser-routed wheel, keyboard and emulated touch input. They do not measure display cadence or physical input.

## Isolating the difference

At 402 × 874 CSS px and 3×, two buttons overlap after a 250 px scroll. The inspector temporarily suppresses their CSS shadows to compare the underlying glass, text and chart. Immediately after restoring those shadows, Chromium could report the original style while the rendered pixels were still changing.

The [stationary probe](probe.json) used the same fixture with `glassloom-ed5617ad3691f041` in dark appearance with reduced motion. Both centers stayed at (201, 187), the scroll offset stayed at 250, and Glassloom's counters stayed at four frames and two chart paints. The probe took 12 pairs per condition in a 182 × 120 CSS px crop. It changed only CSS shadow visibility between trials and never requested a glass repaint.

| Visible shadows | First capture | Pairs with differences | Changed pixels per mismatch | Largest channel difference |
| --- | --- | ---: | ---: | ---: |
| None | Immediate | 0/12 | 0 | 0 |
| One | Immediate | 9/12 | 563 | 1 |
| Two | Immediate | 11/12 | 661 | 2 |
| Two | Settled | 0/12 | 0 | 0 |

Compare the [plain crop](plain.png), [immediate frame](immediate.png) and [settled frame](settled.png). Their SHA-256 hashes match the probe's plain reference and first two-shadow pair. All 661 differing pixels were in the shadows. A full-viewport capture reproduced the same difference in that region. Timing varies across runs, so the diagnostic records immediate differences without requiring one.

The inspector now waits for four matching observations across browser animation frames after restoring shadows, just as it does for a forced repaint. The original measurement remains the checkpoint guard. A late update therefore fails the capture. The [regression test](../../../../../site/scripts/test-inspection.mjs) checks the wait and one screenshot per stage. The complete image still allows a one-level channel difference, and the shadow-free image still requires an exact match.

## Reproduce

Follow the [browser setup](../../../../../docs/agent-inspection.md), then run from the checkout root.

```sh
node site/scripts/check-inspection-shadows.mjs
node site/scripts/check-inspection-contacts.mjs --hardware
node site/scripts/check-inspection-contacts.mjs
node --test site/scripts/test-inspection.mjs
```
