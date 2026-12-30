# Device changes during command dismissal

**An interrupted press now stays cancelled when a device reconnects immediately.** All 24 interrupted actions were blocked and all 24 fresh actions ran once on the current target.

The [command menu](../../../../ports/web/commands.mjs) closes before it restores focus. A focus handler can remove the source and immediately supply another valid one. Previously the availability check passed and the original action ran. In the camera example, that opened a new stream without a fresh command.

When a source disconnects or changes, the host calls `commands.close()`. This now cancels an action awaiting focus return, including when the menu has already disappeared. Use `commands.close(false)` when focus should move elsewhere. The host still owns device selection, permissions and stream cleanup.

## Focus return

On December 30, 2026, the [menu replay](../../../../site/scripts/test-menu-focus.mjs) compared `glassloom-46b566800928947a` from `ec873ef9f` with `glassloom-3ed4eb18b045a736`. Only `commands.mjs` differed between these module folders.

| Observation | [Before](before.jsonl) | [After](after.jsonl) |
| --- | ---: | ---: |
| Old action ran after reconnection | 12/12 | 0/12 |
| Old action ran after target replacement | 12/12 | 0/12 |
| Fresh action reached the current target once | 24/24 | 24/24 |
| Existing focus and dismissal checks passed | 84/84 | 84/84 |

Playwright drove Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 headlessly on macOS 27.3.1 (26C91). Each engine exercised a document and a closed shadow root at 390 × 844 CSS px and 2× scale. Light appearance used keyboard input with normal motion. Dark appearance used browser-routed touch with Reduce Motion. The first keyboard opening was programmatic. Fresh keyboard presses used Arrow Down and Enter.

## Camera lifetime

Three full Chromium runs produced byte-identical [17-state reports](camera.json) with a generated 160 × 120 video stream. After a denied request the request count stayed at one through reconnection. Only a fresh Take Photo opened the stream. The keyboard and pointer imports retained all four expected gray levels. Revoking camera permission in the isolated browser context while a stream result was delayed left the previous import count unchanged.

The [host fixture](../../../../site/scripts/device-import-fixture.mjs) also cancels on `pagehide`. The [runner](../../../../site/scripts/test-device-import.mjs) navigated away once with a preview and once with a pending request. In the second case it delivered the delayed stream during the same trusted event. A final listener recorded both outcomes before document teardown. In each case the menu was closed, the video detached, the track ended and no image was imported. Across the three capture documents all eleven generated video tracks ended.

From the repository root, use a fresh destination and install Playwright's full Chromium, Firefox and WebKit browsers.

```sh
node ports/web/build.mjs target/import-preview
export GLASSLOOM_WEB_PACKAGE="$PWD/target/import-preview"
node site/scripts/test-menu-focus.mjs
node site/scripts/test-device-import.mjs
```

This remains partial evidence for `ImportFromDevicesCommands`. Neither a system camera nor a microphone was used. Physical device changes, OS prompts, real paired-device transfers, page cache restoration, spoken announcements and matched SwiftUI appearance remain open.
