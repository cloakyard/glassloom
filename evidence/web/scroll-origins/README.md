# Where the drag starts

The [SwiftUI runs](../../interaction/apple-27/catalog/scroll-origins/) cover
32 paths on iPhone and iPad in light and dark on 27.3 (24C64). All four
sets agreed on whether the page moved, the sequence of value changes and
the final bindings. One Chromium touch run per Web build was compared
against each set. The four comparisons share that browser input.

| Test | Earlier Web | Updated Web |
| --- | ---: | ---: |
| [Exposed rails, outer options and diagonals](current.json) | [6 of 16](earlier.json) | 16 of 16 |
| [Taps, short holds, varying travel and outside release](current-distance.json) | [4 of 16](earlier-distance.json) | 16 of 16 |

The earlier module was `glassloom-b88dfe3e39f7d4f6`. The updated traces
came from `glassloom-58d06ed987883d41` in the extracted Web preview with
SHA-256 `8f17249015d5d744f7f85de99b05bb19dfe96e63d4010d88e02eb6af5903803f`.
Chromium 161.0.8219.4 on macOS 27.3.1 dispatched touch events into a
414 × 760 CSS pixel viewport. The source replay gave the same values,
change events and scroll decisions. Setup and reset taps are separate.
The [AppKit replay](../../interaction/touch/macos/scroll-origins.json)
checks each press, move and lift using simulated direct contacts.

## What changed

- Capture the original hit and available scrolling axes before the
  control changes shape. A fast upward swipe from an exposed rail or an
  unselected option scrolls. A long hold retains the contact. In these
  held vertical samples the switch toggles once and the picker stays put.
- Sliding from the exposed rail back to the thumb still toggles once,
  even on the 80 ms start. A drag from the thumb can change direction.
- Starting on Near with Mid selected dims Near. Moving to Far dims Far
  while Mid stays selected. Far becomes selected on release. A 20 pt
  slide within Near selects Near. A held diagonal from Mid can select
  either outer option after the finger moves above the strip.
- Delayed touch samples use the original input time for lift, travel,
  tint and release. [Motion tests](../../../site/scripts/test-contact-motion.mjs)
  compare timely and queued events against the same paint clock.

During calibration the original timestamp observer refreshed the SwiftUI
parent during a gesture and suppressed picker changes. The
[failed pilot](../../interaction/apple-27/catalog/scroll-origins/calibration.json)
is excluded. The final runs isolated the observer and verified the
visible selection in each release frame against the binding.

## When the browser delivers a touch late

The [later interruption study](../contact-interruptions/) adds cancellation, lost capture and immediate re-grips. Use the scripts at `fb4308fa` to reproduce the original 16 cases below.

The [timing replay](timing.json) uses synthetic pointer events and a manual
paint clock. Each trial compares immediate delivery with the same events
queued until the first paint. A held press is sampled at 94 ms. The other
trials release at 32 ms and paint at 82 ms, or release at 204 ms and paint
at 250 or 1,100 ms. Picker trials that include a release also move halfway through the
press. They start on the selected face.

The replay compares the visual properties below within 0.001 in their own
units, checks value changes and requires an equal number of pending frames.
At 1,100 ms there must be no pending animation.

| Control | Recorded values in order | Earlier matches | Current matches |
| --- | --- | ---: | ---: |
| Switch | Lift, slide, tint percentage | 0 of 4 | 4 of 4 |
| Picker | Lift, fractional segment index | 0 of 4 | 4 of 4 |
| Button | Pressure, scale | 0 of 4 | 4 of 4 |
| Media slider | Lift, thumb width in CSS px | 1 of 4 | 4 of 4 |

Chromium, Firefox and WebKit gave the same counts independently. At 94 ms
the old switch lift was 0.779 on time and zero after delayed delivery.
Both now give 0.779. This checks the age used by the motion model.
It cannot show whether the browser or a physical display dropped frames.

### Button width against SwiftUI

