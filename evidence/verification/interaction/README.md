# Return during a Web dialog transition

On December 28, 2026, we used Playwright on macOS 27.3.1 (26C91) with headless Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1. Each browser generated its own button clicks from the automated key sequence.

The [SwiftUI sheet comparison](../../../docs/research.md#desktop-confirmation-sheet) shows Cancel receiving focus on entry, Tab and Shift-Tab cycling between the actions, Space following focus, and focus returning to the opener. The optional safe default accepts Return from Cancel. The Web comparison checks these behaviors in a two-action dialog. Holding Return through a focus change is an additional regression case.

## Results

All three browsers showed the same behavior. Each row starts from a fresh instance.

| Sequence | Before (`6d2dfc829`) | After |
| --- | --- | --- |
| Hold Return on the confirmation opener for three key downs | Opened, canceled, reopened | Opened once and stayed on Cancel |
| Hold Return on the popover opener for three key downs | Opened, canceled, reopened | Opened once and stayed on Cancel |
| Release and press Return again on the safe default, with one repeat | Accepted once, reopened | Accepted once, returned focus to the opener |
| Return when an ancestor disables the default action | Accepted | Stayed open |
| Host prevents Return in a key handler | Accepted | Stayed open |
| Return between composition start and end with the event flag missing | Accepted | Stayed open |

The [input suite](../../../site/scripts/test-control-input.mjs) exercised all three panel configurations with standard and reduced motion, for 18 runs. The confirmation checks also cover form submission, canceled activation, a fresh Space after the held Return and focus cycling. The popover still inserted two newlines in a text area. Composition boundaries and macOS Option-Tab used explicit DOM events. Physical keyboard timing, real input methods, screen reader speech and the displayed animation remain unverified.

A packaged replay passed all 360 menu interruption cases, four browser-routed touch configurations and the light menu handoff comparisons against the [iPhone and iPad reference](../../interaction/convergence/menu/README.md).

## Repeat

Run from the repository root with the site's dependencies and browsers installed. Choose a fresh destination for the package.

```sh
node site/scripts/test-control-input.mjs
node ports/web/build.mjs target/dialog-replay
node site/scripts/test-menu-interruptions.mjs target/dialog-replay
node site/scripts/test-menu-handoff.mjs target/dialog-replay
```
