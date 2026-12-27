# Reordering a row while the table is disabled

In the [consumer test](../../../site/scripts/test-table-consumer.mjs), a host locks a 10,000-row table with `aria-disabled="true"`. Each trial tries to move Row 1 above Row 0. The host records requests without modifying its rows, so the next trial has the same target.

On macOS 27.3.1 (26C91), headless Playwright with Node 26.15.1 gave these counts **per browser**. Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 agreed.

| Interaction | Requests on `3341fdcbc` | Requests after the fix |
| --- | ---: | ---: |
| Press and release while disabled, mouse, pen and touch | 3 | 0 |
| Reopen after a disabled press, before movement | 0 | 0 |
| Disable and re-enable during release, mouse, pen and touch | 3 | 0 |
| Alt+ArrowUp and the external position form while disabled | 2 | 0 |
| Fresh enabled attempt on each of the five paths | 5 | 5 |

A host can change state inside a release handler after the window has checked the contact. The [table input handler](../../../ports/web/table-input.mjs) now checks for those changes again before committing. An already disabled panel rejects a new press. The keyboard and position form also check the panel.

The test checks the drop marker before and after release, grid focus, active descendant, selected row and move requests. Each new enabled edit must request exactly one move. The comparison used the development ZIP modules from `3341fdcbc` and repeated with only `table.mjs` and `table-input.mjs` replaced. Run `npm --prefix site run test:web-consumer` to exercise the revised checks against a clean build.

Pointer and keyboard events were synthesized and the form used `requestSubmit()`. Physical input, screen reader announcements and visual agreement with SwiftUI remain unverified by this test.
