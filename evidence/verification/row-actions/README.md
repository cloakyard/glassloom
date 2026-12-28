# Actions on a selected row

The December 28, 2026 comparison covers a two-command context menu, a review alert and a destructive confirmation. **The two row commands, review alert and destructive confirmation passed the representative workflow on all four targets.** The [grader](../../../scripts/verify-row-action-parity.py) rechecks the original desktop screenshots, text readbacks, accessibility observations and action counts, plus the new browser recordings.

## Focus on the Mac

The original [Mac capture](../../interaction/library-actions/results.json) exposed the right buttons while reporting the library window as focused. Glassloom now exposes a named, read-only `AXSheet` for the active prompt. Its actions remain separate buttons. After cancellation, the selected row regains focus even when the action was opened on a different row.

On macOS 27.3.1 (26C91), 2×, Keyboard Navigation off, the [fresh run](mac/results.json) recorded 16 steps per app and appearance. [All 12 Glassloom prompt states](mac/light/gpui/observations.json) across light and [dark](mac/dark/gpui/observations.json) focused the sheet and exposed its title and message. The panel bounds differed by at most 0.5 pt from SwiftUI. The list returned to Larch after cancellation, to the outline after removal and to Lake after Down Arrow. A first dark Glassloom run repeated the previous screenshot byte for byte at other-cancel. The grader rejected it. We repeated the full dark sequence and captured both appearances again on the final build.

Both apps used keyboard navigation, secondary clicks and menu item accessibility actions. For final removal, a SwiftUI `AXPress` attempt returned error −25205. The paired run used the original pointer click at the SwiftUI button's reported center and direct `AXPress` on Glassloom. Both recorded one review and one removal. The extra Shift-F10 path opens a menu only in Glassloom. Its review sheet is compared to the normal review action.

The [readback](mac/light/gpui/readback.json) retains the full-window Vision results. In three dimmed light frames, Vision read the numeral 4 as 1. A second pass over the same header pixels independently read “4 places”. The grader requires the cropped count in each of the 16 light Glassloom frames, checks the original image hashes and separately checks the accessibility tree. Run `scripts/compare-library --actions` from a logged-in Mac to repeat the comparison.

### Mac menu commands

In the [earlier replay](mac/focus-before.json) the commands belonged directly to the window. A request to focus Remove returned success but left Mark highlighted. Each visible panel now owns a named `AXMenu`. Its two `AXMenuItem` children report their own positions. Opening the menu with a secondary click or Shift-F10 focuses the menu for Larch. Setting `AXFocused` moves the highlight without activating the command. Escape returns to the selected row. In both appearances AppKit rejected the retained Remove action after dismissal and again after reopening with error −25202 (invalid element).

The [SwiftUI run](mac/light/swiftui/observations.json) reports `AXApplication` during tracking. Its menu includes the macOS Ask Siri field above the two app commands. The driver records the extra Down Arrow stop in the field before comparing the commands. Glassloom supplies just the two application commands. Their reported width was 126 pt in Glassloom and 180 pt in SwiftUI, with a 24 pt height in both. VoiceOver announcements and arbitrary menu contents remain unverified.

| Input after reaching the application commands | SwiftUI | Glassloom |
| --- | --- | --- |
| First command | [Mark](mac/light/swiftui/focus-first.png) | [Mark](mac/light/gpui/focus-first.png) |
| Down | [Remove](mac/light/swiftui/focus-second.png) | [Remove](mac/light/gpui/focus-second.png) |
| Up | [Mark](mac/dark/swiftui/focus-back.png) | [Mark](mac/dark/gpui/focus-back.png) |
| Direct focus request on Remove | The Down highlight supplies the color reference | [Remove](mac/dark/gpui/focus-request-second.png) |

Across 14 additional screenshots, the selected command's median interior color was RGB (52, 120, 246) in both apps. The grader checks the image hashes, highlight coverage, inactive command, selection flags and keyboard focus separately.

### Nested focus during reveal

A separate [observer](../../../reference/interaction/MenuFocus.swift) polled the Mac accessibility tree during the Layers fixture's local mouse clicks and keyboard events. In the [earlier version](mac/light/early-focus.txt) reopening Weight briefly returned focus to the window. The [light](mac/light/tree-focus.txt) and [dark](mac/dark/tree-focus.txt) runs now expose the Weight menu while the labels appear, followed by Fine. Down skips the disabled Medium item. Return selects Heavy once. The observer sleeps 30 ms between reads and collapses identical observations. An individual read can span two frames. The grader requires agreement between focus and selection at each command stop. This test does not establish presentation timing.

To repeat in a logged-in Mac session with Keyboard Navigation off, build the probe and run each appearance separately.

```sh
./scripts/prepare
cargo build --locked -p glassloom-probe
out=$(mktemp -d "$PWD/target/menu-focus.XXXXXX")
xcrun swiftc reference/interaction/MenuFocus.swift -o "$out/observe"
for theme in light dark; do
  GLASS_MENU_SUBMENUS=1 "${CARGO_TARGET_DIR:-target}/debug/glassloom-probe" --capture-menu "$out/$theme" "$theme" &
  pid=$!
  "$out/observe" "$pid" > "$out/$theme-focus.txt"
  wait "$pid"
done
```

## What changed in the Web library

A stale click from the previous review alert could approve removing another row. The [library controller](../../../ports/web/library.mjs) now binds each prompt's callbacks and animation to that presentation. It cancels those listeners on dismissal, handles native close and checks the dialog is open before accepting. Keeping Return down while focus moves onto the default button no longer accepts the new alert.

