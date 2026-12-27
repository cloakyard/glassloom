# Tab turns during a pause in Web input delivery

A tab press now starts the plate, lens and travelling selection from the same contact time. The most recent document frame limits how far a late handler can advance them. If a second movement takes over before the first paint, the lens transfers its position, width and velocity at the time of that movement. A fixed launch delay helped on earlier recordings but increased the iPhone press error from 7.56 to 9.36 pt here. Removing that delay brought the error back to 7.56 pt.

## What changed on the same movie frames

WebKit 27.2 on macOS 27.3.1 replayed SwiftUI tab gestures against the Web builds at `c904d302` and `ab0f03c4`. The delayed trial holds the Web press and lift handlers for up to 80 ms, stopping at the last available stamp before another input. The native movie, gesture timestamps and move packets are identical. Mean absolute errors are in points. Each comparison uses only frames with a readable native rim and both Web lenses.

| Input and phase | Pairs | Center, earlier → current | Width, earlier → current |
| --- | ---: | ---: | ---: |
| [iPhone](iPhone-turns.json) recorded drag | 244 / 261 | 5.45 → 5.40 | 5.58 → 5.56 |
| [iPad](iPad-turns.json) recorded drag | 233 / 259 | 4.98 → 5.03 | 6.77 → 6.76 |
| iPhone delayed drag | 244 / 244 | 20.46 → 5.40 | 9.26 → 5.56 |
| iPad delayed drag | 233 / 233 | 19.34 → 5.03 | 17.84 → 6.76 |
| iPhone delayed lift | 65 / 122 | 1.43 → 2.65 | 7.13 → 2.54 |
| iPad delayed lift | 72 / 131 | 2.88 → 4.54 | 7.96 → 4.59 |

The delayed denominators count eligible recorded pairs. The delayed release follows the on-time Web path more closely but has a larger center error against SwiftUI. Only nine delayed press pairs survived on each platform within 100 ms. That leaves little evidence about the start of a delayed press. On the ordinary [iPhone](iPhone-landings.json) and [iPad](iPad-landings.json) sweeps, drag and release means were unchanged. The iPad's wider middle tab remains a challenge during a reversal.

## Scope and reproduction

Xcode 27.3 ran XCTest on iPhone 17 and iPad A16 simulators with iOS and iPadOS 27.3 (24C64), both appearances and standard motion, contrast and transparency. We used these four recordings to choose the presentation boundary, so these are calibration results. The stalls use a controlled Web clock. They do not establish user-visible latency on hardware, Safari touch delivery, refraction or vertical shape.

In each delivery mode Chromium 161, Firefox 162 and WebKit 27.2 each matched all 148 selections and 112 change callbacks. No change preceded lift. Each engine also passed all 28 [controlled timing cases](../../../../../site/scripts/test-tab-clock.mjs) across two widths. The previous Web package matched none of the 28. The 37 shared contact cases stayed green in both packages.

Follow the [tab replay instructions](../../../../../docs/integration.md#compare-tab-motion-on-mac) for both families. Use the same current probe on both builds. Recheck the stored horizontal measurements with `python3 scripts/review-tab-turns.py evidence/interaction/apple-27/tabs/timing`. The optional offline player switches between recorded and delayed Web delivery and keeps the closest surviving SwiftUI frame. Run `node site/scripts/compare-contact-motion.mjs --tabs "$earlier" "$current"` with two unpacked glassloom-web folders to compare the controlled cases without simulator movies.
