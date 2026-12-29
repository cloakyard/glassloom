# Web table focus, row commands and scrolling

When Title moved to the end of a narrow table, the browser still focused it but the whole heading was outside the visible panel. The [table](../../../ports/web/table.mjs) now reveals the nearest edge of a focused heading or keyboard-adjusted divider. A second fix to [row menus](../../../ports/web/row-input.mjs) prevents a disabled table or tree from opening a command and retires a pending command when the host locks the panel.

| Check | [Before](before.json) | [Current](current.json) |
| --- | ---: | ---: |
| Focused headings fully visible across 54 key presses | 18 | 54 |
| Disabled tables that opened their row menu | 9 | 0 |
| Disabled trees that opened their row menu | 9 | 0 |
| Commands delivered after a lock and unlock in the same click | 9 | 0 |
| Reads of body scroll height over 64 selection changes per case | 128 | 0 |
| Reads of body scroll height over 48 scroll steps per case | 192 | 48 |

[Before moving focus into view](before.png) and [after the fix](current.png) show the same Alt + End action in Chromium. At 200% text size the 233 px heading now stays visible in the 238 px viewport. The selected rows are Cascade and Dawn in both images.

## Test conditions

On December 29, 2026 we tested Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 on macOS 27.3.1 (26C91), Apple M2 Max. The [browser replay](../../../site/scripts/test-table-reflow.mjs) ran three profiles per engine at 820 × 1180 CSS px and 2×. It used compact Light, comfortable Dark and comfortable Light with Arabic headings and menus, right-to-left layout, 200% text and reduced motion. The two comfortable profiles enabled browser touch support. The reflow sequence used Playwright keyboard and mouse input, plus a scripted click for the synchronous lock. The [touch replay](../../../site/scripts/test-table-touch.mjs) ran separately.

- **Columns.** The [SwiftUI reference](../../../reference/interaction/TableReference.swift) supplies [two AppKit column orders](../../interaction/table/columns.json). Starting with its 233, 144 and 100 pt widths, moving Title last retained those numbers in the new order. The native outline disallowed user dragging. Its host invoked the move directly. The browser then widened the pane to 580 px, resized Title to 299 px by keyboard, returned it to 233 px and hid and restored Genre. Header and cell edges aligned at each checkpoint. The divider retained its translated name and displayed the current width through the [column options](../../../ports/web/README.md#edit-a-table).
- **Rows.** The test compared six [SwiftUI selection states](../../interaction/table/groups.json) in every profile. It dragged the selected pair, stepped them up and down, then invoked the top and bottom commands. At all 54 checkpoints, row order, selection membership and visible selected rows agreed with the reference. Grid focus, the active row and exposed row indices also passed. Each profile produced five move requests and two accepted commands. The native host moved the rows by index. These comparisons establish the resulting order and selection.
- **Access.** All engines exposed the localized menu item in the Playwright snapshot. Chromium’s accessibility tree confirmed the focused divider name, its numeric value and limits, the disabled menu command, focus on the first enabled command, and grid focus with Cascade and Dawn selected after moving to the end. Localized width text was checked in the DOM. Chromium returned an empty accessibility value text for the separator even with the attribute present. [Earlier Orca output](../../web/table-access.json) covers navigation, heading, divider and position commands. Announcing localized widths and the new group moves remains unverified.
- **Scrolling.** The selection path no longer measures the thumb. A scroll now uses a single height sample. The test wrapped the browser’s original `scrollHeight` getter on the 10,000-row body. It also checked thumb travel, disappearance when only two rows remained, and restoration. The counts measure JavaScript reads. They cannot establish rendering or presentation time.

## Rendered comparison

The [showcase replay](../../../site/scripts/test-table.mjs) repeated 28 navigation and selection states and 37 editing states per browser, appearance and scale, for **780 checks across 12 configurations**. The [grader](../../../scripts/verify-table.py) checked the table against the [archived SwiftUI captures](../../../docs/research.md#table-selection-and-column-resizing), including ID markers, clipping, row selection, separators and thumb bounds. The original SwiftUI study used macOS 26.7.3. The separate grouped and column summaries omit their OS build. No new native session ran for these Web tests.

Chromium Light at 1× used WebGPU with SwiftShader. The other configurations used the opaque fallback. The [results](showcase.json) also include touch selection, cancellation and holds on all three engines. Chromium additionally exercised browser-routed touch and pen drags, interruption, disclosure and edge scrolling. The two runs agreed with the [preceding replay](../../web/table.json) apart from browser version strings. The [type tests](../typography/table/README.md) and [scroll tests](../table-scroll/README.md) passed again. Physical touch and pen handoff, mobile keyboard entry, native drag speed, displayed frame timing and spoken output remain open.

## Restoring focus before dispatch

The first lock fix still let a command run against an old row when the host replaced the data during focus restoration. The [shared table and tree menu](../../../ports/web/row-input.mjs) now keeps the row under observation until focus handlers finish. A new snapshot invalidates the command even if its key and object are unchanged.

On the same Mac and browser versions, a scripted Shift + F10 opened each menu. A programmatic click returned focus to the host. Its focus handler either replaced the key, reused the key, updated with the same objects, locked and unlocked the host, opened a new menu or detached and reinserted the owner. [Before](focus-before.json), all 36 interrupted commands ran. [After](focus.json), none did. All six replacement menus stayed open and all six uninterrupted commands ran exactly once. The emitted modules produced the same results. This is a synchronous dispatch test. The rendered comparison above predates this extra guard.

## Repeat

Run from the repository root with site dependencies and Playwright browsers installed. To test an extracted build, pass its directory containing `table.mjs`. The screenshot variable is optional. The source and built module tests produced identical results.

```sh
out=$(mktemp -d)
git archive e97d80570 ports/web | tar -x -C "$out"
export GLASSLOOM_TABLE_REFLOW="$out"
node site/scripts/test-table-reflow.mjs "$out/ports/web" --baseline > "$out/before.json"
node site/scripts/test-table-reflow.mjs > "$out/current.json"
git archive 85071782e ports/web | tar -x -C "$out"
node site/scripts/test-table-reflow.mjs "$out/ports/web" --focus-before > "$out/focus-before.json"
node site/scripts/test-table-reflow.mjs ports/web --focus > "$out/focus.json"
node site/scripts/test-table-type.mjs
node site/scripts/test-table-scroll.mjs
python3 scripts/verify-table.py --check-recorded
```

The separate rendered comparison runs as part of `npm --prefix site run test:web -- --webgpu` against the local showcase. Use `SITE_URL` for the preview address.
