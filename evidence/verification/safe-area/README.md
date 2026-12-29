# Keeping rows aligned when a pinned bar changes size

Open a horizontal list in right-to-left order. Center item 8, increase the width of the leading bar from 44 to 76 pt and grow the trailing bar from 44 to 68 pt. In the [SwiftUI window](swiftui/rtl-expanded.png) item 8 moves 24 pt to the right. In the old Web implementation it moved 32 pt to the left. The difference was the entire 56 pt change in width.

The [Web reader](../../../ports/web/collections.mjs) now preserves the physical scroll position from the left when a mirrored pane is already scrolled. At the first item it keeps the logical start pinned. Explicit jumps, data edits and focus recovery retain precedence. The [soft edge](../../../ports/web/surface.mjs) also uses local lengths for scroll depth and bar size. Previously an ancestor that doubled the displayed size could halve the effect during a short scroll.

## What matched

The [reference](../../../reference/interaction/SafeArea.swift) ran on December 29, 2026 with Xcode 27.3 on an Apple M2 Max running macOS 27.3.1 (26C91). The active 424 × 320 pt SwiftUI window contained a vertical and a horizontal ScrollView. Both had safeAreaBar controls at each end. Scale was 2×. Increase Contrast, Reduce Motion and Reduce Transparency were off. The [light sequence](swiftui/ltr.json) reads left to right and the [dark sequence](swiftui/rtl.json) reads right to left. AppKit mouse events targeted only the reference window. SwiftUI recorded the name of each control invoked.

The [Web replay](../../../site/scripts/test-safe-area.mjs) ran both sequences in Chromium 161, WebKit 27.2 and Firefox 162. The glass study uses SwiftUI glass buttons. For layout measurements, both implementations switch to opaque labeled buttons to isolate the layout from the material. Web inputs were routed mouse clicks in light mode and emulated taps with reduced motion in dark mode. Each pane sits inside another scrolling container. Every jump had to leave the outer scroll position intact.

| Measurement | [Before](before.json) | [After](after.json) |
| --- | ---: | ---: |
| Reserved rows and bar backgrounds within one sRGB channel level of SwiftUI | 63/72 | 72/72 |
| Largest row position error on the paired states | 56 pt | 0 pt |
| Largest position error across 192 intermediate resizes and reversals | 48 px | 0 px |
| Correct activation under the four bar centers | 384/384 | 384/384 |
| Named buttons reached by keyboard and activated with Enter | 24/24 | 24/24 |
| Soft fades with matching opacity through 0.5×, 1× and 2× CSS transforms | 48/216 | 216/216 |
| Largest difference in fade opacity on the 0–255 scale | 104 | 0 |

The paired pixel check covers 12 settled positions per appearance. It excludes label ink, focus rings, bar margins and a 1 pt separator strip. Four additional states check geometry and input during style changes. The reversal test moves the outer container while changing the two insets in fixed steps. The fade check compares alpha scanlines for the same local depth as the scroll reverses, plus reduced transparency, hidden edges and hard-layer routing. Those two tests check consistency within the browser. They do not measure presentation timing.

## First edge observations

With regular transparency enabled, the [soft](swiftui/ltr-soft.png) and [hard](swiftui/ltr-hard.png) SwiftUI frames differed on 215 of 640 sampled pixels 6 pt inside the vertical strip in light mode, and 214 in dark mode. Restoring the soft treatment reproduced its scanline exactly. The requested hidden sample also matched the soft sample there. It cannot serve as a bare color reference. On the horizontal strip the four samples were identical at the same distance from the edge. These observations are specific to this window and modifier order. The [follow-up study](edges/README.md) measures both edge treatments over 108 native frames and describes the Web safe-area profile. Physical touch, screen reader speech, fractional bar sizes and continuous native timing remain open.

## Reproduce

Run from the repository root after installing site dependencies and Playwright browsers. The first command compares the checkout against the saved SwiftUI windows. The next two capture and use new light and dark windows on macOS 27 with Screen Recording permission. Keep the windows active while capturing.

```sh
node site/scripts/test-safe-area.mjs
scripts/capture-safe-area target/safe-area-native
node site/scripts/test-safe-area.mjs ports/web target/safe-area-native
```

For an extracted Web preview pass the module directory containing `collections.mjs` as the first argument. For the earlier behavior use the module directory from commit `0c7fda42b` and append `--baseline`. Baseline mode records the positional and fade differences while still requiring working bar actions and keyboard navigation.
