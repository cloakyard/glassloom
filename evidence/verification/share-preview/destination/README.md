# Web Share through the system Files destination

On December 30, 2026, the Web control completed a local handoff and recovered from both kinds of cancellation on an [iPhone 17](iPhone-17.json) and an [iPad A16](iPad-A16.json). XCTest used simulated touch in disposable iOS and iPadOS 27.3 simulators on macOS 27.3.1 with Xcode 27.3. The WKWebView host loaded the same module as the extracted 0.3 development package, `glassloom-67ec106dc39ec3c7`, over loopback.

## What the system received

The [test page](../../../../reference/search-web/ShareDestination.html) calls the packaged control with no replacement share or copy functions. Its test content is the same word, “Lagoon”, used by [SwiftUI](../../../../reference/catalog/AdaptivePage.swift). The [XCTest](../../../../reference/search-web/ShareDestinationTests.swift) reads the label and bounds from the system accessibility tree.

| Stage | Expected behavior on both devices |
| --- | --- |
| Scripted activation without a tap | The request fails and leaves the original button ready to retry. |
| Tap inside a frame denied Web Share by Permissions Policy | The preview opens with Choose disabled. WebKit reports active user input, rejects the capability check and returns NotAllowedError on a separate direct probe. |
| Tap Choose, then dismiss the system sheet | The result is Cancelled. No destination opens. |
| Tap Save to Files, then cancel in the picker | Dismissing the remaining system sheet reports Cancelled again. |
| Retry and save to local device storage | The result is HandedOff. The runner reads the simulator’s local Files provider before deleting the simulator. The only exported file is text.txt containing exactly the six bytes of Lagoon. |
| Switch to Files and back | WebKit reports hidden then visible. The launcher reopens, and Cancel dismisses the fresh review once. |

The controller returned focus, removed the reviewed text and cleared both busy flags after all five main-page outcomes. All three system presentations per simulator matched the [SwiftUI header](../README.md) width and height within one point. The phone measured 384 × 107.67 pt and the tablet 375 × 96.5 pt. Popover origin depends on the launcher and is excluded.

## Other browser paths

The [preview comparisons](../README.md) exercise the icon and image order, voice labels in the accessible tree, 44 px controls, light and dark appearance, motion and reduced motion, Escape and Return. The [handoff replay](../../share-handoff/README.md) covers competing dialogs and stale actions. The [shared Rust and Web fixtures](../../../../crates/glassloom/tests/share-items.json) check canonical URLs and exact text snapshots. The browser suite adds four invalid JavaScript inputs and tries both actions, giving 46 checks per browser.

This evidence covers Web Share to a local installed destination. System policy denial and user cancellation are separate outcomes. It does not establish remote delivery, speech output, physical touch timing or native desktop sharing. Browser tests outside the simulators use isolated adapters.

## Reproduce

Close the virtual machines before starting simulators. Use an extracted preview directory for `WEB`. The live check expects English system controls and runs one temporary simulator at a time.

```sh
python3 scripts/check-webkit-share --check-recorded
python3 scripts/test_share_destination.py
python3 scripts/check-webkit-share "$WEB" target/share-destination
cargo test --locked -p glassloom --test share_items
node site/scripts/test-share-items.mjs "$WEB"
node site/scripts/test-share-handoff.mjs "$WEB"
node site/scripts/test-share-preview.mjs "$WEB" > target/share-reviews.jsonl
python3 scripts/verify-share-preview.py --web target/share-reviews.jsonl
```
