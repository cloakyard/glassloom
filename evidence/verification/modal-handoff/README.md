# Preserving focus when sheets and popovers close

In the previous package, dismissal could return focus to the launcher after the app had already focused an editor. Typing immediately after dismissal put the next character in the intended field in **54 of 252** writing cases. The revised package passed **252 of 252**.

[Sheets](../../../ports/web/presentation.mjs) and [popovers](../../../ports/web/popover.mjs) now compare the focus before opening with the browser’s native return. They respect a host’s redirect within a component or across its shadow boundary. When focus is lost, or the browser returns to the original control, the caller can still choose an explicit destination. If a popover launcher becomes disabled through a fieldset or inert through an ancestor, its fallback field receives focus.

A second problem occurred when the same dialog reopened before the browser delivered a queued close event. A sheet could issue two dismissal callbacks, and a popover could ignore the second opening. Each sheet now finishes only its own session. Popovers finish a pending native close before reopening. Holding Return to open a sheet also leaves the newly focused Close button alone.

## Browser results

The [replay](../../../site/scripts/test-modal-handoff.mjs) compares the extracted Web module `glassloom-8c471841db215c12` with `glassloom-8271cd534f1c7f6d`. It uses the exported controllers and the package’s sheet CSS, a two-height grip and a native form. A successful case requires the expected focus, visible dialog state, dismissal count and popover expansion state. Each writing case also checks a typed “Q”. The replacement dialog must still dismiss exactly once on Escape.

| Behavior | [Before](before.jsonl) | [After](after.jsonl) |
| --- | ---: | ---: |
| Respect the app’s focus redirect on Escape, Close tap or backdrop tap | 0/144 | 144/144 |
| Preserve the editor chosen just after a native form closes | 18/36 | 36/36 |
| Reopen immediately after native close | 18/36 | 36/36 |
| Reopen from the launcher’s focus handler | 18/36 | 36/36 |
| Avoid activating Close with a held Return | 18/36 | 36/36 |
| Return to the original launcher or an explicit field | 72/72 | 72/72 |
| Use the fallback field for a disabled or inert popover launcher | 0/36 | 36/36 |
| **Total** | **144/396** | **396/396** |

Playwright ran headlessly on macOS 27.3.1 (26C91) in Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 at 820 × 1180 CSS px. Keyboard input and emulated touch covered regular DOM, open and closed shadow roots with normal and reduced motion. A Close tap waits for the sheet to settle. The backdrop tap and Escape run without waiting for the entrance animation. The 144 redirect cases include a separate Escape transfer to a field outside the component.

The focused role and name in Chromium’s accessibility tree matched the expected text field or button in all 132 cases. Firefox and WebKit checks use DOM focus and input results. Screen reader speech, physical input and a matched SwiftUI recording remain unverified.

The local module `glassloom-4738a98aba4c7dd3` also passed [six compact sheet edge cases](sheet-edges.json) and [24 sheet interruption cases](sheet-interruptions.json) at phone and tablet sizes. These include grip focus, pressure release, viewport changes, retargeting and reduced motion.

## Repeat

With the site’s Playwright dependencies installed, set `PACKAGE_DIR` to the extracted Web directory containing a single versioned module. Run from the repository root.

```sh
node site/scripts/test-modal-handoff.mjs "$PACKAGE_DIR"
node site/scripts/test-sheet-edges.mjs "$PACKAGE_DIR"/glassloom-*
node site/scripts/test-sheet-interruptions.mjs "$PACKAGE_DIR"/glassloom-*
```

Append `--baseline` to the first command to record the earlier behavior without enforcing the new dismissal assertions.
