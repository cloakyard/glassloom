# Aperture Web typography

The starting build was `a88c6cb61`. At 200% root text size the Whitewater tab label exceeded its button by 17–18 CSS px across all three engines on a 320 × 568 viewport. Lens settings stayed at 17 px and the phone layout hid the help text. The light adaptive panel inherited white ink on bright glass.

| Captured control | Before | Updated |
| --- | --- | --- |
| Scene tabs at 200%, 320 × 568 | ![Crowded scene names](tabs-before.png) | ![Separate scene names](tabs-final.png) |
| Adaptive settings over Whitewater, 390 × 844 | ![White labels over pale glass](panel-before.png) | ![Dark ink and the restored help text](panel-final.png) |

The [Apple typography guidance](https://developer.apple.com/design/human-interface-guidelines/typography) and the existing [iOS and iPadOS 27.3 SwiftUI study](../../../interaction/aperture/swiftui-27/README.md) informed the changes. The [SwiftUI fixture](../../../interaction/aperture/swiftui-27/Reference.swift) uses 15 pt semibold for Play and 14 or 15 pt semibold for material labels. Aperture uses those numbers in CSS pixels where space permits. Material labels shrink on the narrowest phones. Compact scene titles grow to 12 or 15 px depending on available height. The landscape scene counter went from 10 to 12 px. All three groups retain 44 px or larger hit targets.

The settings panel uses the system font. Default size and line height in CSS pixels are 20/25 for the heading, 17/22 for labels, 15/20 for the value and 13/18 for supporting text. These all double at 200%. The panel [wraps labels and scrolls vertically](panel-large.png) on compact screens. It resamples the glass after text scaling moves the popover. A local blur keeps underlying page text from competing with settings labels. Scene artwork and the moving lens still use the shared renderer.

## Verification

The [offline tests](../../../../site/scripts/test-aperture.mjs) ran on macOS 27.3.1 (26C91), Apple silicon, with emulated touch and keyboard dismissal. The captures above use Chromium WebGL 2, 1× scale, a light browser preference, reduced motion and the still photograph. Aperture keeps a dark base theme in both system appearances.

- Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1 passed the WebGL settings and selector checks at 390 × 844, 320 × 568, 844 × 390, 820 × 1180 and 1180 × 820 with a light browser preference. Chromium also passed with dark preference and opaque rendering. The test changes root text from 100% to 200% while the panel is open, checks text sizes, horizontal fit and scroll access, then dismisses it and checks every selector. Chromium also checked the solid panel under increased contrast.
- Chromium WebGL 2 with a dark browser preference sampled all three still scenes at the four larger sizes. With glyphs and shadows hidden, the test compares white ink to the brightest pixel under each visible text range. The earlier counter measurement includes its 80% ink opacity. These samples cover the displayed DOM text listed below. The shader-painted selector labels have separate geometry checks.

| Lowest contrast across sampled scenes | Before | Updated |
| --- | ---: | ---: |
| Aperture | 4.13∶1 | 4.99∶1 |
| Scene counter | 2.12∶1 | 5.72∶1 |
| Scene title | 3.06∶1 | 6.73∶1 |
| Play | 4.21∶1 | 5.31∶1 |

To repeat from the repository root, run `node site/scripts/build-aperture.mjs` and `node site/scripts/test-aperture.mjs`. The recorded run used a separate output path for the same offline HTML.

## System text preferences in the built app

The [WebKit test](../../../../reference/typography/aperture.js) opens Lens settings using the app action in the offline HTML. On iOS and iPadOS 27.3 (24C64) it checked five content size categories each on iPhone 17 and iPad (A16). The [recorded sizes](simulators.csv) for the label, heading, percentage, help and engine text matched the corresponding UIKit Body, Title 3, Subheadline and Footnote sizes. The label grew from 14 to 53 CSS px. The final iPhone panel scrolled through 1,141 px in 762 px of visible height and reached its last line. The close target extends into the panel padding by 8 px and stays inside the panel.

Run `scripts/check-webkit-type --aperture target/Aperture.html` after building the offline app on an Apple silicon Mac. This probe uses a programmatic click and scrolling. A [separate moving-water study](motion/README.md) samples the live backdrop. Platform accessibility zoom, VoiceOver, WebGPU, physical input and a new matched SwiftUI capture remain unverified in this pass. The Rust desktop starter uses a separate layout.
