# Desktop typography

Measured on macOS 27.3.1 (26C91), Apple M2 Max, 2× display, Swift 6.4.4. The probes use static programmatic input in hidden views. No keyboard, pointer or touch events are involved.

[SwiftUI measurements](reference.txt) and [Glassloom prepaint bounds](layout.csv) cover all 11 [macOS text styles](https://developer.apple.com/design/human-interface-guidelines/typography#macOS-built-in-text-styles). The unscaled point sizes match AppKit's preferred sizes. For line advance, the [reference](Reference.swift) subtracts the fitting height of one SwiftUI line from two. A single Large Title, Title 2 or Title 3 fits 1 pt tighter than the corresponding multiline advance. The [sheet fixture](../../../../reference/interaction/SheetReference.swift) uses a custom 17 pt semibold title and Glassloom keeps its 21 pt single-line height.

The [hidden GPUI example](../../../../crates/glassloom/examples/typography.rs) checks inherited text, explicit emphasis inside a Body container, title-only labels, a mixed-script line with emoji, two explicit lines, and text wrapping within 120 pt. The 198 bounds at app scales 1, 1.25 and 2 each fit a whole number of scaled line advances within one device pixel. At 1.25× a 15 pt line scales to 18.75 pt and adjacent rows can round to 19 and 18.5 pt. These app-selected scales exercise proportional layout. The [cross-platform follow-up](../desktop/README.md) checks Windows and Linux bounds and synthetic glyph fallback. Automatic OS text preferences, glyph shapes, visual contrast and additional display scales remain separate checks.

The opt-in Mini glass button remains a compact exception. SwiftUI measured Route and Soundings at 42 and 63 pt wide, both 13 pt high. A 9 pt system label plus the [calibrated](../../../../docs/research.md#glass-button-sizes) 8 pt inset on each side gives those widths. A 10 pt label with the same insets would need 44 and 67 pt. Use Small or larger for labels that meet the desktop 10 pt reading minimum.

From the repository root on a prepared Mac, run the following commands with the same Cargo profile as other local checks.

```sh
cargo run --locked -p glassloom --example typography > target/typography.csv
xcrun swift evidence/verification/typography/native/Reference.swift target/typography.csv
```

## Sidebar contrast

The [list test](../../../../crates/glassloom/src/list.rs) evaluates the nominal opaque sRGB colors with the engine's relative luminance function. It covers active and inactive selection in both appearances with standard and reduced transparency, plus black, blue, yellow and white accents. Each text and fill pair must reach the [design review](../../../../site/design/contract.md) target of 4.5∶1. The table shows standard transparency. Rendered antialiasing and display color management remain unmeasured.

| Text | Fill | Previous ratio | Current ratio |
| --- | --- | ---: | ---: |
| Light sidebar heading | `#dfdfe0` | 1.99 | 4.72 |
| Dark sidebar heading | `#454546` | 2.63 | 5.32 |
| Light inactive selection badge | `#cacacb` | 3.84 | 6.03 |
| Dark inactive selection badge | `#5f5f60` | 3.55 | 5.40 |
| Dark active selection label and badge | `#007aff` | 4.02 | 5.23 |

Headers use the same secondary color as badges. Inactive selected badges use the primary label color. Active selections keep their original fill and switch from white to black text only where white falls short of 4.5∶1.
