# Segmented picker on macOS 27.3.1

On December 28, 2026, a SwiftUI picker and a GlassSegmentedPicker ran in separate 360 × 340 pt windows at 2× on macOS 27.3.1 (26C91). We used Aqua and Dark Aqua with Keyboard Navigation off, standard contrast, transparency and motion. The [driver](../../../reference/interaction/PickerReplay.swift) posted mouse and key events to the fixture. A separate client read the Accessibility tree and requested AXPress. No system settings changed.

## Disabled choice and interruption

[Space during a mouse press or touch drag](keyboard/README.md) cancels the Glassloom preview before the next paint. A late release keeps the original choice. The equivalent mixed input on the SwiftUI picker is still open.

Disabling the Text inside a SwiftUI Picker left the middle segment enabled in the Accessibility tree. For this comparison the [fixture](../../../reference/interaction/PickerReference.swift) calls the public `setEnabled(_:forSegment:)` on the NSSegmentedControl mounted by SwiftUI. The probe reapplies the setting after a binding change because SwiftUI can rebuild the segments.

- The disabled middle segment remained visible and rejected both AXPress and a click. Dragging from Near through Mid to Far committed once, on release. Releasing on Mid kept Far.
- Left moved the ring from Far to Near without changing the value. Space committed Near. After enabling Mid, dragging to Far changed only the preview.
- All 15 comparable states per appearance matched the selected center. The accent widths differed by at most 1 pt. The three face samples differed by at most 2 sRGB levels per channel.

**Escape is a deliberate difference.** AppKit kept tracking after the posted key and committed Mid on the following release. Glassloom cleared the preview and kept Near. The next click selected Far exactly once in both. The [Web picker](../picker/README.md) also cancels on Escape. The grader checks each behavior separately. A physical Escape key, speech, other picker presentations and touchscreen timing remain unverified.

## Label baseline

The original labels sat high in the compact 24 pt track. Moving the centered text down 0.5 pt on macOS 27 reduced mean absolute RGB error from 4.479 to 3.354 levels on the separate 23-state replay in both appearances. All 138 label boxes improved. The change leaves segment width, selection, hit bounds, custom shared faces and other operating systems alone.

The [light](light-labels.png) and [dark](dark-labels.png) strips preserve 2× sRGB samples. Read left to right as SwiftUI, previous GPUI, current GPUI. Rows follow [the standard replay](../../../scripts/verify-picker.py) from rest through alternate release. Each segment contributes a centered 37 × 17 pt box. These scores include the background directly under the lettering. They do not measure whole-window fidelity.

## Repeat after the shared picker change

On the same macOS 27.3.1 host, the December 28 repeat at `d16b59433` used the standard and interruption drivers in Light and Dark appearances with 2× capture. The first attempts lost key-window focus during browser testing and were discarded. In the isolated repeat, all 68 interruption frames matched the archived RGB pixels across both apps. The separate 23-state standard comparison in each appearance reproduced the [saved metrics](../../interaction/picker/results.json). The maximum selected center difference was 0.25 pt, the maximum width difference 1 pt and the largest face channel difference 5 of 255. All 138 paired label crops matched the SwiftUI and current GPUI columns above. These results cover the compact desktop picker. The [returning shared capsule](../picker-native/README.md#catching-a-moving-capsule) uses a different fixture.

## Repeat

From the repository root, regrade the recordings with `python3 scripts/verify-picker-interruptions.py`. On a matching 2× Mac with Accessibility permission, keep each test window in front and run the following commands.

```sh
scripts/compare-picker --interruptions
scripts/compare-picker
```

For the before and after strips, run the standard picker replay with the pre-adjustment binary and again with the revised binary. Supply both capture directories to `python3 scripts/verify-picker-interruptions.py INTERRUPTIONS --labels BEFORE AFTER`. The script writes the two strips inside the new interruption capture directory.

For an exact comparison on the same system, substitute both output directories in the following command. It reads the current and reference columns of the saved strips and compares the interruption frames without modifying either run.

```sh
python3 scripts/verify-picker-interruptions.py "$interruptions" --compare-standard "$standard"
```
