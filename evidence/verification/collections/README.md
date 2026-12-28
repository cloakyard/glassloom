# Folders, sections and keyed rows

This review supports representative List, Section and ForEach verification on macOS, Linux, Windows and Web for a single-selection sidebar. The transparent Group workflow also covers keyboard and accessible order on Web. A [separate Mac comparison](../group/README.md) checks restored children. Interactive traversal still needs AT-SPI and UI Automation comparisons on Linux and Windows. The comparisons use settled states. They leave the animation between captures open.

## Keeping the active item visible

[Before the fix](before.json), deleting the focused last item moved focus to the first remaining item. Its top edge stayed 226 CSS px above the 126 px viewport in all three browsers and both appearances. Moving a focused item below the fold also left it offscreen in Firefox and WebKit. The [tree controller](../../../ports/web/collections.mjs) now scrolls its own viewport after a focused row moves or is replaced. The [new replay](web.json) finds the replacement at the top in all six cases. A refresh with an unchanged row preserves a manual scroll. When an outside button has focus, an update leaves both that focus and the scroll offset alone.

The [SwiftUI keyboard replay](../../../reference/interaction/sidebar-scroll.steps) moves down to Projects and back to Inbox. The last row has 10 pt of space below it when revealed from below the viewport. Web previously stopped flush with the lower edge. The [stylesheet](../../../ports/web/layout.css) now supplies the trailing space only when an overflowing tree needs it.

| Viewport height | SwiftUI offset at Projects | Previous Web | Current Web and Windows |
| --- | ---: | ---: | ---: |
| [192 pt](../../interaction/sidebar/scroll/windows/light/results.json) | 74 | 64 | 74 |
| [215 pt](../../interaction/sidebar/scroll-215/windows/light/results.json) | 51 | 41 | 51 |

All 72 Web and 24 Windows offsets match the native 12-step sequences. The separate bordered tree has three 32 px slots. At 95 px high it scrolls 11 px to reveal the final row. Returning to 96 px removes the scrollbar and restores zero offset. The browser checks also exercise taller panes, filtering down to one item and cleanup on unmount.

## What the tests cover

The [SwiftUI reference](../../../reference/interaction/SidebarReference.swift) uses a 248 pt sidebar, two sections, nested disclosures and a keyed Favorites collection. The [capture conditions](../../interaction/sidebar/light/swiftui/conditions.json) record macOS 27.2.1 (26B131) at 2× with standard motion, contrast and transparency. The [20 inputs](../../../reference/interaction/sidebar.steps) combine pointer clicks, arrows, reversing rows, inserting Shared and removing it. Saved stays selected as its center moves from 80 to 48 to 80 to 48 and back to 80 pt. Four checkpoints deliberately hide the selected child. A different row must never inherit its highlight.

| Platform | Representative checks | Remaining limits |
| --- | --- | --- |
| [Mac Metal](../../interaction/sidebar/results.json) | 40 light and dark states at 2×. [AppKit](../../interaction/outlines/sidebar/light/gpui/outline.jsonl) preserved both heading names and Saved’s object identity. [Paged navigation](../../interaction/outlines/navigation/results.json) covers deletion and stale references in 38 states. An [external AX client](../../interaction/outlines/client/sidebar.json) checked seven states including press and scroll to visible. | The supplementary AppKit traces ran on macOS 26.7.3 at 1× with reduced motion and transparency. VoiceOver speech remains open. |
| [Linux](../../interaction/sidebar/linux/light/results.json) | 160 light and dark states on X11 and Wayland at 1× and 2× with llvmpipe. [AT-SPI](../../interaction/library-actions/linux/light/x11-1/observations.json) kept the Places heading above its rows through selection, deletion and navigation in 24 samples. | [Orca](../../interaction/sidebar/speech/summary.json) reported 44 correct focus states but 42 matching announcements. The first Inbox announcement was missing on both X11 scales. The separate [disclosure trace](../../interaction/sidebar/linux/light/x11-1/access.json) changes the button label while the expanded flag remains false. |
| [Windows](../../interaction/sidebar/windows/light/observations.json) | Windows Server 2022 build 20348 at 96 DPI in light. UI Automation reported both heading positions, named TreeItems, tree focus and the visible selection over 20 states. | Dark appearance, additional scale factors and Narrator remain open. |
| [Web](web.json) | Chromium, Firefox and WebKit on macOS 27.3.1 (26C91) at 2×. Across 120 desktop states the browser checked named groups, row order, selection, badge labels, focus and a single tab stop. The focused editor kept its DOM identity, text and backward selection through 24 keyed edits. Six emulated touch runs checked a 44 px row, disclosure, badge tap, empty filter recovery and mirrored navigation. | Browser measurements use CSS boxes and accessible roles. Physical touch, speech and pixel color comparisons remain open. |

Across the 220 desktop states, header centers differed by at most 0.75 pt and badge trailing edges by 1 pt. The Linux speech gap remains a release follow-up. These checks do not cover pinned or collapsible section headers, multiple selection, drag reordering or non-list identity.

## Transparent groups

The [SwiftUI markers](../../../reference/interaction/FormReference.swift) apply 4 pt insets to both children of a Group, leaving the next sibling untouched. The [desktop form checks](../forms/README.md) match their edges and pointer hits. The new [Web replay](../../../site/scripts/test-collection-parity.mjs) uses the [showcase markup](../../../site/src/components/GroupScene.astro). All 24 wide, compact, mirrored and restored layouts match the reference boxes. Tab and reverse Tab pass through each individually named button without a stop on the group. Hiding the group leaves only the sibling exposed. Desktop markers are pointer targets and provide no equivalent proof of keyboard traversal.

## Reproduce

Run from the repository root with the existing Python image dependencies and site Playwright browsers. The [grader](../../../scripts/verify-collection-parity.py) also rejects nine deliberately corrupted observations.

```sh
python3 scripts/verify-collection-parity.py
mkdir -p target/refine-controls/collections
node site/scripts/test-collection-parity.mjs > target/refine-controls/collections/live.json
python3 scripts/verify-collection-parity.py --web target/refine-controls/collections/live.json
```

To test a package, pass its extracted module directory as the first argument to the Node script. The prior replay used `glassloom-69954b62a612c035` with `--baseline`. The source replay and the extracted `glassloom-d5b72579c77f4d37` ZIP produced byte-identical results.