The separate [button recordings](../../interaction/apple-27/buttons/) use
the delivered timestamps from the iPhone and iPad simulators. Replaying
the current module in Chromium gave these absolute errors. The short
re-press has the largest mean error even though the whole repeat-tap
sequence averages 1.001 pt across 988 samples.

| Phase | Samples | Mean, pt | 95th percentile, pt |
| --- | ---: | ---: | ---: |
| Press | 2,210 | 1.110 | 4.871 |
| Held | 94 | 0.826 | 2.000 |
| Dragged | 94 | 0.710 | 1.667 |
| Release | 2,200 | 1.279 | 4.003 |
| Re-press during repeat taps | 82 | 4.453 | 14.187 |

## How the picker looks during a drag

These captures start on Near, cross the selected Mid segment and end
on Far. The highlight stays on Mid through both holds. Only the label
under the finger dims. On release, the highlight moves to Far and the
text returns to normal. The [iPhone screenshots](labels/iPhone/) come
from the 450 ms horizontal case. The [Web images](labels/Web/) show
the scrolling picker at 288 × 44 CSS px, scale 2, on white or black.
Chromium dispatched a single finger, advanced it 192 px in 16 moves,
and reported one change after release. The [desktop crops](../../interaction/touch/macos/scroll-picker/)
show the 240 × 24 pt GPUI track.

| Capture | Near in light | Far in light | Near in dark | Far in dark |
| --- | ---: | ---: | ---: | ---: |
| SwiftUI on iPhone | 20.2% | 20.2% | 41.2% | 42.5% |
| Web | 19.8% | 19.8% | 40.8% | 40.8% |
| GPUI | 19.9% | 19.9% | 40.9% | 40.9% |

These percentages measure retained label contrast. In a 38 × 16 local
unit box, take the difference between the 99th and 1st percentiles of
mean encoded RGB. Divide the pressed difference by the resting difference.
These values depend on the typeface and background. The script also
checks the track color, the untouched label and the final highlight.

The [iPad images](labels/iPad/) document a separate visual trial with a
one-second hold at each end of the same 192 pt path. The first and final
images are XCTest screenshots. The two intermediate images come from
simulator video, so they are excluded from the contrast measurements.
The [light](labels/iPad/Light.json) and [dark](labels/iPad/Dark.json)
timestamps describe the frame choice. These two extra contacts are
outside the 128 release comparisons.

## Limits

A match requires identical bindings and change sequence and the same
decision about scrolling (over one local unit). The early swipes scrolled
138 pt on iPhone, 131–135.5 pt on iPad, 133–137 CSS px in the Web preview
and 148 pt in AppKit. These runs leave exact travel, timing between
samples and physical touch unverified. The desktop picker uses pressed
shading on a selected drag. The [picker crops](../../interaction/touch/macos/scroll-picker/)
cover a drag starting on an unselected segment. The separate
[WebGL presentation fault](../webgl/cached-redraw.md) remains open.

## Repeat

Run the [two XCTest cases](../../../reference/catalog/README.md#where-does-the-contact-start)
with screenshots and keep the output folders separate. The paths below
are examples. The viewer embeds all 128 SwiftUI screenshots and reads
the four archived Web results. Supply `--web` to compare another directory
with those four filenames. For a source replay omit the unpacked package
argument on the Node commands.

```sh
node site/scripts/compare-contact-motion.mjs "$earlier/glassloom-web" "$unpacked/glassloom-web" > target/timing.json
node site/scripts/replay-button-input.mjs
node site/scripts/replay-button-input.mjs --retaps
node site/scripts/replay-button-input.mjs --dwell
node site/scripts/test-touch-scroll.mjs --origins "$unpacked/glassloom-web" > target/origins.json
node site/scripts/test-touch-scroll.mjs --distance "$unpacked/glassloom-web" > target/distance.json
python3 scripts/review-scroll-origins.py target/origins/iPhone target/origins/iPad \
  --distance target/distance/iPhone target/distance/iPad --output target/starts.html
scripts/compare-touch-appkit --scroll-origins --check-recorded
python3 scripts/measure-picker-ink.py --compare
```
