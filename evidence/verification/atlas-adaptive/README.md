# Web section tabs, bottom accessory, arrangement and disclosure

On December 29, 2026, the unpacked 0.3 preview passed 18 cases on macOS 27.3.1 (26C91). The [replay](../../../site/scripts/test-atlas-adaptive.mjs) imports the public Web entry and styles directly from the ZIP. It checks the recorded SwiftUI state names, appearance, dimensions, scale and image hashes before starting any browser.

| Profile | Proposal and input | SwiftUI reference |
| --- | --- | --- |
| Phone | 402 × 874 at 3×, taps and keyboard | [iPhone 17, iOS 27.3](../../interaction/apple-27/catalog/0.3/sequence/iPhone.json) |
| Tablet | 820 × 1180 at 2×, taps and keyboard | [iPad A16, iPadOS 27.3](../../interaction/apple-27/catalog/0.3/sequence/iPad.json) |
| Desktop | 1200 × 960 at 1×, mouse and keyboard | Additional Web layout and input checks |

The [16 native frames](native/) come from existing simulator XCTest taps on build 24C64, with standard motion, transparency and contrast. Each matches the first image hash in the [phone](../../interaction/apple-27/catalog/0.3/sequence/iPhone-states.json) and [tablet](../../interaction/apple-27/catalog/0.3/sequence/iPad-states.json) comparisons. The [catalog tests](../../../reference/catalog/CatalogTests.swift) define the expected actions and positions.

Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 ran all three profiles in light and dark appearances. Chromium drove emulated touch contact through reversal and cancellation on the phone and tablet. The other drag runs used mouse input and hid the destination during capture. All exercised standard and reduced motion, edge resistance, release, mirrored order and keyboard navigation. Touch destinations, the live accessory action and the disclosure button measured at least 44 × 44 CSS pixels on touch profiles.

## Changes observed in every case

| Check | [Previous build](before.jsonl) | [Preview ZIP](after.jsonl) |
| --- | --- | --- |
| Compact arrangement in a 310 × 240 proposal | Both panes visible | Primary centered at (155, 120), companion hidden |
| Focus after collapse from companion | Companion | Primary |
| 200 identical arrangement updates, callbacks and attribute mutations | 200 and 200 | 0 and 0 |
| Forced vertical axis when neither split fits | Trailing overlay | Bottom overlay |
| Focus when the last section containing an active editor disappears | Editor in a hidden panel at update return | Mark destination |
| Active descendant after collapsing a selected child | None | Route, with Shore still selected |

**ArrangementView** matches the SwiftUI compact → regular → compact sequence. The regular pane centers were (77.5, 120) and (232.5, 120) in CSS pixels. Mirroring reversed the horizontal coordinates. The performance check counts observer records and application callbacks. It does not estimate GPU time or frame rate.

**TabSection and tabViewBottomAccessory** delivered Saved then Map to the same accessory action. Hiding Library temporarily selected Map and restoring the section restored Saved. Reordering, inline placement, an interrupted drag and a successful release preserved selection ownership. The [browser crops](web/) show the default packaged dock with text-only destinations. The [iPhone reference](native/iPhone-light-tabs.png) uses symbols and a separate accessory capsule. The [iPad reference](native/iPad-dark-tabs.png) exposes Library at the top with an action at the bottom. The Web fixture exposes the individual tabs and hosts the action in the same dock. These checks establish interaction and layout behavior, leaving those presentation differences open.

**DisclosureTableRow** follows the catalog sequence of selecting Shore, selecting Pine, collapsing Route and expanding it. A separate pass collapses the branch while Shore is selected, checks keyboard and accessibility focus on the visible ancestor, then checks that expansion restores the active child. The [Web screenshot grader](../../../scripts/verify-table.py) also requires the visible branch in the larger table.

## Motion and rendering checks

The [landing replay](landings.json) compared the two builds with the same [SwiftUI iPad switch traces](../../interaction/convergence/desktop/ordinary/README.md). All three engines retained the same results. Across 243 measured release samples, mean absolute center and width errors were 1.20 and 2.80 pt. Across 227 independent samples the means were 1.55 and 3.87 pt. The first delayed sample in capture `A5RjcL` at 310.08 ms still differed by 21.08 pt in center and 55.5 pt in width. Replay uses the transformed face before clipping and controlled clocks. It cannot establish physical latency or pixel equality.

The [site checks](site.json) ran [Atlas](../../../site/scripts/test-atlas.mjs) and [the table](../../../site/scripts/test-table.mjs) from a fresh site build. The three browsers covered 180 Atlas states at 1× and 2× with a maximum chart center or edge error of 1 pt against the desktop fixtures. The table covered 12 configurations with 28 steps and 37 edits each. Chromium used software WebGPU for light 1× and the opaque path for the other desktop configurations. WebKit and Firefox exercised the opaque path. The tab parity, tab focus, tab search, table type, table scroll and table reflow regression suites passed. Physical devices, live screen-reader speech and GPU presentation cadence were outside this run.

## Repeat

Use an extracted `Glassloom-Web-dev-d137ac018e60.zip` with module `glassloom-0c462cb79ad71ac8`. Its SHA-256 is `d137ac018e60453d709361ab987ce35776f501c585c7fa1866778be5d96afd75`. Run from the checkout with the site's Playwright browsers installed.

```sh
export GLASSLOOM_WEB_PACKAGE=/path/to/unpacked/glassloom-web
GLASSLOOM_ATLAS_CAPTURES="$PWD/target/atlas-crops" \
  node site/scripts/test-atlas-adaptive.mjs "$GLASSLOOM_WEB_PACKAGE"
node site/scripts/test-tab-landing.mjs
node site/scripts/test-tab-search.mjs
for suite in tab-parity tab-focus table-type table-scroll table-reflow
do
  node "site/scripts/test-$suite.mjs" "$GLASSLOOM_WEB_PACKAGE"/glassloom-*
done
```

For the comparison use a Web build from before `0f4fec425` with module `glassloom-41fd6f1ae5b7a19c`. Pass its outer directory followed by `--baseline` to the Atlas replay. Add `--compare /path/to/previous target/landings.json` to the landing replay.
