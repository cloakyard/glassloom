# Keep focus while an input method edits text

On December 28, 2026, the [Library](../../../../site/scripts/test-library-consumer.mjs) and [pane](../../../../site/scripts/test-pane-consumer.mjs) tests ran against two standalone builds on macOS 27.3.1. Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 gave the same results in the following synthetic cases.

| Input | Before · `glassloom-92b4eda1a504fc45` | After · `glassloom-65bf43237375263d` |
| --- | --- | --- |
| Type an unconfirmed `pin` in Find with Lake selected. Deliver an input event without the composition flag. | One result, no active option | Two results, Lake active |
| Press Control+comma during composition. Send Command+comma with the IME key code 229 at the boundary. | Settings opened and both shortcuts were consumed | Find kept focus, Settings stayed closed and both keys were available to the input method |
| Choose Next before the pending `zzz` filter commits | Zero results, no active option | Two results, Pine active |
| Press Enter while editing a pane width of 310 | The editor lost Enter | The field kept its draft and the pane preference stayed unchanged |
| Send Escape to the compact inspector with a marked range, the composition flag or key code 229 | Closed in 9 of 9 cases | Stayed open in 9 of 9 cases. The selection remained at 1–4. The next ordinary Escape closed the inspector and returned focus to its opener. |

The [shared guard](../../../../ports/web/contact.mjs) follows the editor that started composition. The Library also retains the committed filter when an independent action refreshes the rows. The replay follows normal text editing with a Settings shortcut, dismissal and a bare key. Pine remains selected and the filter stays at `p`.

In Chromium the test also uses the browser's input protocol to mark `ピ`, resize from 820 × 720 to 390 × 500 CSS pixels and extend the same range to `ピン`. Cancelling leaves an empty field. Replacing the next marked range with `p` returns Pine alone. This exercises browser-managed editing. Physical candidate windows, keyboard delivery on mobile devices and spoken feedback remain open.

Run `npm --prefix site run test:web-consumer` from the repository root with the [Web test dependencies](../../../../ports/web/README.md) installed. The two checks run on the built package.
