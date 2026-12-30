# Editing while a sheet is being resized

In all 24 [earlier runs](before.jsonl), pressing Tab five times left focus on the grip. A button inside a collapsed disclosure still had a layout box, so the loop tried to focus it on every press. Shift-Tab reached a locked panel. The loop also missed both editable fields because the browser reported a tab index of −1.

The [shared loop for sheets and Settings](../../../../ports/web/contact.mjs) now checks visibility as it walks to the next available stop. It includes the disclosure summary and editing hosts, skips nested editable spans and respects explicit negative tab indices. [Sheets](../../../../ports/web/presentation.mjs) also leave the input method in control of its keys during a pull.

| Observation | [Previous package](before.jsonl) | [Revised package](after.jsonl) |
| --- | ---: | ---: |
| Tab reached both editors and wrapped in both directions | 0/24 | 24/24 |
| Opening the disclosure added Copy immediately after its summary | 0/24 | 24/24 |
| Disabling the focused Copy command let Tab continue to the title | 0/24 | 24/24 |
| The input method retained Tab and Escape during composition | 0/24 | 24/24 |
| Chromium replaced the marked range with the single committed character | 0/8 | 8/8 |

In Chromium, a browser-owned composition marked **みず**. An intermediate Tab moved focus away and left **みず水** after conversion. In the revised package the result was **水** in all eight runs. The next Tab reached Done.

The sheet started at 360 CSS px. End committed 640 px. A 160 px pull on the body previewed 480 px. Previously, Escape during composition interrupted the drag, and the next Escape dismissed the sheet. The preview now stays at 480 px through composition. After composition ends, Escape cancels the pull, restores 640 px and keeps the sheet open. A late lift adds no change. A separate Escape returns focus to the opener.

## iOS and iPadOS editing after a drag

The [WKWebView fixture](../../../../reference/search-web/SheetEditing.html) loaded the same extracted ZIP on an [iPhone 17](mobile/iPhone-17.json) and [iPad A16](mobile/iPad-A16.json) in portrait. The [XCTest](../../../../reference/search-web/SheetEditingTests.swift) ran on December 30, 2026 with Xcode 27.3 (27C47), macOS 27.3.1 and iOS and iPadOS 27.3 (24C64). Both simulators delivered trusted touch, text input, Tab and Shift-Tab. Each run dragged the grip up by 55% of the screen height and committed one expansion, to 812 CSS px on the phone and 1,128 on the tablet.

We tapped Name and typed **7** with the software keyboard visible. Tab skipped a locked panel and reached Caption, a plain-text editing host. Typing **8** reached Caption without another tap. Shift-Tab returned to Name. Closing preserved both values and returned focus to Show notes.

An initial phone run missed Close immediately after Shift-Tab. On replay the visual viewport offset changed from 379 to 283 CSS px while its height stayed at 478. The Close center moved from y = 95 to 191. The test now waits for eight consecutive animation frames with stable geometry, focus on Name and a successful hit test. The delivered tap landed on the measured center on the phone and 1 px to its right on the tablet. Tapping during keyboard movement and using a system input method to convert marked text on the simulators remain unverified.

In [two more iPhone launches](mobile/coordinates.json), XCTest addressed the screen coordinates directly after Shift-Tab. The tap at (201, 95) arrived after 584 ms, when the button had moved away. It hit the dialog background and dismissed the sheet without clicking Close. The tap at (201, 191) arrived after 998 ms and delivered a trusted click to Close. Both returned focus to Show notes. The viewport had moved by 183 and 200 ms respectively, so neither run measures a tap in flight. A test that checks dismissal alone would miss this distinction.

The [runner](../../../../scripts/check-webkit-sheet-editing) checks saved traces offline. A fresh replay needs Xcode, XcodeGen and the iOS 27.3 runtime, and runs one simulator at a time.

```sh
python3 scripts/check-webkit-sheet-editing --check-recorded
python3 scripts/check-webkit-sheet-editing /path/to/glassloom-web target/sheet-editing-new
```

## Browser scope and replay

On December 30, 2026 the [test](../../../../site/scripts/test-sheet-editing.mjs) ran on macOS 27.3.1 (26C91) in headless Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2. Each module ran at 402 × 874 at 3× and 820 × 1180 at 2×, in light and dark, with standard and reduced motion. Tab traversal, disclosure expansion, End and the final Escape used browser keyboard input. The pull, composition boundaries and intermediate keys used scripted events. Chromium additionally used its input protocol for the marked range and replacement. Physical touch, system input method candidate windows, VoiceOver and simultaneous hardware input remain unverified.

