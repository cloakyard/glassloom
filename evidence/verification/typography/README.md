# Typography audit for Glassloom 0.3

The review uses Apple’s [Typography](https://developer.apple.com/design/human-interface-guidelines/typography) and [Accessibility](https://developer.apple.com/design/human-interface-guidelines/accessibility) guidance, the [project design review](../../../site/design/contract.md) and measurements from SwiftUI and UIKit. The host was an Apple silicon Mac running macOS 27.3.1 (26C91). The simulator runtime was 27.3 (24C64). The baseline was `a88c6cb61`, with Web module `glassloom-eb2a93b570e4334a`. The first Web pass used `glassloom-fc995dbf3881682e`. The calendar, table and final package checks below used `glassloom-3e454388f47861bd`.

## What changed

| Surface | Measured result | Where to look |
| --- | --- | --- |
| Desktop | The 11 styles match the measured Mac point sizes and multiline advances. All 198 GPUI bounds fit within the rounding allowance at 1×, 1.25× and 2×. | [SwiftUI reference, GPUI measurements and contrast](native/README.md) |
| Cross-platform desktop | Mac, Windows 11 ARM64 and Ubuntu ARM64 on Wayland and X11 each passed 198 bounds and 66 shaping checks. Rounding each line on Linux had shortened a five-line block by 2.5 px. | [Desktop comparison and limits](desktop/README.md) |
| Calendars | Across 960 browser layouts in 20 locales, localized numbers fit and the large touch grid kept 44 px targets. The Today action stays inside a floating RTL host. | [Calendar test](calendar/README.md) |
| Virtual tables | At up to 300% text, the last visible editor kept focus, the draft and its selection. The selected row’s calculated contrast improved from 4.02∶1 to 4.53∶1. | [Table measurements](table/README.md) |
| Moving water | The minimum sampled contrast across 216 samples was 4.94∶1. The scene counter improved from 3.42∶1 to 5.09∶1. | [Frames, settings and limitations](aperture/motion/README.md) |
| Sidebar | Light and dark headings improved from 1.99∶1 and 2.63∶1 to 4.72∶1 and 5.32∶1 against the sidebar fills. These are calculated sRGB values. | [Color pairs](native/README.md#sidebar-contrast) |
| iPhone and iPad WebKit | Fifteen control text samples follow five UIKit roles. Search follows Body from 16 to 34 CSS px. All 16 samples were fixed before. | [Simulator measurements](simulators.csv) |
| Packaged Web controls | Horizontal overflow at 200% went from 18 of 18 layouts to zero. The Share action now clears the 44 px touch target. | [Browser measurements](web.csv) |
| Held picker | Six out of six held cases kept wrapping visible, retained the moving lens and restored optical text when the label fit again. | [Artwork and interaction checks](picker.csv) |
| Aperture | The scene counter’s minimum measured contrast rose from 2.12∶1 to 5.72∶1 across 12 scene and viewport combinations. | [Settings and tab captures](aperture/README.md) |
| Coastline | Five of the 16 light and dark configurations had at least one visible line below 4.5∶1. With a local wash behind the story, all cleared that target. The lowest body text sample rose from 1.17∶1 to 5.46∶1. | [Backdrop samples](coast.csv) |
| Guides and site | At 200% on a 320 px viewport, the populated search field recovered 191 px of typing space. At 820 px the reading column grew from 156 to 510 px. | [Browser runs](site/README.md) |

### Reading an alert at 200%

Chromium at 320 × 590 CSS px, light appearance. The alert uses German words that exceed the width of the action and title. Previously the title was cut off and the message stayed small. The revised alert grows vertically, balances lines and uses the language’s hyphenation dictionary where available.

| Previous | Updated |
| --- | --- |
| ![Alert with the heading cropped](before-alert.png) | ![Full heading and message with two legible actions](final-alert.png) |

### How the measurements work

The [SwiftUI probe](native/Reference.swift) measures the increment from one line to two. For example, Title 2 fits one line in 21 pt but adds 22 pt for the second. The desktop API uses that 22 pt line height. Body uses 13/16 pt. [Set an app scale](../../../docs/integration.md#choose-a-text-style) for flexible content. The desktop host supplies the preference.

The [WebKit probe](../../../reference/typography/TypeProbe.swift) loads the [control fixture](../../../reference/typography/index.html) inside WKWebView on simulated iPhone 17 and iPad (A16). Each run launches once per content size. The test reads the device category, compares computed CSS sizes to preferred UIFont point sizes in the same process and checks horizontal bounds, button and input targets, and agreement between formatted and editable text layers. The controls are arranged in document flow to isolate the text. These measurements cover five categories, including the smallest standard and largest accessibility sizes.

| Role | Extra Small | Large | XXXL | Accessibility XL | Accessibility XXXL |
| --- | ---: | ---: | ---: | ---: | ---: |
| Body and Headline | 14 | 17 | 23 | 40 | 53 |
| Subheadline | 12 | 15 | 21 | 36 | 49 |
| Footnote | 12 | 13 | 19 | 33 | 44 |
| Title 2 | 19 | 22 | 28 | 44 | 56 |
| Search editing text | 16 | 17 | 23 | 34 | 34 |

The [additional simulator pass](dense.csv) mounted the [real controls](../../../reference/typography/dense.js) in WKWebView. Both devices passed five sizes each for a French date picker, an Arabic right-to-left multiple-date picker and two 1,000-row tables. Body grew from 14 to 53 pt and Footnote from 12 to 44 pt. Comfortable row height grew from 44 to 77 CSS px and compact rows from 24 to 64. The month heading follows Headline. Large calendar numbers stop at 27.72 CSS px in this 308 px inner grid so two digits still fit. The compact grid is intended for pointer use. None of the measured labels overflowed, and all tested large calendar buttons retained 44 px in each dimension.

The [browser sweep](../../../site/scripts/test-typography.mjs) uses Chromium 161, Firefox 162 and WebKit 27.2 on Mac, with touch enabled. It runs at 320, 402 and 820 CSS px, left-to-right in light appearance and right-to-left in dark, at 16 and 32 px root sizes. All 16 sampled text sizes doubled in each 200% layout. The test includes Japanese, Arabic and long German words. Root size changes, browser page zoom and Dynamic Type are separate inputs.

The [Coastline check](../../../site/scripts/test-coast-type.mjs) renders North Pier in Chromium with the app’s 2D landscape and opaque controls, hides the glyphs and samples the lightest pixel behind each visible text range. It compares the same scaled copy immediately before and after the background adjustment. The wash sits behind the text in the page. It never enters the texture sampled by the glass. At 320 × 568 and 200% text, the sun passed behind the words “along the”. The check covers both appearances, 16 and 32 px roots, and four viewports. Run `node site/scripts/test-coast-type.mjs target/type-review` after the build below.

The picker check sends a synthetic touch press, changes tracking and italic styling, then replaces a short label with a long one at 200%. The DOM draws complex or multiline labels during the lift. Short text returns to the optical layer. An unchanged held frame must reuse the existing artwork. The Mac inspector separately passed 390 scenarios and 30,022 checks after the desktop changes.

### Repeat the tests

Install the [development dependencies](../../../docs/integration.md#try-glassloom-03) and the three Playwright browsers under `site`. Use a new output directory. On an Apple silicon Mac, install Xcode with the iOS 27.3 simulator runtime and stop any VMs before the last command. The tool creates one temporary simulator at a time and deletes only the ones it creates.

```sh
module=$(node ports/web/build.mjs target/type-review)
node site/scripts/test-typography.mjs "target/type-review/$module"
node site/scripts/test-calendar-type.mjs "target/type-review/$module"
node site/scripts/test-table-type.mjs "target/type-review/$module"
scripts/check-webkit-type "target/type-review/$module"
scripts/check-webkit-type --dense "target/type-review/$module"
```

On December 30, 2026, the [updated Web preview](../../performance/control-usage/README.md#web), `Glassloom-Web-dev-2b163ab47e67.zip`, passed all three browser scripts above on macOS 27.3.1. The extracted module matched all 16 [recorded sizes](web.csv) across 36 browser profiles and passed six held picker checks. Chromium 161, Firefox 162 and WebKit 27.2 together passed 960 calendar layouts with mouse and emulated touch, right-to-left keyboard navigation and 12 table configurations. The simulator captures above are from the earlier typography review.

The preview archive from that earlier review rebuilt twice with SHA-256 `091151e18e9d38cd259b41504026e0b3997c004a324d231d3e4ff0357e4c9493`. All 84 checksums passed. The extracted module passed the original type checks, 960 calendar layouts and 12 table configurations across Chromium, Firefox and WebKit. The [standalone consumer](../../web/consumer.json) passed in each engine. Chromium and WebKit each passed 1,000 graphics recovery operations without a timing claim. The adaptive material sweep recorded 105,192 samples with zero failures and no label below its threshold in 144 checks.

The [desktop](native/README.md), [website](site/README.md) and [Aperture](aperture/README.md) studies have their own reproduction steps.

### Boundaries of this audit

- Use Small or larger for essential button labels. The opt-in desktop Mini size keeps a measured 9 pt label on a 13 pt face. Apple’s general desktop minimum is 10 pt.
- Compact touch tab labels stay between 11 and 13 CSS px in the shared dock. Search caps its single line at 34 px in a 44 px field. The seven calendar tracks bound numeral growth, and fixed-width table columns can still truncate long labels. Test narrow hosts and custom cell content with the intended locales.
- The tests measure sizes, bounds and selected contrast pairs. They leave glyph fidelity, Bold Text, full screen reader behavior, continuous moving-background contrast and physical-device input open. The desktop shaping checks use the installed fonts and a single display scale per host. Other font sets, emphasis weight and display scales still need review. No new component comparison or release gate is closed by this audit.
