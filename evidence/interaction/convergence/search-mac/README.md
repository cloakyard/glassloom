# Search in the Estuary photo library

[Estuary](../../../../crates/glassloom/examples/tab_search.rs) is a GPUI example for Glassloom 0.3. It keeps one `GlassSearch` editor and the previous destination alive while `GlassTabSearch::frame` lays out the controls. `GlassToolbar::search` hosts the text field. The view uses the frame’s hit test so an action on the bar cannot also open a photograph.

## Compact dock

At 402 × 700 pt, the first click on Search folded Library into its symbol. Clicking the field focused the editor and revealed Close. Close and Escape each restored the initial window. Searching for **coast** left one photo. Reopening Search after Escape preserved the query. Return selected Coast.

The five rows show Library, Search selected, editing, the filtered query and Coast. This run used the example’s `--reduce-motion` option.

![Compact dock from Library through Search, typing coast and opening Coast](compact.webp)

## Wide toolbar

At 820 × 700 pt, Search stayed in the centered row and a second magnifier appeared on the right. Clicking that magnifier opened the editor in place of the row. Clicking the photo restored Search selection, then clicking River opened the river photo.

The four rows show Library, Search selected, editing and River. The restored selection matched the second row. This run used the default motion settings. In a separate run, pressing Right Arrow with Search selected also opened River. Its window capture matched the pointer result byte for byte.

![Wide toolbar with a trailing Search button, an expanded field and River selected](wide.webp)

## Drag and reverse direction

**The selected photo stayed in place until release.** Estuary uses [`GlassTabDrag`](../../../../crates/glassloom/src/navigation/lens/drag.rs) with `GlassTabMotion::Touch` for its custom icon row. This applies the same spring and edge resistance as the touch profile in `GlassTabView` to desktop pointer input. The original tab rectangles stay fixed. The row captures pointer presses before the individual buttons can arm. The buttons still handle keyboard activation and promoted taps.

The first three rows show the held lens on Library, then Coast, then River after reversing direction. The fourth shows the committed River page. The last shows Coast during a separate reduced-motion drag. Its selection moved in whole tabs without lift. In that run the two windows captured over River, before and after reversing on Coast, were byte-identical.

![Moving from Library to Coast and back to River, releasing on River, then previewing Coast with reduced motion](drag.webp)

On the wide toolbar, the tab strip remained interactive while Search was selected. Dragging from Library to Coast kept the trailing Search button visible. Releasing on Coast hid Search and opened the photo.

![Wide toolbar previewing Coast from the Search destination and opening Coast on release](wide-drag.webp)

The following checks used the example’s destination callback log and full-window PNGs. Coordinates are in points.

| Input | Observed result |
| --- | --- |
| Hold (69, 648), drag to (262, 648), reverse to (166, 648), release | One River callback |
| Click (268, 648) | One Coast callback |
| Drag from Coast to Library, then release outside at (71, 535) | No callback. Window matched Coast. |
| Press on Coast, drag to (75, 648), press Escape, then release | The final replay logged cancellation and ignored the release. Window matched Coast. |
| Press Left Arrow | One River callback. Window matched the drag destination. |
| Select wide Search, drag from (305, 54) to (466, 54) and release | One Coast callback. A subsequent release at (305, 182) left the window unchanged. |

An earlier rapid Escape attempt reached Library unexpectedly. Five subsequent captures with event logging and the final replay recorded Escape before the release and preserved the prior page. The initial run did not record key delivery, so the cause remains unresolved.

## Rapid Escape

On December 28, 2026, Estuary preserved Coast after **128 of 128 Escape
cancellations** on macOS 27.3.1. The [live replay](../../../../scripts/replay-estuary.swift)
ran eight repetitions of each input pattern in four windows. It used both
compact and wide layouts with default and reduced motion. The earlier
unexpected Library selection did not recur.

| Input after pressing Coast and dragging via River to Library | Trials | Median time from posting Escape to posting mouse-up | Range |
| --- | ---: | ---: | ---: |
| Original timing, lift after key-up | 32 | 100.34 ms | 92.04–111.26 ms |
| Reverse to River before Escape | 32 | 10.90 ms | 8.92–15.38 ms |
| Move back to River after Escape | 32 | 3.32 ms | 2.93–8.35 ms |
| Lift immediately, before key-up | 32 | 0.17 ms | 0.11–1.24 ms |

