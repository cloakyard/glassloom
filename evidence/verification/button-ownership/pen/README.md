# A pen interruption must cancel a button press

A pen tip can stay down while a barrel button or eraser briefly changes the button mask. When the browser delivered that change inside one coalesced move, the glass face stayed pressed and Save submitted on lift. The shared contact handler now reads pen history before forwarding the move to a native button.

## Observed behavior

[Before](before.json) uses `df62a9085`. [After](after.json) uses the fix in `8e1b25073`. Counts below are form submissions. Each accepted press also produced exactly one button action.

| Input | Before | After |
| --- | ---: | ---: |
| Barrel or eraser in an individual move | 0 / 12 | 0 / 12 |
| Barrel or eraser inside one move | 12 / 12 | 0 / 12 |
| Clean pen retry, foreign or malformed samples, unavailable history, mouse or touch | 36 / 36 | 36 / 36 |
| Chromium trusted pen input with an injected barrel or eraser sample | 4 / 4 | 0 / 4 |
| Chromium trusted pen retry | 2 / 2 | 2 / 2 |

The interrupted face now reports pressure `[1,0,0]` at press, move and lift for both delivery patterns. The mouse and touch cases performed zero history reads. The pen case read one packet for an active move.

The [button replay](../../../../site/scripts/test-button-ownership.mjs) ran standalone and navigation buttons at 390 × 844, 2× scale, reduced motion, in light and dark appearances respectively. The first 60 trials used constructed pointer events. Chromium also dispatched trusted pen input through CDP with the intermediate history supplied by the fixture. Browsers were Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 on macOS 27.3.1 (26C91), arm64. Physical pen sampling, device latency and SwiftUI visual parity remain unverified here.

The [tablet replay](../../../../site/scripts/test-search-shadow.mjs) also interrupted Search before opening and Close while editing `Lake`. All 48 synthetic interruptions preserved focus, draft, stage and callbacks. The next keyboard or touch action succeeded across three engines and four DOM configurations at 820 × 1180 with standard LTR and reduced-motion RTL layouts.

## Package and motion checks

The extracted preview `Glassloom-Web-dev-6e4347b3f4f0.zip` contained `glassloom-0739c9e97c467abf`. Both the pen results and the [regular button results](../after.json) matched the source replay byte for byte. The package passed all 180 search handoffs and 360 menu interruptions, plus four trusted touch configurations. The synthetic touch clock checks matched the earlier module `glassloom-46e54e5d8846beee` exactly in every engine, with 37 control and 98 tab records each.

We also replayed [archived iOS and iPadOS 27.3 (24C64) simulator input](../../../interaction/apple-27/buttons/README.md) against the same module. The SwiftUI reference uses XCTest in both appearances on iPhone 17 and iPad A16. The headless replays measure face width at recorded timestamps. [Press, drag and lift](shape-primary.log), [hold durations](shape-dwell.log) and [rapid taps](shape-retaps.log) passed the existing error budgets in all three engines. Rapid taps still showed a difference. The Web button missed growth above 1 pt on one double tap in each engine, leaving 35 of 36 sequences in agreement. The 95th percentile width error across second and third presses reached 12.4 pt.

## Replay

From the repository root with the site dependencies and Playwright browsers installed, use `PACKAGE` for the extracted `glassloom-web` directory. Byte comparisons depend on matching browser versions.

```sh
mkdir -p target/pen-button
git archive df62a9085 ports/web shaders LICENSE crates/glassloom/src/calibration.rs | tar -x -C target/pen-button
node site/scripts/test-button-ownership.mjs target/pen-button/ports/web --packets --baseline > target/pen-button/before.json
node site/scripts/test-button-ownership.mjs "$PACKAGE"/glassloom-* --packets > target/pen-button/after.json
cmp target/pen-button/before.json evidence/verification/button-ownership/pen/before.json
cmp target/pen-button/after.json evidence/verification/button-ownership/pen/after.json
node site/scripts/test-button-ownership.mjs "$PACKAGE"/glassloom-*
node site/scripts/test-search-shadow.mjs "$PACKAGE"
node site/scripts/test-search-handoff.mjs "$PACKAGE"
node site/scripts/test-menu-interruptions.mjs "$PACKAGE"
node target/pen-button/ports/web/build.mjs target/pen-button/earlier
node site/scripts/compare-contact-motion.mjs target/pen-button/earlier "$PACKAGE"
node site/scripts/compare-contact-motion.mjs --tabs target/pen-button/earlier "$PACKAGE"
node site/scripts/replay-button-input.mjs
node site/scripts/replay-button-input.mjs --dwell
node site/scripts/replay-button-input.mjs --retaps
```
