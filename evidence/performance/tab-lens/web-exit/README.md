# Leaving and returning to a Web tab row

When Reduce Motion is on, dragging off the row or over an unavailable tab returns the indicator to the selected tab. The [dock](../../../../ports/web/editor-dock.mjs) now uses the same measured slots for that fallback as for a valid preview. The actual drop target stays empty until re-entry. The dock still checks its bounds each frame and checks the release synchronously.

On macOS 27.3.1, [this grip test](../../../../site/scripts/test-tab-grip.mjs) compared `d35792268` with `3abfa352e` using synthetic touch, pen and mouse input at 390 and 820 CSS pixels, in both text directions. Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 all returned the same [counts](results.json).

| Per engine, 2,880 moves with Reduce Motion | Earlier | Revised |
| --- | ---: | ---: |
| Dock and button rectangle reads | 8,640 | 2,880 |
| Repaint requests during repeated moves | 0 | 0 |

The test checks preview geometry, highlight and selection before and after 60 movements 8 ms apart on a virtual clock. Only a valid re-entry commits. A four-pixel shift of the dock just before lift cancels that commit. The existing 576 lift decisions and 2,880 small movements during a stationary hold also passed per engine. These are work counts. Elapsed time, physical input and displayed frames remain unmeasured.

## Checking delayed input independently of the native rim fit

The [SwiftUI recordings](../../../interaction/apple-27/tabs/return/captures.json) contain 148 XCTest gestures from iPhone 17 and iPad (A16) simulators running iOS and iPadOS 27.3 (24C64) in light and dark appearances with standard motion. Each browser matched the recorded selection and callback expectations at ordinary delivery and with the handler stalled for up to 80 ms. The [paired check](compare.py) compares the same browser with and without that stall. It uses the 0.05 CSS pixel tolerance from the [clock test](../../../../site/scripts/test-tab-clock.mjs) for each rectangle coordinate.

| Per engine | Matched active lens | Inactive both times | Skipped during stall |
| --- | ---: | ---: | ---: |
| Press | 1,959 | 0 | 535 |
| Drag | 4,074 | 0 | 0 |
| Release | 1,426 | 1,341 | 539 |

Across the 7,459 active comparisons per engine, the maximum absolute coordinate difference was zero in Chromium, under 0.034 CSS px in Firefox and under 0.001 CSS px in WebKit. The backing plate matched at every comparable press and release. Drag samples record only the lens.

### Why the iPad release average is high

The [previous study](../web-grip/README.md) reported a 10.771 pt center error on delayed iPad turns. The same raw average remains. All 75 comparable release centers and widths in WebKit match their ordinary delivery values exactly. Another 54 of the 129 native fits lack a delayed Web pose. All ordinary and queued WebKit traces for both devices matched the earlier build after excluding the package identifier.

The [existing continuity check](../../../../scripts/measure-tab-drag.py) flags three light iPad fits. In [frame 6006](6006.webp), [frame 6007](6007.webp) and [frame 6138](6138.webp), the rim surrounds Pins. The optical fit placed its center at about 286 pt near Map. With those three fits set aside, the remaining 72 pairs have mean absolute errors of 1.999 pt in center and 4.184 pt in width. The [results](results.json) preserve both scores. The response curve is unchanged. The synthetic reduced-motion exits above have no matching native recording.

## Repeat

Run with the site dependencies and Playwright browsers installed. Set `recording` to one device folder containing both extracted appearances from the [turn study](../../../interaction/apple-27/tabs/turns/README.md#repeat-the-comparison). Repeat the replay commands for each device and browser.

```sh
set -e
work=$(mktemp -d)
git archive d35792268 ports/web shaders | tar -x -C "$work"
node site/scripts/test-tab-grip.mjs "$work/ports/web" --baseline
node site/scripts/test-tab-grip.mjs
browser=webkit
node site/scripts/replay-tab-input.mjs "$recording" "$browser" "$work/ordinary.json" --drag
node site/scripts/replay-tab-input.mjs "$recording" "$browser" "$work/delayed.json" --drag --queued
python3 evidence/performance/tab-lens/web-exit/compare.py "$work/ordinary.json" "$work/delayed.json"
```

To check the optical fits, run the same WebKit replays in the earlier checkout. Pass the ordinary traces to `scripts/measure-tab-drag.py` along with `--turns --guard-release --queued EARLIER_DELAYED CURRENT_DELAYED --json report.json`. Read `queue.phases.release` and `releaseGuard.queue.phases.release` together.
