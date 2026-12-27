# Native catalog in full XCTest order

**All 204 first attempts passed.** Xcode 27.3 (27C47) ran 51 cases on
each device in each appearance on December 27, 2026. Both simulated
touch and typing in portrait on iOS and iPadOS 27.3 (24C64). The two
device families ran concurrently. Each appearance used a fresh simulator
with its default locale, motion, transparency and contrast. There were no
retries.

| Device | Light | Dark | [Earlier full pass](../README.md#first-pass) |
| --- | ---: | ---: | --- |
| [iPhone 17](iPhone.json) | 51/51 | 51/51 | 49/51 light, 50/51 dark |
| [iPad A16](iPad.json) | 51/51 | 51/51 | 51/51 light, 50/51 dark |

The light phone panel and editor cases and both dark document creation
cases passed in sequence. The harness now attaches the keyboard at a
different point on each form factor and uses a new device for dark mode
to avoid carrying recent documents across runs. The original failures
remain in the [first audit](../README.md). With shared cases counted by
target, 122 targets passed with matching conditions across all four runs,
up from 117. The [12 other entries](../../desktop.md) have no directed
test here. These results cover the SwiftUI reference only.

## Capture limits

Each run exported 81 images. The [iPhone](iPhone-states.json) and
[iPad](iPad-states.json) comparisons cover 312 of the 324 images.
Eleven had no earlier counterpart, and the earlier light iPad document
browser was blank. After cropping the system strips, 234 pairs matched
at every pixel. The peak channel difference was 1–7 in 27 pairs and at
least 8 in 51 pairs.

No new image triggered the low-contrast check. Visual inspection still
found two early captures on the dark iPad. The local share preview shows
the Share route button before the popover appears, and the file picker
is partway through presentation. Both accessibility and dismissal checks
passed. Exclude those stills from comparisons of settled appearance.

[Diagnostics](diagnostics.json) record source hashes, test warnings and
the one to three previews skipped before each stable document capture.
Both families logged a view hierarchy warning in the context menu case.
The tablet also logged launch screen and orientation warnings. No case
reported an XCTest animation timeout or keyboard prompt dismissal.

## Reproduce

Run the [catalog harness](../../../../../../reference/catalog/README.md)
in separate terminals for concurrent runs. Keep the output folders for
the [image comparison](../../../../../../reference/catalog/README.md#check-repeated-interaction-captures).
The final command checks these archived first attempts offline.

```sh
python3 scripts/compare-catalog iPhone --interactions --screenshots
python3 scripts/compare-catalog iPad --interactions --screenshots
d=evidence/interaction/apple-27/catalog/0.3/sequence
python3 scripts/audit_interactions.py --interactions "$d/iPhone.json" --interactions "$d/iPad.json"
```
