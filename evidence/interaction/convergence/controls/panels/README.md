# Lifting after a panel has closed

Closing a disclosure or popover, then reopening it before the finger lifted, could commit an edit that belonged to the previous view. A switch could also stay pressed when a separate modal took focus. In the [shared gesture observer](../../../../../ports/web/contact.mjs), closing the panel now ends the edit even when the control comes back at identical coordinates. Focus entering a different modal cancels the contact. A menu trigger keeps its own slide into the dialog it controls.

On December 28, 2026, Playwright ran the [packaged control checks](../../../../../site/scripts/test-panel-consumer.mjs) on macOS 27.3.1. The page measured 820 × 720 CSS px. Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1 used browser mouse input. Chromium also used emulated touch through its browser protocol. Each path ran in light left-to-right layout with normal motion and dark right-to-left layout with reduced motion. The isolated packages were `glassloom-10ab0f2a849e792b` and `glassloom-bece359aefa00846`. Only the shared contact and switch modules changed.

## Unexpected committed changes

We dragged a switch toward On, a range from 50 toward 80 and a segmented picker from Playing to Queue. Between the move and release we closed and reopened the containing panel or showed and dismissed a separate modal. Each row covers 24 drags.

| Interruption | Before | After |
| --- | ---: | ---: |
| Collapse and expand a disclosure | 24 | 0 |
| Close and reopen a nonmodal dialog | 2 | 0 |
| Hide and show a popover | 24 | 0 |
| Open and close a separate modal | 4 | 0 |
| **All 96 drags** | **54** | **0** |

All 96 fresh drags committed once. The range returned to 50 after every interruption. A [focused switch](../../../../../ports/web/switch.mjs) also keeps focus through mouse down. WebKit previously blurred the dialog's first switch and cancelled the next deliberate press. All 48 focused clicks and Space activations committed once and kept focus.

In 18 additional synthetic touch sequences, lifting before the browser delivered mutation records still cancelled a hidden range. The first summary remained usable while its disclosure collapsed. Rewriting an existing open attribute preserved the edit. In the [menu replay](../../../../../site/scripts/test-action-consumer.mjs), touch could still slide directly from the trigger onto a command.

Run `npm --prefix site run test:web-consumer` for the normal layout. For the mirrored run, set the test page's document direction to `rtl` and emulate dark appearance and reduced motion before calling `checkPanelClosure`. These results cover event delivery and final values. Physical touch, stylus input, screen readers and presented frames remain unverified.

## Keyboard interruptions

On December 28, 2026 the [Space replay](../../../../../site/scripts/test-activation-overlap.mjs) used Playwright keyboard input on macOS 27.3.1 in Chromium 161, WebKit 27.2 and Firefox 162. Tests mounted controls inside an open shadow root. They covered a switch, a stepper with a separate input and buttons, a swipe action row and sortable headers with and without reordering.

Across the three browsers, the previous preview (`glassloom-6c51160181dca8b9`) committed 45 of 48 stale releases and two of 15 subsequent keys cancelled by the host. The shared activation guard rejected all of them. All 30 fresh Space presses and programmatic clicks still worked. The [overlap replay](../../../../../site/scripts/test-contact-overlap.mjs) also checks pointer takeover. These are browser events. Repeat with a physical keyboard and screen reader.
