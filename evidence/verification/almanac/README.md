# Almanac selection, help and title menu

[Desktop measurements](desktop/results.json) · [Web measurements](../../web/almanac.json) · [Shared inputs](../../../ports/almanac.steps) · [Native XCTest](../../../reference/catalog/CatalogTests.swift)

On December 29, 2026 both calendars passed the same 60 steps in four desktop runs and twelve browser configurations. The replay removes February 6, adds February 13, skips the unavailable 14th, selects in March, returns to February and narrows the range. Mirroring changes the direction of keyboard navigation. The selected dates survive a change of density. The arrival calendar retains its own selection even when both show February.

## What the agent can see

Each desktop step pairs a screenshot with a snapshot of the mounted model and accessibility tree. The grader assigns days to their calendar by position before checking their names, availability, selected state and bounds. It checks visible selection fills independently of the model. Help temporarily covers the second grid. This leaves **472 visible grids** and **13,878 day controls** across the four desktop runs.

| Host and input | States | Day controls | Focus behavior |
| --- | ---: | ---: | --- |
| [macOS 27.3.1 light](desktop/mac/light/states.json) and [dark](desktop/mac/dark/states.json), hidden Metal, GPUI pointer and keys, AppKit accessibility | 120 | 7,026 | With keyboard navigation off, Tab stays on the day. Pointer menus borrow focus and return it to the previous control. |
| [Windows 11 ARM 26300.10251](desktop/windows/almanac/states.json), UTM, pointer and SendKeys, UI Automation | 60 | 3,339 | An open menu exposes its two items and hides the background controls. |
| [Ubuntu 26.10 ARM](desktop/ubuntu/almanac/states.json), UTM, X11, software Vulkan, xdotool and AT-SPI | 60 | 3,513 | Tab enters month navigation. Escape returns to the title after opening its menu. |
| [Web](../../../site/scripts/test-almanac.mjs), Chromium, Firefox and WebKit, mouse and keyboard | 720 | DOM and focus assertions at each step | Light and dark, 1× and 2×. Chromium light 1× used software WebGPU. The remaining cases cover the opaque fallback. |

Pointer and Space open contextual help. Escape and an outside click restore focus to Calendar help. The title menu closes without changing the term on Escape, highlights Spring studio after typing S and changes the term on Return. See the actual [Mac selection](desktop/mac/light/add.png) and [menu](desktop/mac/light/menu.png).

## SwiftUI comparison

The [iPhone 17](../../interaction/apple-27/catalog/0.3/sequence/iPhone.json) and [iPad A16](../../interaction/apple-27/catalog/0.3/sequence/iPad.json) simulator runs used XCTest touch on iOS and iPadOS 27.3 (24C64) in light and dark. The grader checks eight PNG hashes against those captures and verifies the successful date selection and title action tests. In SwiftUI, a tap selects a date and another removes it. A title action updates the recorded command. Almanac exercises both transitions and adds a separate keyboard path.

The selected circle measured 43.67 pt on [iPhone](swiftui/iPhone-light-date.png) and 43.5 pt on [iPad](swiftui/iPad-dark-date.png). Almanac uses 30 pt circles in its 308 pt panel and 16 pt at desktop density. SwiftUI uses a neutral fill here. Almanac uses blue. The native one-action menu spans 62–63 pt on [iPhone](swiftui/iPhone-light-menu.png) and 54–55 pt on [iPad](swiftui/iPad-dark-menu.png). The two-action desktop menu has narrower rows. Mobile scale, title-bar placement and intermediate motion still need review.

HelpLink remains partial. The app-local popover has working input and focus checks. The native simulator catalog provides no directed system help comparison. Speech, physical touch, real mobile GPU presentation and guest dark appearance remain open.

## Reproduce

Run these commands at the repository root with NumPy and Pillow installed. The first two operate offline.

```sh
python3 scripts/verify-almanac-desktop.py | diff -u evidence/verification/almanac/desktop/results.json -
python3 -m unittest scripts.test_almanac_desktop
python3 scripts/verify-almanac-desktop.py --plan /tmp/almanac.json
python3 scripts/verify-almanac-desktop.py --mac /tmp/almanac-new
```

Use an unused directory for the Mac command. On Linux run `scripts/capture-search-linux --almanac /tmp/almanac.json /tmp/dates /path/to/almanac`. On Windows pass the ARM64 example, plan and an unused output directory to [search-panel.ps1](../../../ports/windows/search-panel.ps1). The [browser runner](../../../site/scripts/test-web.mjs) invokes the calendar checks as part of the Web suite.

## Cost of copying a date range

Swipe handlers now share an immutable set of excluded days. Editing a copy gets its own set. An unrestricted range still allocates nothing. The [microbenchmark](bench.rs) alternated the old and new code in one optimized binary on the ARM64 Mac, 15 trials of 20,000 clones per case.

| Excluded days | Previous median ns | Shared median ns |
| ---: | ---: | ---: |
| 0 | 1.53 | 0.82 |
| 2 | 24.29 | 4.06 |
| 32 | 140.44 | 4.05 |
| 512 | 2361.40 | 4.08 |

This measures cloning only. It excludes construction, mutation, painting and the operating system's presentation queue.

```sh
work=$(mktemp -d)
git show 68dd94dc9:crates/glassloom/src/calendar/date.rs > "$work/before.rs"
cp crates/glassloom/src/calendar/date.rs "$work/after.rs"
cp evidence/verification/almanac/bench.rs "$work/"
rustc --edition 2024 -O "$work/bench.rs" -o "$work/bench"
"$work/bench"
```
