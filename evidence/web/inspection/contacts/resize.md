# Resizing during a touch scroll

The [Soundings replay](../../../../site/scripts/inspect/scroll-scene.mjs) passed **14 configurations, 126 screenshots and 3,654 checks** on December 27, 2026. The host was an Apple M2 Max on macOS 27.3.1 (26C91) with Chromium 161.0.8219.4 and Web module `glassloom-91d8d0e3c28f2831`.

Chromium took over the pan with one `pointercancel`. The same touch remained active while the viewport shrank. Scroll anchoring changed the observed offset from 133 to 109 CSS px. The [chart](../../../../site/scripts/inspect/fixtures/scroll.mjs) and moving glass followed the new offset. Both buttons had zero pressure and neither fired. Cancelling the touch left the new offset intact. A reverse pan returned to zero and the next tap fired the moving button exactly once.

| Initial viewport | Resized viewport | Backing pixels | Fixed center | Moving center |
| --- | --- | --- | --- | --- |
| 390 × 520 at 2× | 342 × 472 | 684 × 944 | 171, 40 | 171, 127 |
| 402 × 874 at 3× | 354 × 826 | 1,062 × 2,478 | 177, 163 | 177, 304 |
| 820 × 1180 at 2× | 772 × 1132 | 1,544 × 2,264 | 386, 316 | 386, 457 |

Centers are in CSS pixels. The inspector derives them from viewport size and live `scrollTop`. It checks artwork and visible glass backing dimensions separately. Opaque rendering keeps the glass canvas hidden.

## Pixel checks

All **42 resize comparisons** matched pixel for pixel in the final run. Each configuration compared a forced repaint with the held frame, the cancelled frame and a second pair without CSS shadows. The [runner](../../../../site/scripts/check-inspection-contacts.mjs) captures the two normal frames consecutively, with shadow-free captures on either side. Removing shadows must leave the frame counter and scroll offset unchanged. Shadow-free pixels must match exactly. The complete image allows a one-level channel difference.

The separate `wheel-overlap` case initially exceeded this limit on Metal at 3×. One capture differed at 1,171 pixels inside the two overlapping CSS shadows. The largest difference was two levels. The shadow-free images matched exactly. [Waiting for the restored shadows to settle](shadows/README.md) resolved the discrepancy in the complete hardware and software suites.

The [regression tests](../../../../site/scripts/test-inspection.mjs) reject a scaled copy of the old chart even when all coordinates agree. They also reject a missing `touchcancel` even when the pointer was cancelled and the recovery tap worked.

## Repeat the checks

Follow the [browser setup](../../../../docs/agent-inspection.md), then run from the repository root.

```sh
node site/scripts/inspect.mjs run scroll/soundings --scenario touch-resize --capture frames --viewport 390x520
node site/scripts/check-inspection-contacts.mjs --scenario touch-resize
node site/scripts/check-inspection-contacts.mjs --scenario touch-resize --hardware
node --test site/scripts/test-inspection.mjs
```

The hardware run confirmed Apple Metal across both larger viewports, appearances and motion settings (2,120 checks). The other six runs used the short viewport and tablet with software rendering requested for WebGPU and WebGL 2, plus opaque fallback (1,534 checks). These settled screenshots use browser-routed emulated touch. Physical touch, Safari, display cadence and visual agreement with SwiftUI during rotation remain unverified.
