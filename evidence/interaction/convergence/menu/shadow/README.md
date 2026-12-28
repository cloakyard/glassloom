# Command menus in shadow roots

On December 28, 2026 the [browser test](../../../../../site/scripts/test-menu-shadow.mjs) exercised `mountCommands` on macOS 27.3.1 arm64 using Playwright touch and keyboard input. It ran Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 at 402 × 874 and 820 × 1180 CSS pixels with ordinary and reduced motion. The nested fixture mounts an open root inside a closed root before connecting the host to the document.

Each trial taps Places and selects Lake if the menu stays open. The test then focuses Places, presses Down twice and presses Enter. The expected keyboard path is Coast followed by Lake. A successful trial invokes Lake exactly twice and restores focus to Places.

| Menu location | [Earlier build](before.jsonl) | [Revised build](after.jsonl) |
| --- | --- | --- |
| Document | 12/12 | 12/12 |
| Open shadow root | 0/12 | 12/12 |
| Closed shadow root | 0/12 | 12/12 |
| Nested roots | 0/12 | 12/12 |

On `glassloom-9e7db5cce352ba29`, focus entering the touch menu looked like a departure to the document listener. It saw the host and immediately closed the menu. Keyboard navigation also read the host as the focused item, so the second Down stayed on Coast and Enter ran the wrong command.

On `glassloom-7e4ddfcf2a56e187`, commands read focus inside their own tree and detect departures at each host boundary. Every trial also checked that Escape restores a previously focused editor after programmatic opening, that moving focus to the editor closes the menu, and that a tap outside the host closes it. Nested cases checked focus on a sibling in the outer root. The existing [ownership](../../../../../site/scripts/test-menu-ownership.mjs) and [interruption](../../../../../site/scripts/test-menu-interruptions.mjs) suites passed on the revised package.

Run `node site/scripts/test-menu-shadow.mjs` from the repository root. Set `GLASSLOOM_WEB_PACKAGE` to an extracted package for a release check. Pass `--baseline` to log the two selection attempts on an earlier build without enforcing the revised behavior. The JSON lines record touch opening, the chosen row, keyboard focus after each Down and final command order. This test covers menu interaction. Physical input, assistive technology and visual or timing comparisons with SwiftUI remain unverified.
