# Web menu focus and interrupted commands

Closing Edit can return focus to an editor whose focus handler changes the app. The [command bar](../../../ports/web/commands.mjs) used to run the previous command even if that handler destroyed the menu or opened a replacement. If the handler moved focus to a new input on Escape, the opener took it back and the first keystroke was lost.

The controller now respects a focus redirect, including a move outside a closed shadow root. It checks whether another menu opened during dismissal, even if the host closed it immediately. Before invoking a command, it checks whether the controller is still mounted and the command is still enabled for the original target.

## Results

The [replay](../../../site/scripts/test-menu-focus.mjs) compared local Web builds `glassloom-822f076d84f558cd` from `937f24b8d` and `glassloom-beda9dc86421c403` with the fix.

| Expected behavior | [Before](before.jsonl) | [After](after.jsonl) |
| --- | ---: | ---: |
| Run Edit on Lake once and return focus to the editor | 12/12 | 12/12 |
| On Escape, keep the redirected focus and type x in the new field | 0/12 | 12/12 |
| Cancel Edit when the host disables the command | 0/12 | 12/12 |
| Cancel Edit when the host destroys the controller | 0/12 | 12/12 |
| Leave View open for River without running Edit on Lake | 0/12 | 12/12 |
| Cancel Edit if the host opens and immediately closes View | 0/12 | 12/12 |
| During Arrow Right, respect the host's dismissal of View | 0/12 | 12/12 |
| Total | 12/84 | 84/84 |

On December 29, 2026, Playwright ran Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 headlessly on macOS 27.3.1 (26C91). Each engine used a 390 × 844 CSS px viewport at 2× with both document and closed shadow roots. In light appearance with ordinary motion, the replay clicked the opener programmatically, focused a row and used Enter. In dark appearance with Reduce Motion, browser-routed touch taps opened the menu and activated a row. The redirect and switch cases used Escape and Arrow Right after each opening method.

These checks cover callback counts, open menus, focus and typed text. Physical touch, assistive technology announcements and visual or motion parity with SwiftUI remain outside this replay.

## Reproduce

With site dependencies and Playwright browsers installed, run either command from the repository root. The second uses an unpacked Web package.

```sh
node site/scripts/test-menu-focus.mjs
GLASSLOOM_WEB_PACKAGE=/path/to/unpacked/web node site/scripts/test-menu-focus.mjs
```