| Input | [Previous package](before.json) | [Current run](web.json) |
| --- | --- | --- |
| Activate the detached review button while Remove Lagoon is open | 6 unintended removals | All 6 confirmations still open, 4 places left |
| Keep Return down when the review command opens its alert | 6 unintended reviews | All 6 alerts await a fresh press |
| Call native close, then activate the old Remove button in the same task | 6 unintended removals | All 6 lists retain their 4 places |
| Hold Pine, slide onto Remove and release | All 6 menus stayed open | All 6 show Remove Pine and keep Lake selected |

The first two interruptions run in sequence. The grader checks the new review count separately from cumulative removals. The third uses a fresh list. Each run used one of Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 on macOS 27.3.1 (26C91) at 390 × 844 CSS px, 2×. The baseline came from `glassloom-d5b72579c77f4d37`. Input included Playwright mouse and keyboard, synthetic touch pointers and direct dispatch to previously retained button references.

The library uses the [shared touch reveal](../../interaction/convergence/menu/README.md) at the held point or toolbar button. The user can keep the original contact, slide to a command and lift once. In light appearance the menu and dialog used the shared 400 ms timelines. In dark appearance with Reduce Motion both durations dropped to zero. Each command was at least 44 CSS px tall. These are configured durations. The slide probe waited for visible ink before moving. The [showcase replay](../../../site/scripts/test-library.mjs) additionally passed in both appearances in all three browsers with the opaque fallback, including Chromium touch emulation, 320 px enlarged text, scrolling and focus return. The separate [Orca recording](../../web/access.json) preserved all 21 expected utterances across the three engines for menu commands, review, return and the destructive question and choices.

The tablet replay used 820 × 1180 CSS px at 2×. WebKit delivered a mouse-typed click after a touch. We now use the [same touch tracking as the toolbar](../../../ports/web/contact.mjs), consuming each hint on a hold or click. All 30 input checks passed. Taps and holds use the direct menu, while mouse, keyboard and a delayed synthetic click keep the desktop menu. Reduce Motion suppresses the animation in either case.

## Comparison with SwiftUI

The [SwiftUI fixture](../../../reference/interaction/LibraryReference.swift) ran on macOS 27.2.1 (26B131), 2×, light and dark, with Keyboard Navigation off. The [driver](../../../reference/interaction/LibraryActions.swift) selected Larch, right-clicked Lagoon and verified that only Lagoon was offered for review. Escape cancelled. Return marked Larch once. Clicking outside or pressing Return on the destructive prompt left removal pending. Explicit Remove cleared the selection and Down selected Lake from three places. SwiftUI ignored Shift-F10. On the other targets we compared the shortcut with the equivalent pointer menu and alert.

| Platform | Evidence and limits |
| --- | --- |
| [Original Mac Metal capture](../../interaction/library-actions/results.json) | 32 states in both appearances. The correct AX menu items, alert titles and buttons appeared, with no commands left from the previous sheet. Across all 32 states the focused element was the Place Library **AXWindow**. SwiftUI reported AXOutline in 20 states, AXSheet in 10 and AXApplication in 2. Pointer input at AX bounds and keys confirmed the correct action. The new Mac comparison above adds direct removal and sheet and row focus checks. |
| [Linux light](../../interaction/library-actions/linux/light/results.json) and [dark](../../interaction/library-actions/linux/dark/results.json) | 128 states on X11 and Wayland, llvmpipe at 1× and 2×. AT-SPI tracked the named menu, alert, dialog and restored tree item. The original captures omit the distribution build. [One-CPU repeats](../../interaction/library-actions/settling/one-cpu-repeat/light/settling-results.json) still showed stale counts in the first capture. Later samples agreed. |
| [Windows Server 2022](../../interaction/library-actions/windows/light/results.json) and [Windows 11 ARM64](../../windows/arm64/desktop/actions/results.json) | 32 states in light appearance at 96 DPI. [UI Automation](../../interaction/library-accessibility/windows/light/results.json) and the [UTM replay](../../windows/arm64/desktop/accessibility/results.json) showed an isolated Menu, Text for the alert and Pane for confirmation, each with its own active commands. Dismissal returned focus to the Places tree. Narrator, dark appearance and fractional DPI remain open. |
| [Web](web.json) | 96 states matched the selection, place count, target, visible commands, focus route and receipts. The alert focuses its primary action. Confirmation focuses the heading, then the dialog after an outside click. Both restore the list on Escape. The compact fixture tests the public controller and stylesheet. Pixel identity with a desktop sheet remains outside this comparison. |

Across 192 desktop candidate states, alert and confirmation button centers differed by at most 0.5 pt and sizes by at most 2 pt. The menu labels fit narrower command bounds than SwiftUI. The [shared sheet motion comparison](../../interaction/sheet/motion/results.json) covered 24 opening and dismissal transitions. Mean travel error reached 1.468 pt with standard motion and zero with reduced motion. The [point menu inspector](../../macos/inspection/context-interruptions/README.md) checked 22 mouse and simulated touch interruptions. The motion studies measure shared primitives in separate fixtures. Live per-row presentation timing, mobile hardware, multi-action confirmations, long localized labels, menu previews and spoken focus recovery remain open.

## Reproduce

From the repository root with the project's Python and browser dependencies installed, run the following commands.

```sh
python3 scripts/verify-row-action-parity.py
python3 -m unittest discover -s scripts -p test_row_action_parity.py
node site/scripts/test-row-action-parity.mjs > target/row-actions.json
python3 scripts/verify-row-action-parity.py --web target/row-actions.json
```

Pass an extracted versioned Web module directory after the browser script name to test a ZIP. Append `--baseline` for the prior package. For fresh desktop capture, follow the [row-action replay instructions](../../../docs/research.md#actions-on-a-library-row).
