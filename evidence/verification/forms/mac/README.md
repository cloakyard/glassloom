# GroupBox and LabeledContent on macOS

A subtitle could pull a field down by a whole line. Removing a group title also left a 3 pt gap, and a large heading could run outside its pane. The [shared Rust form](../../../../crates/glassloom/src/form.rs) now accepts first-line guides, supports compact and stacked rows, and wraps group headings inside their insets. The explicit label width avoids an extra root layout for each label.

Compare the [German caption before](before/light/de-1.png), the [SwiftUI reference](../../labeled/web/swiftui/de-light-1.png) and the [revised form](light/de-1.png). The [Arabic layout](dark/ar-1.png) mirrors the columns and keeps the typed Latin values. At [200% label size](light/de-large.png), stacking preserves whole words. The editors keep their 24 pt control height and standard text size.

## Results

The [102-frame replay](results.json) ran December 29, 2026 on an Apple M2 Max, [macOS 27.3.1 build 26C91 and Xcode 27.3](host.txt), at 2× in light and dark appearances with standard contrast and transparency.

| Measurement | Earlier | Revised |
| --- | ---: | ---: |
| Largest label-to-value ink gap error across 54 SwiftUI comparisons | 24.5 pt | 0.5 pt |
| Largest position or size error for a grouped editor | 3 pt | 0 pt |
| Heading overflow at 200% in a 160 pt box | 72 pt | 0 pt |
| Changed marker pixels in a wide pair of boxes | 1,440 | 0 |
| Worst mean absolute difference on neutral box pixels in a wide pair, out of 255 | 0.6958 | 0.0033 |

**GroupBox.** The [SwiftUI study](../../../../reference/interaction/GroupBoxStudy.swift) and [native captures](../../group-box/README.md) supply the comparison. Four markers match in all eight views across 372 pt, 214 pt, [mirrored](dark/boxes-rtl.png) and restored layouts. All 16 mouse targets hit in the expected order. Each 840 × 380 pixel crop includes both groups and excludes the separate commands below them. The grader compares marker masks by hue to account for Display P3 and sRGB. It compares all remaining neutral pixels directly. At most 64 per frame differed by more than two levels, with a maximum difference of three.

The six [SwiftUI field states](../../group-box/swiftui/fields.json) use light appearance. Both appearances match their names, values, focus and bounds after allowing for the 1 pt border outside Glassloom's AppKit content frame. Additional Glassloom checks shrink the box, enlarge the [previously overflowing heading](before/light/fields-heading.png), verify [two-line wrapping](light/fields-heading.png) and [advance focus](dark/fields-next.png).

**LabeledContent.** The [SwiftUI study](../../../../reference/interaction/LabeledReference.swift) covers three languages, two appearances and widths of 472, 264 and 472 pt. The grader measures the difference between the bottom ink edges of each label and its value in both implementations. It ignores colored carets and compares the resulting gaps, a proxy for baseline alignment. Localized text heights match. Editor positions and dimensions differ by up to 2 pt. A click on the caption focuses the first field. Tab and Shift-Tab move between fields, and edits survive resizing and reflow.

The earlier measurements use the form from `fee3d4d77` with an empty title element for the untitled group, a constrained subtitle stack and the default row alignment. The [heading measurement](before/light/heading.json) comes from a subsequent narrow-pane test just before the wrapping fix.

## Reproduce

The [replay](../../../../reference/interaction/FormReplay.rs) mounts the [public trip example](../../../../crates/glassloom/examples/forms/trip.rs) and real group boxes in hidden Metal windows. It sends GPUI mouse and key events, edits the focused field through its input handler and reads [live AppKit peers](../../../../reference/interaction/SearchPeers.m). The grader independently checks the painted focus ring for each editor.

With Python 3.10 or newer, NumPy and Pillow, regrade the archive from the repository root.

```sh
python3 scripts/verify-desktop-forms.py | diff -u evidence/verification/forms/mac/results.json -
```

On a prepared Mac with a 2× display, capture into a new directory or try the editor interactively. Replace `--de` with `--ar` to mirror the columns. Add `--large` and narrow the window to test stacked rows.

```sh
python3 scripts/verify-desktop-forms.py --capture target/form-replay
cargo run --locked -p glassloom --example forms -- --trip --de
```

The 200% checks exercise host-selected text sizes without a paired SwiftUI capture. These tests do not establish VoiceOver speech, accessibility group navigation, field help announcements, physical keyboard input, input methods, animation timing or behavior on other operating systems.
