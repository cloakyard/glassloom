# Quick SwiftUI tab taps on iPad

**All 12 taps showed a wider rim followed by compression below the
destination width.** The widest observed frame came 98–145 ms after
release. The narrowest later frame came 314–398 ms after release. The
table gives the medians of the four observations per route. Tied extrema
use their first observed time.

| Route from Map | Center travel | Target width | Peak excess | Peak after up | Later shortfall | Low after up |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Routes | 76.25 pt | 86.5 pt | 28.25 pt | 122 ms | 6.5 pt | 360 ms |
| Saved | 159.25 pt | 80 pt | 31.88 pt | 100 ms | 11 pt | 345 ms |
| Destinations | 98 pt | 130 pt | 32.75 pt | 139 ms | 9.5 pt | 353 ms |

Routes and Saved shared a fixture. More than doubling travel coincided
with about 13% more peak expansion and 69% more compression. The
Destinations fixture reached the largest median expansion at an
intermediate distance. Both slot width and travel changed. The results
cannot isolate distance as the cause or establish a linear scaling rule.

## Inputs and limits

The [native data](taps.json) come from SwiftUI on the iPad A16 simulator,
iPadOS 27.3 (24C64), 820 × 1180 pt, 2×, light and dark, Reduce Motion
off. XCTest tapped once for about 67 ms. Each trace contains a down and
an up at the same coordinates. We used gestures 1 and 5 on Map, Routes,
Saved and gesture 1 on Map, Destinations, Pins. All start on the 66 pt
Map slot. The narrowest destinations, Map and Pins, are excluded because
their compressed rim can fall below the detector's minimum width.

The [scanner](scan.py) pairs the first frame bearing each native release
stamp with that stamp's fixture clock. It uses the existing
[marker reader](../../../../../scripts/compare-tabs) and
[optical rim detector](../../../../../scripts/measure-tab-press.py)
unchanged. The detector measures both curved edges without a predicted
lens position. Of 254 release samples, 243 had an identifiable rim.
Missing stamps and ambiguous rims retain their clock with null bounds.
These are optical estimates from simulator video. Unseen extrema,
physical latency and the final return after the 400 ms probe remain open.

The target rectangles are XCTest window coordinates in points. Down and
up `seconds` and `delivered` retain event and delivery clocks relative
to touch onset. Each release `elapsed` is in seconds from delivery of
the up event. Each `center` is a horizontal window position in points.

To repeat from the checkout with the four local movie archives, use
Python, NumPy, Pillow, FFmpeg and FFprobe. The retained JSON can also
drive a replay without the source recordings.

```sh
dir=evidence/interaction/convergence/desktop/ordinary
python3 "$dir/scan.py" target/touch-comparison.{3CLhmj,7HMljD,6hoFDI,iH9I2H} > target/ordinary-taps.json
cmp "$dir/taps.json" target/ordinary-taps.json
```

## Web replay

