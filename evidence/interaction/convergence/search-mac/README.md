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

## Reproduce on macOS

Use the [macOS setup](../../../../docs/integration.md#macos-setup) and a full development checkout. Run from the repository root. Close each window before the next launch.

```sh
./scripts/prepare
cargo test --locked -p glassloom --example tab_search
cargo run --locked -p glassloom --example tab_search -- --reduce-motion
cargo run --locked -p glassloom --example tab_search -- --wide
```

- In the compact window click (350, 648), (205, 648) and (370, 648) in order. Press Command-F, type **coast**, press Escape, then Command-F and Return.
- In the wide window click (531, 54), (788, 54), (200, 360) and (380, 54) in order. Let the animation settle between clicks. For the keyboard comparison, start from Library and press Right Arrow after the first click.
- To try the animated compact dock, omit both flags. The layout switches at 700 pt of available width.

## Capture and limits

The machine was an Apple M2 Max running macOS 27.3.1 (26C91) in light appearance at 2×. Coordinates are points from the top left of the content area. Synthetic Core Graphics input used a mouse move, left press and release about 60 ms apart, with the window checked before each event. App-targeted key events supplied the shortcuts and Unicode text.

Each PNG came from a window-only capture without its shadow. The complete compact PNGs were byte-identical at launch, after Close and after Escape. The windows showing **coast** before Escape and after reopening also matched. The two wide Search selections matched before and after editing. These comparisons used the original captures.

For these sheets, the Display P3 images were converted to sRGB. Compact strips start at (0, 604) and measure 402 × 88 pt. Wide strips start at (236, 16) and measure 584 × 76 pt. The strips were stacked, scaled to one pixel per point and saved as lossless WebP.

These are settled desktop states. The [SwiftUI reference](../search-apple/README.md) uses iOS and iPadOS 27.3 simulator taps at different heights. The example uses individual tab buttons and supports clicks and keyboard navigation. It does not implement dragging a lens across destinations. Physical touch, software keyboards, dark appearance, assistive input, other operating systems, frame timing and visual parity remain unverified here.
