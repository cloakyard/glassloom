# Web menu presses during reveal and dismissal

A finger could land on an invisible row, stay still through the reveal and run its command on lift. The [shared menu](../../../ports/web/menu-motion.mjs) now rejects that initial press. A drag that starts on the opener can still follow a command as its label appears.

The [command bar](../../../ports/web/commands.mjs) accepts only the current menu’s rows. Closing a menu clears those associations before focus returns to the editor or, if unavailable, the opener. A retained button from an earlier view can no longer apply its action to the newly selected map.

## Browser results

On December 28, 2026 we ran Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 headlessly on macOS 27.3.1 (26C91). Each engine used 402 × 874 CSS px at 3× and 820 × 1180 at 2×, both directions and both motion preferences. The [test](../../../site/scripts/test-menu-ownership.mjs) compared the extracted ZIP module `glassloom-137cb786eb5075ca` with a local build `glassloom-215300eef1b670ad`. The local build and source produced identical JSON.

| Expected result | [Previous](before.json) | [Revised](after.json) |
| --- | ---: | ---: |
| Ignore a touch or pen press that starts on an invisible row | 0/24 | 24/24 |
| Ignore the same synthetic mouse click | 12/12 | 12/12 |
| Ignore old rows after removal, dismissal, reopen or reinsertion | 0/96 | 96/96 |
| Return focus to the opener if the editor is disabled or inert | 0/48 | 48/48 |
| Return focus if the editor is hidden or removed | 48/48 | 48/48 |
| Ignore an ARIA-disabled row, including re-enable before lift | 0/48 | 48/48 |
| Arrow Down skips an ARIA-disabled row | 0/24 | 24/24 |
| Arrow Down leaves a disabled trigger closed | 0/24 | 24/24 |
| Invoke a visible command once and restore the editor | 24/24 | 24/24 |

The 348 cases use dispatched events or application clicks. At 130 ms the opening mask already covers the first row but the label has zero opacity. The test pauses there, presses the row, finishes the reveal and lifts. With Reduce Motion the reveal is immediate, so the invisible-row cases run only at normal motion.

We also routed presses through each browser. All 12 mouse holds used to move focus to the rejected command. All four Chromium touch holds ran it. All 16 now keep the menu open with focus on the panel. A fresh press at the same point invoked the visible command exactly once in every trial.

## Keyboard and accessible commands

In 24 [packaged browser runs](after.json), Playwright found one named Layers menu with four menu items. Satellite exposed its disabled state and the opener exposed its expanded state in the accessibility tree. Arrow Up wrapped from Contours to Terrain, skipping Satellite. Arrow Down returned to Contours, typing R selected Relief and Escape restored the editor without invoking a command. All 24 menus disappeared from the accessible tree on dismissal. These checks cover accessible names, roles, states and keyboard focus. They do not measure screen reader speech.

## SwiftUI comparison and limitations

The [gesture replay](gestures.txt) used the [SwiftUI Layers recordings](../../interaction/convergence/menu/README.md) on iPhone 17 and iPad A16 simulators running iOS and iPadOS 27.3 (24C64). Seven recorded drags in two appearances on each simulator matched the selected value, callback count and open state in all three engines, 84 comparisons. All 360 separate toolbar interruption cases passed. The host mutation and focus cases above test the Web contract independently.

The [motion replay](handoff.txt) measured 96 slide handoffs, 96 early lifts and 108 reversals. The largest slide size discontinuity was under 0.001 CSS px. None of the early lifts changed the trigger size at release. The 24 synthetic touch and pen holds opened in 201–211 ms. A 110 ms task across the 200 ms deadline delayed 24 further openings to 235–245 ms. The fast return on the dark iPad scene still differs by 11.86 pt in width and 15.44 pt in height on average using the peak-aligned WebKit comparison. Physical finger and Pencil input, composited edges and display latency remain unverified.

## Reproduce

Run from the repository root with Playwright and the site dependencies installed. Set `web` to an extracted Web package or the output directory of `ports/web/build.mjs`. The SwiftUI input replay builds a temporary module from source.

```sh
node site/scripts/test-menu-ownership.mjs "$web"
node site/scripts/test-menu-interruptions.mjs "$web"
node site/scripts/test-menu-handoff.mjs "$web" --timed
node site/scripts/test-menu-handoff.mjs "$web" --timed --dark
for engine in chromium firefox webkit; do
  node site/scripts/replay-menu-input.mjs evidence/interaction/convergence/menu/study "$engine"
done
```