The same touch response drives ordinary tab changes and [returns from
Search](../../search-web/tablet/README.md#full-landing-and-recovery).
A quick tap lets the lens finish widening after release. It then
compresses and comes back to the target width. Re-gripping during either
phase carries the visible outline into the new press.

The [before and after report](web.json) compares the transformed CSS
face with 243 visible SwiftUI rims. Each route contributes 81 readings.
The table gives mean absolute differences in points for Chromium 161
on macOS 27.3.1, with 1 CSS pixel per point. WebKit 27.2 and Firefox
162 gave means within 0.01 pt. The 12 traces informed the response, so
these measurements describe the fit to the calibration set.

| Route | Center before | Center after | Width before | Width after |
| --- | ---: | ---: | ---: | ---: |
| Routes | 1.95 | 1.51 | 11.32 | 2.08 |
| Saved | 4.90 | 2.54 | 14.36 | 3.32 |
| Destinations | 3.31 | 2.50 | 13.34 | 3.44 |
| All | 3.38 | 2.18 | 13.01 | 2.95 |

**The worst center error increased.** At the first sample of the
dark Saved tap in capture `7HMljD`, 29.2 ms after up, SwiftUI was at
449.5 pt. Chromium moved from 460.46 to 465.16 px. The largest width
error fell from 33.53 to 11.18 pt. Each report identifies the capture,
appearance, gesture, stamp and both positions for every maximum. The
face is measured before clipping. The shader, presentation latency and
actual pixels require separate checks.

The [replay](../../../../../site/scripts/test-tab-landing.mjs) drives a
packaged Web dock at the recorded contact, delivery and frame times.
It also catches the lens at 115, 350 and 480 ms, skips intervening frames
in a mirrored run and checks that re-grip changes neither center nor
width by 0.1 px. The test covers touch jitter through 5 px, takeover at
7 px, a cancelled tap, direction changes, disabling a tab, switching by
keyboard, Reduce Motion and a fixed release period. It checks selection,
final position and pending callbacks after settling.

With the site’s Playwright dependencies installed, run the first command
from the repository root. To compare the packaged build with
`glassloom-ba4d20d544de8c85`, set both paths to extracted Web folders.

```sh
node site/scripts/test-tab-landing.mjs
GLASSLOOM_WEB_PACKAGE="$NEW_PACKAGE" node site/scripts/test-tab-landing.mjs \
  --compare "$OLD_PACKAGE" target/tab-landing.json
```

### Catching a held switch

The [held Search comparison](../../search-web/tablet/hold/release/README.md) uses an 81 pt target. An ordinary tab can be wider. On a 128 px target in Chromium, pressing again 125 ms after lifting a 300 ms hold changed the width from 118.54 to 124.10 px on the same tick. The first press allowed more inward motion than the second press could inherit.

The dock now preserves the compressed width when a new press takes over. The replay covers widths of 49, 81, 100, 128 and 155 px at 60, 100, 125, 150 and 240 ms after lift. Each runs twice, once at 120 Hz and once mirrored without intermediate paints. On `glassloom-577840400288fb5c`, all 150 cases across Chromium, WebKit and Firefox on macOS 27.3.1 kept the center and width within 0.1 CSS px. These are synthetic touch continuity checks. They do not compare the five sizes with native optics.

### Changing input while the tab returns

A mouse press on Guide 120 ms after a 100 ms touch abruptly narrowed the moving lens by 27.16 CSS px in Chromium. Switching between mouse and pen also changed its height. The [dock](../../../../../ports/web/editor-dock.mjs) now carries the raised shape through the second press. The new pointer owns tracking immediately. A mouse lets the plate finish falling while touch or pen can raise it again. Once the lens settles, the next press takes the new device’s shape.

The [paired results](handoffs.json) compare `glassloom-a76b965ed64a379d` and `glassloom-c7514e2def17c498`, which differ only in the dock module. The [landing test](../../../../../site/scripts/test-tab-landing.mjs) on macOS 27.3.1 used synthetic pointer events, light appearance, 820 × 1180 CSS px at 2× and a controlled clock. Each route ran in both layout directions with targets of 49, 81 and 128 px. The mirrored cases skipped intermediate frames. A mouse started on the selected tab. Touch and pen started by switching to Guide.

| Input change | Cases | Previous maximum center / width / height step in CSS px | Revised maximum step |
| --- | ---: | ---: | ---: |
| Touch to mouse | 24 | 27.27 / 27.17 / 5.83 | 0 |
| Mouse to touch | 24 | 0.01 / 13.35 / 7.47 | 0 |
| Pen to mouse | 24 | 5.91 / 14.91 / 5.09 | 0 |
| Mouse to pen | 24 | 0.01 / 13.35 / 7.47 | 0 |

At the same animation time, all 96 changes preserved the transformed face and plate lift in Chromium 161, WebKit 27.2 and Firefox 162. Each case checked pressure during a one-second hold, cancellation, fresh press, selection and idle callbacks. The 243 original and 227 independent SwiftUI release samples retained their error scores. This test measures CSS geometry before clipping. Physical input, display timing and native comparisons for the mixed gestures remain open. The [early tap discrepancy](../../search-web/tablet/landing/early.md) still needs synchronized input and presentation timestamps.

### Starting the drag one millisecond later

The default wide dock starts contracting 227.5 ms after the initial press. A drag starting just before this point used to discard the wave. A drag starting just after it kept the whole wave. Delaying an otherwise identical swipe by 1 ms could move the center by **20.27 px** and change width by **17.92 px**. The dock now blends the two responses over half a press period. The first drag sample determines how much momentum carries through the stroke.

The [replay](../../../../../site/scripts/test-tab-landing.mjs) starts the drag at 227 and 228 ms after a touch on the first of four tabs. It moves 8 px to take control, then another 154 px over 300 ms at 120 Hz. In Chromium, WebKit and Firefox on macOS 27.3.1, the largest differences across both layout directions fell to 0.32 px for center and 0.33 px for width, rounding up to hundredths. The previous and current modules were `glassloom-577840400288fb5c` and `glassloom-7bc8dc7574fb4452`. Each release selected the third tab once. Each cancellation left the original selection unchanged.

The automated check also straddles the start and end of the blend at 170/171 and 284/285 ms. These checks measure continuity for the same synthetic path. They leave the exact native response at these contact times open.

### Taking over a tap

A 0.1 px horizontal move used to take over a moving tab as a drag and
erase its rebound. The recognizer now keeps a touch switch moving until
it can determine the axis. A finger resting on the selected tab retains
its small-movement preview.

The [WebKit contact replay](../../../../../docs/integration.md#compare-tab-motion-on-mac)
covered 37 gestures per appearance on each of iPhone 17 and iPad A16
with normal and queued input. All 148 gestures retained selection and
callback counts in both delivery modes. The change affected drag geometry
on four iPad sweeps. The [77 matched samples](drag.json) from the two
forward sweeps in both appearances gave a mean absolute center error
of 0.83 pt, down from 0.90 pt. Width error rose from 3.99 to 4.02 pt.
The scan used gestures 12 and 13, counting from zero, in recording
`iH9I2H`. Matching requires a distinct packet marker and two readable
edges. The other delivered movements have no optical score.

## Release between frames

**The last press paint used to set the return path.** If the browser
missed that frame, a quick switch could start its rebound up to 10.87 px
away from the expected position. Web now samples the live spring when
the finger lifts. Over short distances the trailing edge eases out from
rest, retaining its displacement longer. A longer switch carries the
rim forward sooner. The button targets stay fixed.

The [release comparison](release.json) measures the largest difference
from a replay with a paint exactly at lift. It keeps the input, release
and measurement times fixed while varying the intervening paints.
Each browser compares all 492 release stamps from 24 taps per schedule.
These are **Web consistency differences**, in CSS px. They include
stamps where a native rim could not be read.

| Press paints between down and up | Earlier worst center / width | Revised worst center / width |
| --- | ---: | ---: |
| None | 10.87 / 4.85 | 0.00 / 0.00 |
| 60 Hz | 3.96 / 1.66 | 0.00 / 0.00 |
| 120 Hz | 1.78 / 1.12 | 0.00 / 0.00 |

The table takes the maximum across Chromium 161, Firefox 162 and
WebKit 27.2 on macOS 27.3.1. The [test](../../../../../site/scripts/test-tab-landing.mjs)
checks unrounded deltas below 0.1 px. Use the replay commands above with
`glassloom-0e13aa3f48e8caa2` as the earlier build and
`glassloom-ee23b82b94815bfd` as the revised build.

### Agreement with SwiftUI

We used the original 12 taps to refine the response, then checked
[12 more](independent.json) from four different iPad A16 simulator
recordings under the same iPadOS 27.3 conditions. The table compares
Chromium with SwiftUI on each readable sample. Mean absolute errors
are in points. An early sample falls within 66.7 ms of delivered up.

| Recordings | Samples | Earlier center | Revised center | Earlier width | Revised width |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original | 243 | 2.18 | 1.20 | 2.95 | 2.90 |
| Original, early | 27 | 4.51 | 2.21 | 4.50 | 4.31 |
| Independent | 227 | 2.41 | 1.55 | 3.95 | 3.91 |
| Independent, early | 23 | 3.87 | 3.12 | 2.87 | 2.68 |

The original two-slot peak center miss fell from 15.66 to 9.08 pt.
On independent taps with the first stamp inside 100 ms, the peak
increased from 10.08 to 11.52 pt. Mean center error on those 221
samples fell from 2.11 to 1.25 pt.

In the remaining light Destinations tap, the first release stamp was
310 ms after delivery. The [first image](delayed-start.png) shows a
180.5 pt rim while Web had already contracted to 125 pt. The
[last image](delayed-end.png) still shows a 146.5 pt rim at 408 ms.
The 55.5 pt mismatch remains in both overall width scores. A gap in
the marker log cannot tell us what the compositor did between stamps.

WebKit also replayed 148 gestures on the iPhone and iPad fixtures in
both normal and queued delivery modes. Selection and callback counts
were unchanged. Only the quick iPad tap releases changed geometry.
Holding, dragging, reversing and continuing a drag preserved all
sampled positions. See [Compare tab motion](../../../../../docs/integration.md#compare-tab-motion-on-mac)
for the procedure.

```sh
dir=evidence/interaction/convergence/desktop/ordinary
python3 "$dir/scan.py" target/touch-comparison.{uea8Dr,zsVzGx,A5RjcL,pEvxEV} > target/independent.json
cmp "$dir/independent.json" target/independent.json
```

## Expansion during a switch

[The same 24 taps](transit.json) compare `glassloom-ee23b82b94815bfd` and `glassloom-8bb8b2bd99fa8b2d` on macOS 27.3.1. Chromium mean width error on the first 243 poses fell from 2.90 to 2.80 pt. On the first 27 early poses the drop was 4.31 to 3.45 pt. On 227 independent poses the change was 3.91 to 3.87 pt, including the delayed Destinations tap. The 55.5 pt discrepancy on that tap remains. Mean center error stayed at 1.20 and 1.55 pt respectively.

The same spring response applies to ordinary switches and to the [longer return from Search](../../search-web/tablet/repeats/README.md#width-at-the-same-position). The new hold check uses the longer transfer on a plain four-tab dock in both directions with all intermediate frames or two samples. It exercises the live layer geometry without requiring a GPU. The [hardware hold replay](../../search-web/tablet/hold/README.md#width-during-a-hold) checks the actual draws separately.
