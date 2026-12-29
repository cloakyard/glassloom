# Automatic desktop corner geometry

A lens now follows the closest enclosing `GlassCornerScope` as the layout changes. Removing an inner scope restores the outer one. The [integration guide](../../../docs/integration.md#match-a-child-to-its-container) shows how to use the same resolved outline for drawing and hit testing. The [browser study](../concentric-web/README.md) covers DOM wrappers, slots and reattachment.

## What changed

The [Shapes study](../../../crates/glassloom/examples/shapes/inherited.rs) compares a solid fill and a live Frosted lens in three layouts. The left column tracks a changing parent radius. The middle adds and removes a nearer parent and enforces a 12 pt minimum. The right mirrors asymmetric insets and moves the child’s left edge. The [reference](../../../reference/interaction/InheritedCorners.swift) renders SwiftUI’s `ConcentricRectangle` at the same origin for each of [12 layouts](swiftui/samples.json), at 1× and 2×. The light and dark SwiftUI masks were byte-identical.

The first solid fills lost part of the change when the outer radius reversed from 58 to 54 pt. Flattening the cubic outline more finely still missed the 90% threshold on Mac. Metal and Direct3D now shade quadratic edges directly on a triangle fan, with controls bounded by the segment endpoints. The Windows shader now distinguishes constant interior coordinates from varying edge coordinates. Linux retains its four-part quadratic path. All three use the same corner geometry.

| Solid fill at the first reversal | Raw change overlap before → after | Decisive change overlap before → after |
| --- | ---: | ---: |
| [Mac outer](before/mac/frame4.png) | 85.99% → 91.81% | 89.33% → 96.28% |
| [Windows right-to-left](before/windows/frame4.png) | 82.19% → 93.94% | 88.89% → 99.05% |

The [regression tests](../../../scripts/test_inherited_corners.py) substitute each earlier pair of unmodified frames and require the original failure. Neither platform gets a special threshold.

## Geometry

On December 30, 2026, four captures produced [288 silhouettes and 216 changing regions](results.json). Each entry below is the worst observation across that row. A perfect match is 100%.

| Capture | Raw silhouette | Decisive silhouette | Raw change | Decisive change | Coverage error |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Mac light](mac/frame4.png) | 99.87% | 99.94% | 89.94% | 95.69% | 0.0493 pt |
| [Mac dark](mac-dark/frame4.png) | 99.87% | 99.94% | 90.46% | 95.69% | 0.0434 pt |
| [Windows](windows/frame4.png) | 99.83% | 99.94% | 86.02% | 93.06% | 0.0519 pt |
| [Ubuntu](linux/frame4.png) | 99.89% | 99.93% | 93.48% | 96.24% | 0.0461 pt |

The [grader](../../../scripts/verify-inherited-corners.py) compares intersection over union of the shapes and separately of the pixels that changed between each adjacent pair. Raw scores include all pixels. A decisive score excludes a pixel only where both renderers report half coverage within one eighth, at either endpoint for motion. The excluded band may cover at most 1% of a mask. Whole-mask thresholds are 99% solid and 99.5% live. Changes require 90% and signed area changes must agree within 10%. No disagreement may extend beyond one backing pixel of the SwiftUI edge. Coverage error includes all pixels and expresses absolute area error as a strip along the perimeter, with a 0.125 pt limit.

## Motion and input

In a separate 840 ms reversal, the parent radius grew and returned while the mirrored child moved. Across [361 render callbacks](actions.json), all 8,664 resolved corners were within 0.000008 pt of the expected radius after layout rounding. All four clients returned to their exact starting pixels. Each run also checked 28 input and observation states, including clipped and interior hits, keyboard activation, focus ownership, accessible labels and bounds. Pressing the live tile and releasing over the solid tile in the same column cancelled. The input probes ran after the clock returned. The inner parent replacement was exercised in the prescribed layouts.

| Host and input | Render samples | p95 callback interval | Longest interval |
| --- | ---: | ---: | ---: |
| [macOS 27.3.1 light](mac/host.json) · Metal 2×, GPUI input and AppKit AX | 102 | 10.321 ms | 21.081 ms |
| [macOS 27.3.1 dark](mac-dark/host.json) · Metal 2×, GPUI input and AppKit AX | 103 | 9.259 ms | 13.950 ms |
| [Windows 11 ARM](windows/host.json) · UTM, D3D11 at 96 DPI, pointer, SendKeys and UI Automation | 102 | 9.360 ms | 13.151 ms |
| [Ubuntu 26.10 ARM](linux/host.json) · UTM, Xvfb 1×, software Vulkan, xdotool and AT-SPI | 54 | 18.628 ms | 18.751 ms |

The clock records render callback times. Display latency, physical touch and pen, spoken announcements, native window decoration, fractional scaling and spring timing against a moving SwiftUI reference remain unmeasured. A bright flat calibration isolates the live silhouette. Optical fidelity on moving content has a separate [release check](../../../docs/roadmap.md#release-milestones).

## Repeat the checks

Run from the repository root with Python, NumPy and Pillow.

```sh
python3 -m unittest scripts.test_inherited_corners scripts.test_inherited_actions
python3 scripts/verify-inherited-corners.py --check-recorded
python3 scripts/capture-inherited-corners.py --check-recorded
```

To generate fresh references on a Mac with Xcode 27.3, use a new output directory. The Mac replay opens real windows and needs Accessibility and Screen Recording access. Keep Shapes in front during the replay.

```sh
out=$(mktemp -d)
swiftc -parse-as-library reference/interaction/InheritedCorners.swift -o "$out/reference"
"$out/reference" "$out"
python3 scripts/capture-inherited-corners.py --mac "$out/capture"
python3 scripts/capture-inherited-corners.py --archive mac "$out/capture" "$out/input/mac"
python3 scripts/capture-inherited-corners.py --archive mac-dark "$out/capture" "$out/input/mac-dark"
python3 scripts/verify-inherited-corners.py --captures "$out/input" --host mac
python3 scripts/verify-inherited-corners.py --captures "$out/input" --host mac-dark
python3 scripts/capture-inherited-corners.py --plan "$out/shapes.json"
```

Use the generated plan and the Shapes binary with the [Windows](../../../ports/windows/search-panel.ps1) or [Linux](../../../scripts/capture-search-linux) replay. Archive each result with `--archive windows` or `--archive linux` followed by its raw host directory and the corresponding destination under `$out/input`. Run both Python graders with `--captures "$out/input"` for the four fresh captures. The geometry grader uses the checked-in SwiftUI masks.