The [existing SwiftUI comparison](../../sheet-parity/README.md) used simulated touch on iOS and iPadOS 27.3 (24C64). It covers sheet geometry and drag outcomes. These editing sequences have no matched SwiftUI recording.

The [sheet replay](../../../../site/scripts/test-sheet-parity.mjs) captured both stops again with the new modules. All 24 rendered RGB images matched the [earlier browser images](../../sheet-parity/web/after/) pixel for pixel. The [grader](../../../../scripts/verify-sheet-parity.py) passed the original SwiftUI geometry checks with those captures and the six fresh [edge tests](../../../../site/scripts/test-sheet-edges.mjs). The package extracted from `Glassloom-Web-dev-7630d444c32f.zip` produced identical editing records to the direct build.

From the repository root, pass the directory containing the versioned modules. The optional second run records the older behavior.

```sh
node site/scripts/test-sheet-editing.mjs /path/to/glassloom-web
node site/scripts/test-sheet-editing.mjs /path/to/previous/glassloom-web --baseline
```

To compare the captured sheet positions against SwiftUI, point `module` at the versioned directory inside the package.

```sh
module=/path/to/glassloom-web/glassloom-3404ebfe8d5762c0
out=$(mktemp -d)
node site/scripts/test-sheet-parity.mjs "$out" "$module"
node site/scripts/test-sheet-edges.mjs "$module" > "$out/edges.json"
python3 scripts/verify-sheet-parity.py --web "$out/after" --edges "$out/edges.json"
```

## Other controls in the same Web package

The shared contact module also ships with menus, Search and drag controls. We reran these checks on the extracted ZIP in the same three engines. The tests combine browser input with scripted contacts and controlled animation clocks. Their geometry and callback measurements do not establish display frame rates.

| Check | Result |
| --- | --- |
| [Menu reveal and return](../../../interaction/convergence/menu/README.md) | 360 interruptions passed. Across both appearances 108 reversals preserved the clip with a maximum trigger opacity change below 0.0003. All 96 early releases preserved its size. |
| [Search expansion](../../../interaction/convergence/search-web/README.md) | 1,368 edge samples against the three iOS 27.3 recordings had a 2.14 CSS px mean absolute difference. The worst sample still differed by 36.25 px at 50 ms. |
| [Tablet Search](../../../interaction/convergence/search-web/tablet/clock/README.md) | All three browsers passed the tap and hold checks against six iPadOS 27.3 gestures, using both visible and input receipt clocks. The two clocks still produce different errors during the first 100 ms. |
| [Search focus](../../../../site/scripts/test-search-handoff.mjs) and [Back](../../../../site/scripts/test-search-pressure.mjs) | 180 focus and completion cases, 144 focus loss cases and 12 disabled exits passed. Compact Back passed 374 reversals and 1,369 interruptions. |
| [Media slider](../../../../site/scripts/test-slider-handoff.mjs) | 720 handoffs preserved the size, position and optical parameters of the moving thumb. Sparse and full samples produced the same path. |
| [Tabs](../../../../site/scripts/test-tab-grip.mjs) and [swipe actions](../../../../site/scripts/test-swipe-interrupt.mjs) | 1,728 tab lifts recorded no missed starts. All 1,248 interrupted row swipes passed in both layout directions at simulated 60 and 120 Hz. |

```sh
export GLASSLOOM_WEB_PACKAGE=/path/to/glassloom-web
for test in menu-interruptions menu-handoff search-handoff; do
  node "site/scripts/test-$test.mjs" "$GLASSLOOM_WEB_PACKAGE"
done
node site/scripts/test-menu-handoff.mjs "$GLASSLOOM_WEB_PACKAGE" --dark
for test in search-reduced search-pressure tab-search search-focus-loss search-disabled-exit; do
  node "site/scripts/test-$test.mjs"
done
node site/scripts/test-search-tablet.mjs --tap-clock
for test in slider-handoff tab-grip swipe-interrupt; do
  node "site/scripts/test-$test.mjs" "$GLASSLOOM_WEB_PACKAGE"/glassloom-*
done
```
