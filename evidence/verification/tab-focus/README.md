# Tab focus during a selection change

Opening Saved can put the cursor in its title field. The [Web tab controllers](../../../ports/web/navigation.mjs) used to focus the tab a second time after the app moved the cursor. Typing immediately lost the first letter. If a focus handler chose Trips or disposed of the controller, the previous selection could also reach the app after the switch. In the dock this could leave Trips visible while the saved destination was Saved.

The controllers now check who has focus after changing panels, respect transfers outside a shadow root, and skip callbacks for a destination that lost ownership. A dock can still recover keyboard focus when the browser drops it during a reorder.

## Results

On December 29, 2026 the [replay](../../../site/scripts/test-tab-focus.mjs) ran **264 sequences** per build on macOS 27.3.1 (26C91) with an M2 Max. The [previous build](before.json), `glassloom-78dd983b3ef23dc2` from `5d4abe190`, passed 80. The [revised build](after.json), `glassloom-c63d6c60d0543de0`, passed all 264. Each row below counts failed sequences.

| What went wrong | Previous | Revised |
| --- | ---: | ---: |
| A programmatic click took focus back from the title field | 24 | 0 |
| A controlled selection, disabled destination, blur or interrupted drag took focus from the editor | 48 | 0 |
| A click lost the handoff from an external button to an external field | 12 | 0 |
| Reordering interrupted a blur handler in Chromium | 4 | 0 |
| A callback reported a destination already replaced during focus | 48 | 0 |
| A callback ran after the controller was destroyed during focus | 48 | 0 |

Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 ran headless at 390 × 844 CSS px and 2× scale. The replay paired left-to-right with light appearance and standard motion, and right-to-left with dark appearance and reduced motion. It exercised plain tabs and the adaptive glass dock in the document and in an open shadow root. Each sequence used browser keyboard input for the first letter after navigation. Activations included arrow keys, programmatic button clicks, controlled updates and synthetic touch pointer events. All twelve interrupted drags cleared the held state before the late release and preserved the host selection.

Each result gives the visible tab, remembered dock destination (null for plain tabs), focus target, its value and the list of changes sent to the host. Home, Saved and Trips use keys `a`, `b` and `c`. Reorder adds a flag for a successful redirect from the blur handler. Chromium delivered that redirect. WebKit and Firefox detached the tab without it and recovered focus on the moved tab. The replay also verifies that exactly one selected item, one tab stop and one visible panel agree.

The [SwiftUI comparison](../tabs/README.md) records keyboard focus separately from selection. The sequences here check application callbacks and Web focus recovery. Physical touch, spoken feedback, mobile browser behavior and native visual agreement during these handoffs remain unverified.

## Reproduce

From the repository root with the site dependencies and Playwright browsers installed, use a fresh output directory. The regression test writes the complete report before failing on an incorrect handoff.

```sh
out=$(mktemp -d)
node ports/web/build.mjs "$out/web"
node site/scripts/test-tab-focus.mjs "$out"/web/glassloom-* > "$out/focus.json"
```

The same package passed `test-tab-parity.mjs`, `test-dock-feedback.mjs`, `test-dock-release.mjs` and `test-dock-scale.mjs` under `site/scripts/`. The source controls also passed `node site/scripts/test-control-input.mjs`.
