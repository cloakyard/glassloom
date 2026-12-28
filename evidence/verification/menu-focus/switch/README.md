# Switching command menus during focus restoration

Switching from Edit to View closes Edit and restores focus to its editor. If the editor's focus handler disabled View, the old [controller](../../../../ports/web/commands.mjs) still opened it. Down and Enter then ran a command against the newly selected document. A hidden or detached View opener could also accept a keyboard switch before dismissal began.

The controller now checks the destination before closing Edit and again after focus returns. An unavailable destination leaves Edit usable if dismissal has not started. If the destination becomes unavailable during dismissal, both menus stay closed and the editor retains focus. A valid switch picks up the current document.

## Results

The [replay](../../../../site/scripts/test-menu-switch.mjs) compared the extracted Web package `glassloom-83934282eb4d381e` at `4f8bcfbf9` with the local build `glassloom-e01756594a9221e3`. Only `commands.mjs` differed in the two module directories.

| Expected outcome | [Before](before.jsonl) | [After](after.jsonl) |
| --- | ---: | ---: |
| Keep Edit open if View is already disabled, ARIA-disabled, inert or inactive | 24/24 | 24/24 |
| Keep Edit open if View is already hidden, removed or moved outside the bar | 0/30 | 30/30 |
| Cancel the switch if restoration disables View, makes it inert or makes the menu inactive | 0/48 | 48/48 |
| Cancel the switch if restoration hides, removes or moves View outside the bar | 0/60 | 60/60 |
| Bind View to River when focus restoration changes the document from Lake | 12/12 | 12/12 |
| Total | 36/174 | 174/174 |

The December 29, 2026 run used Playwright headlessly on macOS 27.3.1 (26C91) with Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2. Each browser ran a left-to-right document and a right-to-left closed shadow root at 430 × 844 CSS px and 2×. Cases covered native and ARIA disablement, an inert parent, the hidden attribute, an ancestor with display none or hidden visibility, removal, relocation and the menu's active predicate.

Keyboard runs opened Edit with Down and switched with Right or Left according to direction. They used light appearance with ordinary motion. Dark appearance with Reduce Motion used browser touch taps on both openers. Only the keyboard runs addressed already unavailable targets. Every run then sent Down and Enter to check which action could actually execute. The traces record the open menu, expanded buttons, focus, whether the editor received focus during the switch, final dismissal with editor focus and the action target.

Physical touch, assistive technology speech, animation timing and SwiftUI visual comparisons remain unverified by this replay.

## Packaged build

Two builds of the 0.3 Web preview produced the same ZIP with SHA-256 `05f4f08cd04df1a4d819d9a0c2566a243c2c9d5e9248daf46d5cac6758f2ef8d`. All 84 file checksums passed. We ran the same 174 switches from the extracted `glassloom-37eb718f8da0e249` package. The trace matched [after.jsonl](after.jsonl) byte for byte.

The [iPhone 17](iPhone-17.json) and [iPad A16](iPad-A16.json) simulators on iOS and iPadOS 27.3 repeated the [WKWebView dismissal checks](../README.md#wkwebview-touch-checks) on this package. Four normal touch commands ran once each and four commands revoked during dismissal stayed cancelled. These checks exercise the Edit row in a document and a closed shadow root.

## Switching by touch

In the first iPhone layout the two openers were 138 CSS px wide with a 6 px gap. The touch panel expands over Edit and covered the center of View. XCTest aimed at View and [activated Apply Edit](overlap-iPhone-17.json). Only the first trial ran. This failed layout shows why an adjacent button’s frame alone cannot establish reachability.

The [fixture](../../../../reference/search-web/MenuFocusSwitch.html) now places the openers at opposite ends of the bar and keeps the packaged panel size and motion. The [test](../../../../reference/search-web/MenuFocusSwitchTests.swift) taps the center of each opener. It requires at least 44 pt of height. The [verifier](../../../../scripts/check-webkit-menu-focus) checks the trusted touch events, the document name passed to the command, expanded states and focus before and after each switch. The normal document uses left-to-right layout. The closed shadow root reverses the layout.

All 16 portrait trials passed on [iPhone 17](openers-iPhone-17.json) and [iPad A16](openers-iPad-A16.json) simulators running iOS and iPadOS 27.3. Four successful switches applied View to River exactly once after focus moved from Lake. Disabling, hiding or removing View during dismissal left the editor focused with both menus closed in the other 12 trials. The test waits for the initial reveal to finish. It leaves mid-reveal taps, tightly spaced bars, hardware touch and VoiceOver announcements open.

## Reproduce

With site dependencies and Playwright installed, run from the repository root. An extracted ZIP directory works in place of the build output.

```sh
out=$(mktemp -d)
node ports/web/build.mjs "$out/package"
node site/scripts/test-menu-switch.mjs "$out/package" > "$out/result.jsonl"
```

The test writes the observations before asserting. The previous package exits with 138 failed cases.

To run the mobile version, follow the [simulator prerequisites](../README.md#repeat-on-ios-and-ipados). Use the same package as above. The runner starts and deletes one simulator at a time.

```sh
python3 scripts/check-webkit-menu-focus --switch "$out/package" "$out/openers"
python3 scripts/check-webkit-menu-focus --check-recorded
```
