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

## WKWebView touch checks

The [iPhone 17](iPhone-17.json) and [iPad A16](iPad-A16.json) simulator replays on December 29, 2026 used iOS and iPadOS 27.3 (24C64), Xcode 27.3 (27C47) and macOS 27.3.1 (26C91). The staged module `glassloom-83934282eb4d381e` matched the extracted Web ZIP byte for byte. Its command handler matched the revised headless build.

The [XCTest](../../../reference/search-web/MenuFocusTests.swift) tapped the opener and then the visible Edit row in portrait orientation. Each row was at least 44 pt tall. The [page](../../../reference/search-web/MenuFocus.html) recorded trusted primary touch down and up events and trusted clicks. At the moment of the row click the menu was open and the command enabled. The read-only editor then received focus and either left Edit enabled or disabled it synchronously.

| Expected result across both devices and both roots | Previous | Current |
| --- | ---: | ---: |
| Run Edit on Lake exactly once in the normal case | 4/4 | 4/4 |
| Cancel Edit when the editor disables it during dismissal | 0/4 | 4/4 |
| Close the panel and leave focus on the editor in both cases | 8/8 | 8/8 |

Each device ran the same two cases in the document and a closed shadow root. The simulator checks cover only those two cases. They leave physical touch, the onscreen keyboard, VoiceOver speech and animation timing unverified.

## Repeat on iOS and iPadOS

Use a Mac with Xcode 27.3, the iOS 27.3 simulator runtime, XcodeGen, Python 3 and Node.js. Stop both VMs first. The [runner](../../../scripts/check-webkit-menu-focus) creates and deletes one temporary device at a time. It stages the packaged Web modules without modifying them.

```sh
out=$(mktemp -d)
node ports/web/build.mjs "$out/current"
mkdir "$out/source"
git archive 937f24b8d ports/web shaders LICENSE crates/glassloom/src/calibration.rs | tar -x -C "$out/source"
node "$out/source/ports/web/build.mjs" "$out/before"
python3 scripts/check-webkit-menu-focus "$out/current" "$out/results" --baseline "$out/before"
```

An extracted Web ZIP directory can replace `"$out/current"`. Omit `--baseline "$out/before"` for current-only verification. To check both saved traces without launching Xcode, run `python3 scripts/check-webkit-menu-focus --check-recorded`.
