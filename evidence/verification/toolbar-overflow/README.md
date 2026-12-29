# Custom actions in the Web toolbar’s More menu

**Duplicate trip stays in More even when Save fits.** A group with [`data-overflow-only`](../../../ports/web/README.md#group-commands-in-a-toolbar) reserves one More button. Ordinary actions can still move into that same menu as the toolbar narrows. The original buttons own dispatch, checked state and availability.

## Reference and input

The [SwiftUI chrome scene](../../../reference/catalog/GesturePage.swift) declares Save and a ToolbarOverflowMenu with Duplicate trip. The [native test](../../../reference/catalog/CatalogTests.swift) taps More and Duplicate trip, then requires Copy 1. The [iPhone 17](../../interaction/apple-27/catalog/0.3/sequence/iPhone.json) and [iPad A16](../../interaction/apple-27/catalog/0.3/sequence/iPad.json) XCTest runs passed in Light and Dark on 27.3 (24C64). For the menu width, the reference is the first settled sample from the separate [SwiftUI Layers menu](../../interaction/convergence/menu/settled.json). The two menus have different contents.

On December 29, 2026 we ran Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 on macOS 27.3.1 (26C91). Each engine used 402 × 874 CSS px at 3× and 820 × 1180 at 2× in Light and Dark, plus mirrored Light with reduced motion. Inputs included Playwright taps, clicks and keys, and a separately scripted touch stream for precise timing and late release. Glassloom used the same toolbar, popover and motion code for custom and displaced actions.

| Observation | [Previous Web build](before.json) | [Current Web build](web.json) |
| --- | --- | --- |
| Full-width actions | Save and Duplicate trip | Save and More |
| Touch panel width at 402 px | 250 px | 250 px |
| Touch panel width at 820 px | 240 px | 224 px |
| Checked name in the browser snapshot | Duplicate trip ✓ | Duplicate trip |
| Panel bounds reads over 16 idle frames | 16 per case | 0 per case |
| Panel movement after a 21 px toolbar translation | 21 px | 21 px |

Both builds opened More in the same 142 px pane for the width, accessibility and idle measurements. The test counted calls to the open dialog’s `getBoundingClientRect()` after eight settling callbacks. The existing adaptive popover now tracks the launcher through observations. The counts exclude style calculations inside the browser and say nothing about GPU time or presentation latency.

## Behavior under change

- All 18 Web cases tapped the custom command and recorded a single duplicate action. The visible checkmark stayed in place. The checked state remained separate from its name in each engine’s accessibility snapshot. Chromium’s accessibility tree also exposed the modal, submenu, disabled command and focused checked row.
- Each run swept 209 toolbar widths from 112 to 320 px. The 44 px More target stayed inside the bar and the custom action stayed in More. Save appeared inline at 67 widths, separated from More by 8 px. At the 142 other widths Save also used More.
- At 150 ms on a paused animation clock the trigger grew to 1.13×. The reveal had a 400 ms duration. Reduced motion skipped both effects. A slide reversed twice and previewed the correct rows. Widening before lift cancelled the action, including a delayed click. The [companion replay](interruptions.txt) passed 360 gesture interruptions and the four Chromium touch routes.
- Up and Down opened the last and first available actions. During widening, an inline command regained focus, while a permanent command returned focus to More. Renaming a submenu action during Space retired its old row. A fresh press dispatched once. Removing every custom action returned focus to Save. A longer Arabic label at 200% fit and received a tap.

The scope is Web command routing, measured panel geometry and browser semantics. Native and Web menu pixels and frame timing have not been matched. The browser checks do not establish physical touch latency or VoiceOver, Narrator or Orca speech for custom commands.

The extracted Web package reproduced all 18 source results. On the physical M2 Max the [Chromium](package/chromium-validation.json) and [WebKit](package/webkit-validation.json) runs each passed 1,000 restoration cycles, including surface order, scaling and recovery checks. This run did not measure frame timing.

## Repeat

With the site’s Playwright browsers installed, run the following from the repository root. Pass the directory containing `toolbar.mjs` for an extracted package. The interruption script takes its parent.

```sh
node site/scripts/check-apple-gpu.mjs evidence/verification/toolbar-overflow/package --validation-only
node site/scripts/test-toolbar-overflow.mjs
node site/scripts/test-toolbar-overflow.mjs /path/to/glassloom-web/glassloom-19d60fe4c7d3a7c1
node site/scripts/test-menu-interruptions.mjs /path/to/glassloom-web
node site/scripts/test-toolbar-overflow.mjs /path/to/previous/glassloom-f25a67f8ae3caa35 --before
```
