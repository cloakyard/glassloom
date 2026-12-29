# Confirmation focus and form submission

When Cancel was disabled or hidden, the browser could automatically focus Remove. Pressing Return accepted removal in **36 of 36** earlier cases. The updated [confirmation controller](../../../ports/web/controls.mjs) leaves the question focused. In all 36 revised cases, Return kept the prompt open, Tab reached Remove and Escape cancelled. These are test actions on a fixture. No user data was removed.

The controller keeps Confirm out of native autofocus during opening. That also avoids a transient focus on Remove if the app puts it before Cancel. A host’s existing inert state and a lock set during focus remain in effect. A safe default action still requires `defaultReturn: true` and a visible, enabled button.

## Results

The [Playwright replay](../../../site/scripts/test-confirmation-handoff.mjs) compares the previous extracted Web package `glassloom-6aea22b6140638f7` with `glassloom-2e454ccb88680dbd`. Each scenario ran in regular DOM and open and closed shadow roots with normal and reduced motion. The cases include a native form containing the launcher and a separate `method="dialog"` form associated with the two actions.

| Expected behavior | [Before](before.jsonl) | [After](after.jsonl) |
| --- | ---: | ---: |
| Return leaves removal pending when Cancel is disabled or hidden | 0/36 | 36/36 |
| A hidden default action stays unavailable | 0/18 | 18/18 |
| Opening skips transient Confirm focus when Confirm appears first | 0/18 | 18/18 |
| Focus redirects after Escape, a Cancel tap or a confirmed action receive the next “Q” | 0/54 | 54/54 |
| A fallback field receives “Q” when the launcher becomes disabled or inert | 0/36 | 36/36 |
| A replacement prompt survives immediate reopening from either action or a focus handler | 18/54 | 54/54 |
| An untyped launcher avoids submitting its parent form | 0/18 | 18/18 |
| Held Return, a visible safe default, Escape and both inert-state checks behave as expected | 90/90 | 90/90 |
| **Total** | **108/324** | **324/324** |

The launcher check counts native submit events and prevents any outgoing submission. The two action buttons exercise the dialog form’s default behavior. Previously a second submit could close a newly opened prompt before its owner could act. The controller now consumes the original click. It also respects a new editor chosen during native focus restoration. The replay checks the result callback and verifies that the replacement can still be dismissed exactly once.

## Integration

Declare the launcher as `type="button"` inside forms. Glassloom also prevents an untyped launcher's default submit while mounted. Pass `fallbackFocus` to `mountConfirmation` if the launcher can disappear or become unavailable before the user responds. Choose a field or button that will still be visible and enabled after dismissal. Reserve `defaultReturn` for a safe action. A destructive action should require explicit navigation.

## Repeat and limits

The run used macOS 27.3.1 (26C91), an 820 × 1180 CSS px viewport, browser keyboard input and emulated touch in Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2. Chromium reported the expected focused role and name in its accessibility tree in all 108 revised cases. Firefox and WebKit checks cover DOM focus, typed text, callbacks and form events. Screen reader speech, physical input and a matched SwiftUI recording remain unverified.

With Playwright installed for the site, set `PACKAGE_DIR` to the extracted Web package directory and run from the repository root.

```sh
node site/scripts/test-confirmation-handoff.mjs "$PACKAGE_DIR"
node site/scripts/test-control-input.mjs
```

Append `--baseline` to the first command to capture earlier behavior without enforcing the new assertions. The [existing input checks](control-input.txt) also passed all 12 engine and control combinations on the local sources.
