# Independent slider return captures

Xcode 27.3 (27C47) ran the [same seven contacts](../README.md) in light
and dark appearances on December 27, 2026. Fresh iPhone 17 and iPad A16
simulators ran in sequence on iOS and iPadOS 27.3 (24C64). Both used
standard motion, contrast and transparency. The SwiftUI fixture and movie
sampler were unchanged. Recording began after the Web module was frozen
at `7f79b28e5e2bc578`. This folder contains only native measurements.

| Capture | Touch samples | Delivered packets | Continuous return | White cap center, pt |
| --- | ---: | ---: | ---: | ---: |
| [iPhone light](iPhone-light.json) · [strips](iPhone-light.png) | 379 | 351 | 0.188 | −66.83 |
| [iPhone dark](iPhone-dark.json) · [strips](iPhone-dark.png) | 380 | 352 | 0.188 | −66.83 |
| [iPad light](iPad-light.json) · [strips](iPad-light.png) | 382 | 301 | 0.260 | −52.00 |
| [iPad dark](iPad-dark.json) · [strips](iPad-dark.png) | 379 | 314 | 0.260 | −52.00 |

All four XCTest runs passed. The [28 contacts](contacts.json) contain
1,520 samples in 1,318 delivered packets. Each 700 ms press left the
continuous value at 0.500. The outward stroke reached 1.000. Neither
the bare rail tap nor the bare rail hold changed the return value.
The five-stop slider went from 0 to 4 and back on every run.

All 16 drags had five aligned poses. All four stationary optical checks
passed. The 92 archived poses match the sampler crops pixel for pixel.
No contacts or poses were excluded. The iPhone light stepped return
and iPad dark stepped outward stroke now have independent video evidence.
The clock gaps in the first run remain excluded there.

The release poses fell 392–408 ms after the lift marker. White cap widths
were 35–37 pt and centers were within 0.56 pt of the [216 pt travel
check](../README.md#reading-the-captures). The final move preceded lift
by 434–467 ms. These separate strokes do not test a reversal during
continuous contact or a second press during recoil. The displayed return
values still differ by device. The small sample cannot establish why.

To repeat, run `./scripts/compare-touch --sliders iPhone` and then
`./scripts/compare-touch --sliders iPad`. Use the [sampler commands](../README.md#retrying-the-two-missing-poses)
on both appearances from each output folder. The JSON and native-scale
strip layout follow the first run, including the separate contact and
movie clocks.
