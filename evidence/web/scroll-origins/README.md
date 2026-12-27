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
came from `glassloom-ff394079d97ab360` in the extracted Web preview with
SHA-256 `75b93440db0a27f46964da4d4cf2e576491b28ff0f2423c9e387488272eb8f6e`.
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
node site/scripts/test-touch-scroll.mjs --origins "$unpacked/glassloom-web" > target/origins.json
node site/scripts/test-touch-scroll.mjs --distance "$unpacked/glassloom-web" > target/distance.json
python3 scripts/review-scroll-origins.py target/origins/iPhone target/origins/iPad \
  --distance target/distance/iPhone target/distance/iPad --output target/starts.html
scripts/compare-touch-appkit --scroll-origins --check-recorded
python3 scripts/measure-picker-ink.py
```
