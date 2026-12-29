# Desktop glass shapes

The [Shapes example](../../../crates/glassloom/examples/shapes/masks.rs) uses the same [16 layouts](../../../crates/glassloom/examples/shapes/masks/layout.rs) for live lenses, solid fills and hit testing. The columns show an ellipse, an uneven rounded rectangle and a concentric child. Each cell is 160 × 160 pt. The first four pages draw glass over black, the next four draw white on black, and the final two move stripes under the default Clear, Regular and Frosted materials.

The four captures cover 384 rendered contours, 144 changes between prescribed layouts and 36 responses to moving stripes. On macOS 27.3.1 the GPUI replay used pointer and keyboard input and AppKit accessibility in light and dark appearance. The Windows 11 ARM guest used SendKeys, pointer events and UI Automation at 96 DPI. The Ubuntu 26.10 ARM guest used xdotool on X11 with Xvfb and software Vulkan. These guest captures cover one appearance each and do not measure hardware performance, touch, screen reader speech or display latency.

## Linux dependency replay

A separate Debian 13 ARM64 container ran the same X11 study with software Vulkan, once with zbus 6.10 and again with 6.11. Both used the same Rust source and 1× display setup. The 27 accessibility snapshots, 11 full-window images and graded mask reports matched exactly across those two builds. These checks belong to the dependency update and do not add a fifth appearance to the table. The Ubuntu guest captures above predate the lockfile update. Debian and Ubuntu use different font and rendering environments.

The first Debian capture was only 700 pixels tall. The X11 window extended below the virtual display and ImageMagick clipped the bottom. The [Linux driver](../../../scripts/capture-search-linux) now reserves an 800 px display for this study and the archive step rejects incomplete clients.

## SwiftUI reference

On December 30, 2026 we compiled [GlassShapeMasks.swift](../../../reference/interaction/GlassShapeMasks.swift) with Xcode 27.3 on macOS 27.3.1 (26C91). Two offscreen ImageRenderer runs each reproduced the shared [1×](../glass-shape-masks/swiftui-1.png) and [2×](../glass-shape-masks/swiftui-2.png) images and [sample data](../glass-shape-masks/samples.json) byte for byte. Setting the environment color scheme explicitly to light and then dark also produced identical files. SwiftUI supplied white silhouettes over black, with no key window or input.

[The Web study](../glass-shape-masks/README.md) uses the same geometry. It includes a 144 × 12 pt ellipse and its vertical counterpart, a 90 pt circular corner on a 120 pt square, colliding radii, continuous shoulders, mirrored layouts, asymmetric insets and minimum corner radii. Rows 8 through 14 sample changes in size, inset and corner radius. Row 15 restores row 0. These are prescribed layouts. The sequence does not measure animation timing, spring response or display latency.

## Hit testing

The public Rust `GlassShape::contains` predicate was sampled at every backing pixel center. The fixture also checked eight individual hits and misses at the [Web probe coordinates](../../../site/scripts/test-glass-shape-masks.mjs). These are mathematical point tests. The separate [desktop input replay](../shape-actions/README.md) exercises the window and keyboard controls.

| Rust predicate | Sampled points | Different from thresholded SwiftUI | Ellipse | Uneven corners | Concentric |
| --- | ---: | ---: | ---: | ---: | ---: |
| [1×](hits/contains-1.png) | 1,228,800 | 96 | 100% | 99.813% | 99.931% |
| [2×](hits/contains-2.png) | 4,915,200 | 369 | 99.995% | 99.827% | 99.968% |

The percentages are the lowest intersection-over-union of any of the 16 masks in each column. All 465 differences fell within one backing pixel of a boundary. Contact tests are independent of the GPU and use a single shared implementation.

An initial [1×](hits/prior-rtl/contains-1.png) and [2×](hits/prior-rtl/contains-2.png) replay placed the child at the correct physical inset but assigned its corner radii to the wrong sides in a right-to-left layout. In the second sample the left and right gaps are 5 pt and 22 pt. SwiftUI applies the leading gap of 22 pt to the first corner. Calling `mirrored()` on the parent before resolving the child fixed the mismatch. The overlap for that sample increased from 97.988% to 99.931% at 1× and from 97.986% to 99.973% at 2×.

## Rendered coverage

