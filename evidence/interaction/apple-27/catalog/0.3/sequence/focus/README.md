# File picker and share preview

**All eight focused checks passed.** On December 27, 2026, Xcode 27.3
(27C47) ran two cases in light and dark appearances on fresh iPhone 17
and iPad A16 simulators with iOS and iPadOS 27.3 (24C64). Both devices
used portrait orientation, the default locale and simulated touch.
XCTest cancelled the picker and dismissed the local preview without
sharing or choosing a file.

The [earlier full run](../README.md) caught two iPad presentations in
progress after the accessibility queries succeeded. The
[test](../../../../../../../reference/catalog/CatalogTests.swift)
now requires two stable body previews within five seconds. It also checks
the grayscale range inside the cancel button or preview navigation bar in
each frame. Waiting for the pixels never repeats the input.

The [iPad pilot](pilot.json) passed both cases in both appearances with
a cutoff of 80. [Sampling the original images](pilot-captures.json) showed
that the partially presented picker could exceed this cutoff. The final
test requires at least 128 levels of contrast.

| Grayscale range in the control | Earlier dark | Final dark | Final light |
| --- | ---: | ---: | ---: |
| [iPad](iPad-captures.json) cancel button | 86 | 227 | 238 |
| iPad preview navigation bar | 0 | 255 | 255 |
| [iPhone](iPhone-captures.json) cancel button | 240 | 240 | 241 |
| iPhone preview navigation bar | 255 | 255 | 255 |

The [iPad](iPad.json) and [iPhone](iPhone.json) ran the same revised
test. Visual inspection confirmed the full file picker and the Blue inlet
preview in both appearances on each device. Capture records include the
range on each attempt and the earlier image measured at the same pixel
rectangle. Xcode still warned about iPad orientation support. These
checks and the pilot are separate from the earlier full suite.

```sh
for family in iPhone iPad
do
    python3 scripts/compare-catalog "$family" --interactions --screenshots \
        --test testFileImporter --test testSharePreview
done
```
