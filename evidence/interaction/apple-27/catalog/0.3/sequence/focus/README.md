# File picker and share preview

On December 27, 2026, Xcode 27.3 (27C47) ran two focused checks on a
fresh iPad A16 simulator with iPadOS 27.3 (24C64). Both used portrait
orientation, the default locale and simulated touch. XCTest cancelled
the picker and dismissed the local preview without sharing or choosing
a file.

The [earlier full run](../README.md) caught two presentations in progress
after the accessibility queries succeeded. The [test](../../../../../../../reference/catalog/CatalogTests.swift)
now requires two stable body previews within five seconds. It also checks
the grayscale range inside the cancel button or preview navigation bar in
each frame. Waiting for the pixels never repeats the input.

The [pilot](pilot.json) passed both cases in both appearances with a cutoff
of 80. [Sampling the original images](pilot-captures.json) showed that the
partially presented picker could exceed this cutoff. The final test
requires at least 128 levels of contrast.

| Grayscale range in the control | Earlier dark | Final dark | Final light |
| --- | ---: | ---: | ---: |
| Cancel button | 86 | 227 | 238 |
| Preview navigation bar | 0 | 255 | 255 |

The [stricter run](iPad.json) passed all four checks on another fresh
simulator. Visual inspection confirmed the full file picker and the
Blue inlet popover in both appearances. The [capture records](iPad-captures.json)
include the range on each attempt and the earlier image measured at
the same pixel rectangle. Xcode still warned about orientation support.
These checks are separate from the earlier full suite. The revised
test has not run on an iPhone.

```sh
python3 scripts/compare-catalog iPad --interactions --screenshots \
    --test testFileImporter --test testSharePreview
```
