# When a press loses its action

An unavailable Save button could lose its tint while the browser still submitted the form on release. The shared button controller now tracks the pointer and Space through the same interruptions as the other Glassloom controls. Native clicks and form submissions remain browser actions.

## Browser input

The [replay](../../../site/scripts/test-button-ownership.mjs) mounted a submit button with a standalone face in light mode and a navigation face in dark mode. The 390 × 844 CSS px viewport used 2× scale and reduced motion so a single frame exposed the pressed state. Each engine used Playwright mouse and keyboard input on macOS 27.3.1 (26C91). Chromium also used a browser-routed touch stream. Tests ran on December 28, 2026.

| Observation | [Previous ZIP](before.json) | [Current ZIP](after.json) |
| --- | ---: | ---: |
| Form submissions after a revoked press | 98 | 0 |
| One submission per valid press | 42/42 | 42/42 |
| Three keydowns from holding Return | 3 submissions per trial | 1 per trial |
| Space takes over a mouse press | 2 submissions per trial | 1 per trial |
| Drag out, return and lift inside | 6/6 | 6/6 |
| Drag out and lift outside | 0 submissions | 0 submissions |

Seven interruptions cover disable and restore, inert and restore, hide and restore, an ARIA-disabled round trip, Escape, page hide and explicit cancellation. Page hide uses a dispatched lifecycle event. A repeated enabled attribute must preserve the press. The 48 handoff and re-entry cases include a fresh press after each sequence and an explicit application click during a revoked pointer press.

## Motion and SwiftUI

- [Press and release](press.txt) used 2,210 press samples per engine against the [SwiftUI archive](../../interaction/apple-27/buttons/README.md). The mean width error was 1.11 pt on press and at most 1.28 pt on release. The face continued to follow the original optical spring.
- [Six hold lengths](dwell.txt) covered 2,469 samples per engine, including queued event delivery. [Repeated taps](retaps.txt) covered 988 samples. The third tap still has about 4.93 pt mean width error. In one of twelve double-tap sequences the Web missed a visible lift.
- Fresh XCTest runs on [iPhone 17](iPhone/interactions.json) and [iPad A16](iPad/interactions.json) simulators passed six cases in both appearances on iOS and iPadOS 27.3 (24C64). They cover a button hold and outside release, context menus, toolbar actions and spacing, alerts, confirmation and row actions. See the [long-press menu](<iPhone/dark/testContextMenu Long press menu.png>) and the [tablet confirmation](<iPad/light/testDialogs Confirmation dialog.png>).

The simulators ran SwiftUI. Host mutation trials check the Glassloom contract. The motion comparison uses recorded input, so physical finger timing and display latency remain open.

## Package and reproduction

The baseline used `glassloom-d5b72579c77f4d37`. The [new consumer](../../web/consumer.json) ran `glassloom-c26663e4a1cb37f6`. Independent ZIP builds matched SHA-256 `367fe8329f0d8e952b6720b6ca5376eb3346ee9360304d19883fff5fe74e9537`, and all 84 manifest entries verified. Extracted and source reports agreed for button presses, row actions, control updates, trees, picker interruptions and dock feedback. [Chromium](package/chromium-validation.json) and [WebKit](package/webkit-validation.json) each passed 1,000 recovery checks across WebGPU and WebGL 2 on an M2 Max. This covers recovery without a frame-time claim.

```sh
python3 scripts/verify-button-ownership.py
node site/scripts/test-button-ownership.mjs
node site/scripts/replay-button-input.mjs
node site/scripts/replay-button-input.mjs --dwell
node site/scripts/replay-button-input.mjs --retaps
node site/scripts/check-apple-gpu.mjs evidence/verification/button-ownership/package --validation-only
for device in iPhone iPad; do
  scripts/compare-catalog "$device" --interactions --screenshots \
    --test testGlassButton --test testContextMenu --test testToolbar \
    --test testDialogs --test testToolbarSpacing --test testRowActions
done
```

Pass an extracted versioned module directory to `test-button-ownership.mjs` for a ZIP replay. Append `--baseline` only to collect a previous build's ungraded output.
