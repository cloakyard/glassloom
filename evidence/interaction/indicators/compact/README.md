# Compact progress and capacity

SwiftUI on the iPhone 17 and iPad A16 simulators (27.3, 24C64) showed the same geometry for a determinate ProgressView and an accessory linear capacity Gauge. Read the 25% and 75% fills with [the catalog check](../../../../reference/catalog/README.md). The 288 pt track is 4 pt tall. Both fills start at the leading edge and span 72 pt and 216 pt respectively.

The plain ProgressView on the writing page had the same tint and height. At 65% the blue part spanned 240 of 370 pt on iPhone and 512 of 788 pt on iPad. The unfilled portion changed with the backing. Rust and Web composite the same neutral color per appearance over either surface. This is one fit to the samples. The plain page had a circular gauge, so the linear gauge on a plain surface is an extrapolation.

| Appearance | Group background | Group track | Plain background | Plain track | Fill |
| --- | --- | --- | --- | --- | --- |
| Light | #F2F2F7 | #DADADF | #FFFFFF | #E4E4E5 | #0087FC |
| Dark | #1C1C1E | #3D3D41 | #000000 | #2B2B2E | #0090FC |

The [Mac recordings](results.json) use the two live Rust controls on macOS 27.3.1 at 2× in light and dark windows on both backgrounds. Both matched the two reference spans and height. The probe also checks an empty track, a full one and the return to empty. It reads the separate progress and level roles externally at all five values. The rings are present to check that their accessibility readings remain independent.

The verifier converts each ScreenCaptureKit image from its embedded display profile to sRGB. It checks the whole extent, the center line for gaps and 6 × 2 pt interior patches. On matched solid backdrops the median colors differed from SwiftUI by at most two RGB levels per channel. A passing result covers settled readings on these backdrops. The [Web replay](../../../../site/scripts/test-contact-consumer.mjs) checks the two bars on both surfaces in three browser engines, including a right-to-left custom meter. Moving fills, high contrast and translucent content still need review.

Run from the project root on a 2× Mac with Screen Recording and Accessibility access. The second command rechecks the archived captures offline.

```sh
scripts/compare-indicators --compact
python3 scripts/verify-indicators.py --compact --check-recorded evidence/interaction/indicators/compact
```
