# Browser input, tab selection and nested scrolling

## Tab drags after the reversal change

On the same hardware and browser as the previous run, `glassloom-92b4eda1a504fc45` passed [reversal](turn/drag-reverse.json), [switch](turn/drag-switch.json) and [cancellation](turn/drag-cancel.json). The 24 runs, 104 frames and 2,040 checks matched the previous results, including the widths at the four switch checkpoints. For the interval between checkpoints, compare [both pauses on iPad](../../../interaction/convergence/search-web/tablet/drag/timed/README.md).

## Tab drags after the hold changes

Chromium 161.0.8219.4 replayed the editor’s [reversal](hold/drag-reverse.json), [switch](hold/drag-switch.json) and [cancellation](hold/drag-cancel.json) on `glassloom-7bc8dc7574fb4452` with Apple M2 Max hardware WebGPU. Each path ran at 402 × 874 and 820 × 1180 in light and dark appearances, with and without reduced motion. All 24 replays passed 2,040 checks across 104 frames. These browser inputs check feedback and selection. The [SwiftUI comparisons](../../../interaction/convergence/search-web/tablet/drag/README.md) separately measure the moving outline.

From the repository root, repeat the three paths on a machine with hardware WebGPU.

```sh
for scenario in drag-reverse drag-switch drag-cancel; do
  node site/scripts/check-inspection-contacts.mjs --hardware --scenario "$scenario" || break
done
```

## Earlier scroll and selection checks

The [expanded suite](shadows/README.md) adds [resize during a live touch](resize.md) and checks that restored CSS shadows have settled before the scroll comparison. The original seven-scenario results follow.

On December 27, 2026, an Apple M2 Max running macOS 27.3.1 and Chromium 161.0.8219.4 replayed the [shipped editor](../../../../ports/web/example/editor.html) and a [scroll fixture](../../../../site/scripts/inspect/fixtures/scroll.mjs) with the same Glassloom 0.3 modules, `glassloom-91d8d0e3c28f2831`. The fixture lives only in the development inspector. The editor uses the packaged HTML and JavaScript.

## Replay results

The [contact runner](../../../../site/scripts/check-inspection-contacts.mjs) exercised seven scenarios in each configuration. All 98 replays passed 9,778 checks across 532 captured frames. All 42 standard screenshots of scrolled scenes matched their forced repaints pixel for pixel in the final run. All 42 pairs with shadows suppressed matched too. The wheel scroll scheduled one update per run before the diagnostic repaint.

| Rendering path | Configurations | Replays | Frames | Checks | Exact full repaints |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Confirmed Apple Metal WebGPU](metal.json) | 8 | 56 | 304 | 5,624 | 24/24 |
| [Software WebGPU, WebGL 2 and opaque fallback](software.json) | 6 | 42 | 228 | 4,154 | 18/18 |

Hardware used 402 × 874 at 3× and 820 × 1180 at 2×, each in light and dark with both motion preferences. The other paths used 390 × 520 at 2× in light with standard motion and 820 × 1180 at 2× in dark with reduced motion. SwiftShader was requested for software rendering. Only the hardware path verifies the active canvas device. These tests inspect settled checkpoints, without measuring refresh cadence.

## Nested scrolling

Compare the [original renderer](before.png) and [corrected renderer](after.png) after a 250 CSS px wheel scroll. A scrolling button passed under a fixed button. Both hit boxes ended at y = 80. The old glass stayed at y = 330, leaving an empty capsule halfway down the screen. The pinned button correctly received the click in both builds.

The [measurements](comparison.json) use a 390 × 660 light viewport at 2× on Apple Metal. To isolate the change, the old run substituted only `ports/web/surface.mjs` from `61bb4c480` in an in-memory build. Repainting with a new artwork key yielded the same reference PNG for both versions.

| Measurement after scrolling | Before | After |
| --- | ---: | ---: |
| Offset used to paint the chart, CSS px | 0 | 250 |
| Center of the moving glass, CSS px | 330 | 80 |
| Pixels different from a fresh draw | 1,027,475 | 0 |
| Largest 8-bit channel difference | 159 | 0 |

The large pixel count includes the chart behind the buttons. A [second test with fixed artwork](geometry.json) isolates the glass alone. On WebGPU and WebGL 2 with software rendering requested, a 30 px nested scroll left 36,272 differing channels. Changing padding or the border left 15,287 and 18,795 differing channels. After the fix, all seven changes scheduled one update each, matched a forced render and reused the single background paint. The [overlay regression](../../../../site/scripts/test-overlay-consumer.mjs) also exercises content changes inside a fixed outer border. It observed zero draws during the stationary checks.

### Checking shadow variation