Every trial required the app to log Escape with a held grip, cancellation,
and a release that passed through without any selection. Left Arrow then
had to find Coast still selected with no held grip and open River once.
Dragging to Library and lifting outside had to produce no callback. The
next drag from River through Library to Coast had to open Coast exactly
once. A compact immediate-release trial ended with these events.

```text
key escape Coast held=true
cancel Escape
tab Ended Pass 75 649
key left Coast held=false
destination River
tab Started Consume 169 649
tab Moved Consume 75 649
tab Ended Consume 75 536
tab Started Consume 169 649
tab Moved Consume 75 649
tab Moved Consume 265 649
tab Ended Select(2) 265 649
destination Coast
```

A pilot missed an intermediate move on a successful follow-up drag.
The replay waits for each intended stop before Escape and during the
follow-up drags, collapsing consecutive repeats at the same point. It
never waits for app feedback between Escape and release. The
[trial data](rapid.csv) use the driver's monotonic clock in microseconds.
They measure input spacing only. The trace checks event order and callback
counts. It cannot establish presentation latency or physical touch behavior.

To repeat, allow Accessibility and Screen Recording for the terminal and
leave the mouse and keyboard idle. The driver posts system mouse and key
events. It checks the active Estuary process and front window at the pointer
location before each event. It writes one event log per window and a CSV
row per passing trial to a new directory.

```sh
cargo build --locked -p glassloom --example tab_search
swift scripts/replay-estuary.swift "${CARGO_TARGET_DIR:-target}/debug/examples/tab_search" "$(mktemp -d)/estuary" 8
```

## Reproduce on macOS

Use the [macOS setup](../../../../docs/integration.md#macos-setup) and a full development checkout. Run from the repository root. Close each window before the next launch.

```sh
./scripts/prepare
cargo test --locked -p glassloom --lib navigation::lens::drag
cargo test --locked -p glassloom --example tab_search
GLASS_TRACE_FIXTURE=1 cargo run --locked -p glassloom --example tab_search
cargo run --locked -p glassloom --example tab_search -- --reduce-motion
cargo run --locked -p glassloom --example tab_search -- --wide
```

- In the compact window click (350, 648), (205, 648) and (370, 648) in order. Press Command-F, type **coast**, press Escape, then Command-F and Return.
- In the wide window click (531, 54), (788, 54), (200, 360) and (380, 54) in order. Let the animation settle between clicks. For the keyboard comparison, start from Library and press Right Arrow after the first click.
- Use the unflagged compact layout for the drag sequence above. Repeat with `--reduce-motion`. Prefix any run with `GLASS_TRACE_FIXTURE=1` to log input ownership and destination changes. The layout switches at 700 pt of available width.

## Capture and limits

The machine was an Apple M2 Max running macOS 27.3.1 (26C91) in light appearance at 2×. Coordinates are points from the top left of the content area. Synthetic Core Graphics input used a mouse move, left press and release about 60 ms apart, with the window checked before each event. App-targeted key events supplied the shortcuts and Unicode text.

Drag events were spaced about 18 ms apart within each sweep. For the animated compact comparison we paused at each pictured stop for at least 250 ms and waited at least 700 ms after release. The measurements cover discrete states. Screenshot overhead varies between stops.

Each PNG came from a window-only capture without its shadow. The complete compact PNGs were byte-identical at launch, after Close and after Escape. The windows showing **coast** before Escape and after reopening also matched. The two wide Search selections matched before and after editing. These comparisons used the original captures.

For these sheets, the Display P3 images were converted to sRGB. Compact strips start at (0, 604) and measure 402 × 88 pt. Wide strips start at (236, 16) and measure 584 × 76 pt. The strips were stacked, scaled to one pixel per point and saved as lossless WebP.

The [SwiftUI reference](../search-apple/README.md) uses iOS and iPadOS 27.3 simulator taps at different heights. The Rust tests cover direct-contact ownership with synthetic coordinates. Physical touch, software keyboards, dark appearance, assistive input, other operating systems, frame timing and visual parity remain unverified here.
