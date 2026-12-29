# Web toolbar spacers

[Glassloom’s toolbar](../../../ports/web/toolbar.mjs) now uses the same group removal order and gap accounting as the [Rust toolbar](../../../crates/glassloom/src/toolbar/adaptive.rs). Apps can place command groups at the trailing edge or space them across a bottom bar. Both use the existing commands, overflow menu and keyboard path. See [how to select a placement](../../../ports/web/README.md#group-commands-in-a-toolbar).

## What broke during a resize

Start at 460 px with Previous, a lower-priority Pin and Share group, then Next. At 260 px the middle group moves into More. The old calculation looked up the spacer *after* the final group. With no such group, the flexible gap became a non-finite value. The browser kept the previous margin of 91.5 px. [More extended 55.5 px beyond the toolbar](before.json).

The [same browser test](web.json) now measures a 28 px gap and keeps More 8 px inside the trailing edge in both writing directions. When every group leaves the bar, the last displaced spacer releases its width to the title. Focus follows Pin to More on collapse and returns when Pin is visible again. The spacer itself has no role or keyboard stop.

## SwiftUI placement comparison

The [iPhone 17](../mobile-bars/iPhone-17.json) and [iPad (A16)](../mobile-bars/iPad-A16.json) measurements used [SwiftUI](../../../reference/bar-study/BarStudy.swift) and XCTest touch in the iOS and iPadOS 27.3 simulators, build 24C64. At each width, compare the horizontal centers of six commands before removing a fixed spacer, with the groups joined, then after restoring it. Both flexible gaps on the bottom bar remain present. The 108 centers per engine include Light, Dark and mirrored Light. All six actions were tapped in each comparison. The Web replay uses Playwright touch and the same bar widths on macOS 27.3.1, Apple M2 Max.

| SwiftUI bar width | Top trailing, largest absolute center difference | Bottom, largest absolute center difference |
| --- | ---: | ---: |
| 402 pt | 0.667 pt | 0 pt |
| 820 pt | 0.5 pt | 0 pt |

Web counts one CSS pixel per logical point and keeps the full 44 × 44 target even where the native accessibility frames are smaller. Top controls have 10 px between actions and 13 px between groups. Bottom controls divide the available width equally between the two flexible gaps. Outer insets interpolate between the editor’s [compact and tablet widths](../../../ports/web/editor-space.mjs). The intermediate curve is a Glassloom choice. The native captures establish the endpoints.

## Interaction and limits

Chromium, Firefox and WebKit each ran the resize and input checks in both writing directions with ordinary motion in Light and reduced motion in Dark. The source and packaged module `glassloom-f25a67f8ae3caa35` produced byte-identical reports.

- Seven width changes rely on ResizeObserver alone. The first animation callback after each resize must agree with the next, including geometry, hit tests and focus. Splitting and rejoining groups also preserves the focused Flag command.
- A split pane sweeps through 365 widths from 519 to 701 px and back. No one-pixel resize moves an outer inset more than 0.125 px. The middle command stays within 0.032 px of center throughout.
- A custom 10.5 px fixed gap survives fractional resizes. Hiding the first group removes its successor’s leading gap. Tab skips the disabled Copy command. Space, touch and mouse activate the expected controls exactly once. Tapping the gap does nothing.
- A separate mouse-only context checks both placements at both widths with a custom trailing inset.

These observations cover spacer geometry, reflow, hit targets, accessible button names, enabled state and keyboard order. They do not measure compositor latency, native in-between animation curves, screen reader speech, group material, vertical safe-area placement or physical device input. The existing [desktop comparison](../../interaction/adaptive-toolbar/README.md) covers the primary-action toolbar.

## Layout cost

[First run](cost.json) and [repeat](repeat.json) compare 24,576 layouts with the previous solver. The same groups stay inline in the same order and the same widths control restoration. The old solver returned an invalid extra gap in 4,441 layouts, including layouts that had no visible flexible gap to expose the error. In 86 all-hidden layouts it left spare title space assigned to the previous spacer.

For a full collapse of equal-priority groups, the solver now reads each group’s width at most twice. Each table entry is the median of nine alternating pairs after three warmup pairs. The two runs had different concurrent browser and simulator workloads. Node timing isolates the JavaScript function, excluding DOM queries, style, layout and paint.

| Groups | Width reads before → after | First run, µs before → after | Repeat, µs before → after |
| ---: | ---: | ---: | ---: |
| 3 | 6 → 6 | 0.33 → 0.17 | 0.50 → 0.25 |
| 12 | 78 → 24 | 2.43 → 1.00 | 4.41 → 1.71 |
| 48 | 1,176 → 96 | 26.30 → 4.35 | 130.23 → 18.95 |
| 192 | 18,528 → 384 | 405.55 → 18.20 | 1,003.86 → 43.97 |

## Reproduce

With the site’s Playwright browsers installed, run the [browser checks](../../../site/scripts/test-toolbar-spacer.mjs) on source or an extracted Web module. The [microbenchmark](compare.mjs) needs a checkout containing commit `c250f3dd7`. To reproduce the failure, use the module directory from the earlier preview ZIP.

```sh
node site/scripts/test-toolbar-spacer.mjs
node site/scripts/test-toolbar-spacer.mjs /path/to/glassloom-web/glassloom-*
node evidence/verification/toolbar-spacer/compare.mjs
node site/scripts/test-toolbar-spacer.mjs /path/to/glassloom-web/glassloom-253304f501b38f03 --before
```