A dark tablet run first showed 916 pixels differing by one channel level near the overlapping capsules. It happened on a solid fallback too. In three repeats on each of software WebGPU and opaque rendering, removing the CSS shadow eliminated the difference. Keeping both buttons on stable compositing layers also gave three exact repeats per path. A later 3× hardware run still had a one-level difference at 2,331 pixels.

The inspector keeps both normal PNGs. It also takes a second pair with only the CSS box shadows removed, confirming the scene did not redraw or scroll between each pair. Glass, text and artwork in that comparison must match exactly. For the complete image a channel difference greater than one fails the replay. A one-level difference is still recorded in the result and makes `matchesFresh` false. The explicit repaint is a diagnostic step, excluded from automatic update counts.

## Grouped tabs in Field Notes

In [the crossed state](tabs-crossed.png), the finger is over Preview. The keyboard focus ring and selected panel remain on Edit. [After release](tabs-final.png), Preview receives focus and selection. The [trace](tabs.json) records one selection change, browser-delivered touch, two 128 × 48 hit areas and a lens that grows to 154.85 CSS px across the phone bar. The editor also exercises reversal, system cancellation and ArrowRight followed by Home. Returning or cancelling must leave the original panel selected with zero intermediate selection changes.

The inspector reads only the two registered tab nodes in Chromium's accessibility tree. Their names, focus and selection must agree with the DOM. The visible panel relationship must be exposed. Both panel links must remain intact in the DOM even when the accessibility tree omits the hidden panel. These checks cannot verify VoiceOver output.

## Comparing to the SwiftUI ScrollView

Xcode 27.3 (27C47) ran the first 24 contacts of the [SwiftUI handoff test](../../../../reference/interaction/TouchTests.swift) on iPhone 17 and iPad A16 simulators with iOS and iPadOS 27.3 (24C64). Both used portrait, light and dark appearances, standard motion, contrast and transparency. A temporary copy stopped before the later stepper loop. The application and button gestures were unchanged. All four runs passed with 96 contacts, 60 actions and 1,168 sampled widths.

| Requested hold before a 148 pt stroke | iPhone at lift | iPad at lift | Web after settling |
| --- | ---: | ---: | ---: |
| 80 ms | 138 pt | 130.5 pt | 133 CSS px |
| 720 ms | 138 pt | 138 pt | 133–135 CSS px |

The [simulator report](apple-summary.json) shows no activation during any of the eight upward strokes. Each downward reset returned to the top before a successful recovery tap. The fixed button accepted both rapid taps. The scrolling twin skipped the second at XCTest gaps below 0.02 ms. That finding does not establish a debounce period for ordinary taps.

The [iPhone](iPhone-holds.png) and [iPad](iPad-holds.png) sheets show fixed and scrolling buttons at rest, during a hold and after release. Across 12 isolated holds, the optical width was 122–122.33 pt at rest, 137–138 pt at peak and 119–120 pt during recoil. The [centerline height](apple-height.json) rose from 50.33–51 pt to 57–57.5 pt. The sampling threshold was a 28-level maximum channel difference from the uniform background. See the [original study](../../../interaction/apple-27/handoff/README.md) for the measurement method.

The Web fixture uses a 122 × 50 CSS px face over a patterned chart. At first movement after a long hold it measures 138 CSS px wide, or 122 with reduced motion. Chromium cancels pointer delivery when the browser takes over scrolling. The SwiftUI contacts ended in a finger lift. These captures compare the outcome, with different native scroll arbitration, backdrop, input timing and measurement units. Physical touch, screen readers, interrupted resize and actual input-to-display latency remain open.

## Reproduction

Follow the [setup guide](../../../../docs/agent-inspection.md#first-replay). Run the following from the checkout root. The hardware batch requires a confirmed non-fallback GPU. The full SwiftUI scripts include the later stepper contacts.

```sh
npm --prefix site run test:inspect
node site/scripts/check-inspection-contacts.mjs --hardware
node site/scripts/check-inspection-contacts.mjs
node site/scripts/inspect.mjs run scroll/soundings --scenario wheel-overlap --viewport 390x660 --adapter hardware --capture frames
node site/scripts/inspect.mjs run editor/views --scenario drag-switch --viewport 390x660 --adapter hardware --capture frames
scripts/compare-touch --handoff iPhone
scripts/compare-touch --handoff iPad
```

The development ZIP built twice with SHA-256 `e928aafde6cae01336c9da936cb601a641ff348b2f8ea7c7fdc0c5aa491dfcf1`. All 80 checksums matched. The extracted standalone and React consumers passed Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2. React exercised WebGPU, WebGL 2 and solid controls in Chromium and solid controls in the other two. The [toolbar test](../../../../site/scripts/test-editor-consumer.mjs) caught a stale menu label that could invoke a replacement command during focus return. Renaming a command now refreshes the visible menu, and activation rechecks the name before dispatch.