[The verifier](../../../scripts/verify-desktop-shape-masks.py) records the raw intersection-over-union of each rendered silhouette with SwiftUI and with the Rust hit field. It also scores the region that changes between each pair of adjacent interpolation samples. This exposes a stalled corner even if the rest of the surface stays in place. The table gives the lowest raw SwiftUI scores for each pass. The [full results](results.json) retain individual rows, hit comparisons and all six transitions per column.

The binary cutoff is half the median intensity of a 4 × 4 pt patch at the center of each cell. The reference and solid fills use white on black. The live contour pass uses Frosted with brightness set to 64 and both highlight and halo scales set to zero. The repeated row must restore the same mask across all pixels. Grayscale values must also match, except for the macOS dark title separator. When present, that separator must occupy exactly one scanline at gray level 18 along the top of every page.

| Host and input | Pass | Ellipse | Uneven corners | Concentric | Worst changed region |
| --- | --- | ---: | ---: | ---: | ---: |
| [Mac light, 2×](mac/host.json) | [Live](mac/masks0.png) | 99.780% | 99.835% | 99.968% | 97.416% |
| [Mac light, 2×](mac/host.json) | [Solid](mac/opaque0.png) | 99.054% | 99.745% | 99.916% | 91.828% |
| [Mac dark, 2×](mac-dark/host.json) | [Live](mac-dark/masks0.png) | 99.926% | 99.831% | 99.964% | 97.415% |
| [Mac dark, 2×](mac-dark/host.json) | [Solid](mac-dark/opaque0.png) | 99.054% | 99.745% | 99.916% | 91.828% |
| [Windows 11 ARM, 1×](windows/host.json) | [Live](windows/masks0.png) | 99.415% | 99.842% | 99.931% | 96.552% |
| [Windows 11 ARM, 1×](windows/host.json) | [Solid](windows/opaque0.png) | 98.135% | 99.555% | 99.801% | 83.265% |
| [Ubuntu ARM, 1×](linux/host.json) | [Live](linux/masks0.png) | 99.415% | 99.842% | 99.931% | 96.552% |
| [Ubuntu ARM, 1×](linux/host.json) | [Solid](linux/opaque0.png) | 99.640% | 99.813% | 99.931% | 93.220% |

### Where the binary cutoff disagrees

The original binary checks required 99.5% overlap for live masks, 99% for solid masks and 90% for changes. All raw misses were ellipses at 1×.

- On Windows and Ubuntu, the 12 × 144 pt live ellipse in row 4 missed eight pixels against both SwiftUI and the Rust hit field. All eight were 118 or 119 against a center level of 244. SwiftUI measured 131 against 255. Those values fall on opposite sides of half coverage.
- On Windows, the solid ellipses in rows 3 and 4 each added 26 pixels at exactly 128. The solid capture uses five grayscale levels, 0, 64, 128, 191 and 255, consistent with four coverage samples. SwiftUI measured 80–127 for these pixels. The same coarse sampling affected all six solid ellipse transitions. Raw changed-region overlap ranged from 83.265% to 89.655%.

### Acceptance checks

Apply the same rules to every appearance, scale, shape and renderer.

1. Require every binary disagreement with SwiftUI to lie within one backing pixel of the boundary. The Rust point tests always use the original binary scores.
2. For rendered masks, treat a pixel as tied only when **both** the reference and the observed coverage lie strictly between 37.5% and 62.5%. Both round to two of four samples. Ties may occupy at most 1% of a cell. Exclude them from the binary comparison against SwiftUI and the hit field. When comparing changed regions, use pixels that are decisive at both endpoints. Require 99.5% for live masks, 99% for solid masks and 90% for changes.
3. Measure the absolute fractional coverage difference across **all pixels**, including ties. Normalize each capture by its center level, capped at one. Divide the summed difference by the number of horizontal and vertical boundary crossings in the SwiftUI mask and then by the backing scale. This expresses the difference as an equivalent strip width along the pixel grid. The limit is 0.125 pt per shape.

The table reports the lowest decisive scores and the largest all-pixel error. The [regression tests](../../../scripts/test_desktop_shape_masks.py) reject one-pixel shifts across the short axis of both narrow ellipses at both scales, an artificially large tied area, damaged interiors that stay above the binary cutoff, stale corners, leaked pixels, a capsule substituted for an ellipse and a frozen lens.

