# When the parent and caption are both on other origins

The [replay](../../../../site/scripts/test-panel-parent.mjs) mounts the public MenuBarExtra panel inside an iframe. Its caption editor lives in another iframe, either directly in Capture or in a nested Help dialog. The outer page, app and editor have three distinct loopback origins. Playwright serves the files locally. The app sees neither a parent frame element nor a caption document. Neither neighbor forwards events.

On December 30, 2026, headless Playwright tested `glassloom-212af6cf27b3c877` on macOS 27.3.1 (26C91). Each engine ran both placements with mouse input in a light 500 px frame with reduced motion and emulated touch in a dark 390 px frame with ordinary motion. Both profiles used browser keyboard input.

| Engine | Completed brief trips that left the panel open | Time outside | Sustained exits that closed all panels and preserved typing |
| --- | ---: | ---: | ---: |
| Chromium 161.0.8219.4 | 4 of 4 | 24–49.7 ms | 4 of 4 |
| Firefox 162.0.1 | 3 of 3 | 25–40 ms | 4 of 4 |
| WebKit 27.2 | 4 of 4 | 24–27 ms | 4 of 4 |

## Interpreting the [recording](results.json)

The driver types `x` into the caption. After two fresh app focus checks, it calls `focus()` on the outer input, requests a 20 ms wait, then tries to return to the caption. The outer input's trusted focus and blur events measure the actual time away. The app counts calls to its native `document.hasFocus()` that returned false and records window blur events.

**The app missed all 11 completed round trips.** No app window blur fired, and no check saw focus outside during those trips. Capture and all six nested Help dialogs stayed open for another 250 ms. The next key produced `xy` in the original caption. On the twelfth attempt, Firefox with emulated touch and the direct editor, one check saw focus outside. Capture closed and the outer input recorded no blur. The duration is `null` because there was no completed trip.

For the sustained exit, the driver clicks or taps the outer field, types `a`, waits 350 ms and types `b` without refocusing. All 12 cases closed Capture and any nested Help, cleared the corresponding expansion states and left `ab` in the focused outer field. No command fired.

The [accessible-parent test](../README.md#when-focus-leaves-and-returns-immediately) covers a different case. Here the app can miss a transfer between its 100 ms checks. The count can vary with scheduling. Keep a keyboard route back to the panel and a visible close action. These in-page tests leave physical touch, assistive feedback, suspended tabs and separate windows unverified. They grant no additional release credit.

## Replay

Set `WEB` to the extracted glassloom-web directory. From the repository root with the site's Playwright browsers installed, run

```sh
node site/scripts/test-panel-parent.mjs "$WEB"/glassloom-* > target/status-parent.json
```

The script checks focus, typing, dialog and expansion states, unintended activation and page errors. A short departure may close the panel or pass between checks. The result records which happened.
