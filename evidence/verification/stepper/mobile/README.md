# SwiftUI Stepper at rest on iPhone and iPad

On December 28, 2026, XCTest launched the [SwiftUI fixture](../../../../reference/interaction/StepperMobile.swift) on one disposable simulator at a time. Both used version 27.3 (24C64) with the default display and text sizes. Reduce Motion and Reduce Transparency were off. The control starts at 10 in a range of 0 through 20 by twos, with the Quantity label hidden. The app requests light over white and dark over black.

| Device | Light | Dark |
| --- | --- | --- |
| iPhone 17, 3× | ![iPhone light](iPhone-light.png) | ![iPhone dark](iPhone-dark.png) |
| iPad A16, 2× | ![iPad light](iPad-light.png) | ![iPad dark](iPad-dark.png) |

The [XCTest readings](results.json) identify a **93 × 32 pt** stepper named Quantity on both devices. Its children, “Quantity, Decrement” and “Quantity, Increment”, each occupied 46.5 × 32 pt. All were enabled and hittable. After each screenshot, XCTest tapped Increment and then Decrement, reading 12 and 10 from the Stepper. These are accessibility element queries and simulated taps. They do not test speech or the full touch hit region.

The [test](../../../../reference/interaction/StepperMobileTests.swift) crops the screenshot to the control’s frame plus 12 pt, rounding outward to whole points. Bounds in the JSON use screen points in x, y, width, height order. The unscaled face inside the crops starts at pixel (38, 36) on iPhone and (25, 24) on iPad. The most frequent face colors were RGB (238, 238, 239) and (18, 18, 19). The center dividers measured (185, 185, 188) and (83, 83, 86).

To repeat, run `scripts/compare-mobile-stepper` on a Mac with Xcode, the iOS 27.3 runtime, XcodeGen and Pillow. The script prints its output directory under `target`. See [the separate hold study](../../../interaction/apple-27/stepper/README.md) for contact and repeat timing.