| Capture | Pass | SwiftUI | Hit field | Changed region | Most tied pixels in one cell | Largest coverage error |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Mac light | Live | 99.903% | 99.985% | 98.457% | 170 | 0.056365 pt |
| Mac light | Solid | 99.778% | 99.778% | 96.567% | 120 | 0.055600 pt |
| Mac dark | Live | 99.903% | 99.985% | 98.391% | 178 | 0.081997 pt |
| Mac dark | Solid | 99.778% | 99.778% | 96.567% | 120 | 0.064347 pt |
| Windows | Live | 99.913% | 99.971% | 98.774% | 88 | 0.076799 pt |
| Windows | Solid | 99.555% | 99.555% | 92.079% | 72 | 0.090000 pt |
| Ubuntu | Live | 99.913% | 99.971% | 98.774% | 88 | 0.076799 pt |
| Ubuntu | Solid | 99.842% | 99.959% | 98.782% | 68 | 0.056408 pt |

## Moving artwork

The unmodified materials cover 16 pt amber stripes at a 32 pt pitch. The fourth row remains uncovered for an independent check of each stripe position. The [scores](results.json) report the mean absolute grayscale change after an 8 pt shift, separately for a 64 × 36 pt center rectangle and the inner 2 pt rim. In every column the center response must decrease from Clear to Regular to Frosted and stay above one grayscale level. Every rim must respond. For each phase, the footprint is the set of pixels that differ from the uncovered row by more than four gray levels. It must overlap the corresponding SwiftUI mask by at least 90%, so a rectangular filter that only reproduces the center response fails. This checks sensitivity to the backdrop. A native optical comparison of lens highlights and refraction remains open.

## Run the comparisons

Run from the repository root with NumPy and Pillow.

```sh
python3 -m unittest scripts.test_desktop_shape_masks
python3 scripts/verify-desktop-shape-masks.py --check-recorded
```

For a fresh reference, create two clean output directories and repeat the SwiftUI command. Compare the PNG files at both scales and the samples JSON to the checked-in reference.

```sh
out=$(mktemp -d)
xcrun swiftc -parse-as-library reference/interaction/GlassShapeMasks.swift -o "$out/capture"
for run in first second; do
  mkdir "$out/$run"
  "$out/capture" "$out/$run"
  for file in swiftui-1.png swiftui-2.png samples.json; do
    cmp "$out/$run/$file" "evidence/verification/glass-shape-masks/$file"
  done
done
```

After preparing the Rust desktop dependencies, use a clean capture directory.

```sh
mkdir "$out/inputs"
GLASS_SHAPE_HITS="$out/inputs/hits" cargo test --locked -p glassloom --example shapes dump_shape_containment
python3 scripts/verify-desktop-shape-masks.py --captures "$out/inputs" --host hits
python3 scripts/capture-shape-masks.py --mac "$out/mac"
python3 scripts/capture-shape-masks.py --plan "$out/shapes.json"
python3 scripts/capture-shape-masks.py --archive mac "$out/mac" "$out/inputs/mac"
python3 scripts/capture-shape-masks.py --archive mac-dark "$out/mac" "$out/inputs/mac-dark"
```

Transfer the plan and the corresponding Shapes binary to each guest in turn. Use PowerShell on Windows and Bash on Linux, with fresh output directories.

```powershell
.\ports\windows\search-panel.ps1 -Plan .\shapes.json -OutputDirectory windows -Executable .\shapes.exe
```

```sh
bash scripts/capture-search-linux --shapes shapes.json linux /path/to/shapes
```

Copy the Windows and Linux output folders back to the Mac, including host metadata and all captured states. The [capture driver](../../../scripts/capture-shape-masks.py) retains the 480 × 704 pt client area at its native scale. On the Mac the client area starts 64 backing pixels below the top edge of the 960 × 1474 capture. The crop excludes the 32 pt title bar and one extra point at the bottom. The grader uses the first 640 pt of the client, leaving the three controls below the board to the input replay.

```sh
for host in windows linux; do
  python3 scripts/capture-shape-masks.py --archive "$host" "$out/$host" "$out/inputs/$host"
done
python3 scripts/verify-desktop-shape-masks.py --captures "$out/inputs"
```
