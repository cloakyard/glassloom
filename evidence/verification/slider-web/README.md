# Slider ownership when a player changes tracks

A drag had reached 85 on a 0–100 timeline. Pressing End released the drag, and the player's `onEnd` callback loaded a track with a maximum of 200. The same key then sought to 200 on the new track. All eight [earlier runs](before.json) reproduced the jump. In all eight [revised runs](after.json) the value stayed at 85 with no seek. With unchanged limits, End still committed 100 exactly once. Native focus and the visible keyboard outline remained on the field in all 16 runs.

The [range controller](../../../ports/web/slider.mjs) now checks for changes while it calls the host and while it waits for a keyboard commit at a limit. It distinguishes a repeated attribute write from replacing a range, disabling and enabling a panel or remounting the same field. If the host sets a different value without sending an input event, the glass thumb follows it. If a replacement starts at the **same** value with unchanged attributes, the host should still call `slider.setValue(next)` to identify the new edit.

## Measurements

On December 28, 2026, Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1 ran on macOS 27.3.1 (26C91), Apple M2 Max. Each engine used a 390 × 844 viewport at 2×, light left-to-right with standard motion and dark right-to-left with reduced motion. The first test used browser-routed mouse and keyboard input in all three engines, plus emulated touch and keyboard in Chromium.

After each of those 16 routes, Playwright found exactly one slider named Level. Each accessible snapshot reported the same value as the field. Disabling it preserved that value and exposed the disabled state. This checks browser semantics and leaves screen reader announcements unverified.

The [replay](../../../site/scripts/test-slider-ownership.mjs) also delivers synthetic touch to both a plain range and a media slider. It changes the host on release, cancellation and keyboard takeover, and before the delayed change event that can follow a key at the end stop. Five kinds of interruption cover a new maximum, a temporary maximum, a temporary disabled field, a temporary unavailable panel and a removed and reinserted control.

| Check | Previous | Revised |
| --- | ---: | ---: |
| Stale changes or rollbacks after interruption | 240/240 | 0/240 |
| Correct results after rewriting the same maximum | 48/48 | 48/48 |
| Media thumb aligned after a silent value assignment | 6/24 | 24/24 |
| Cancellation applied to the host's replacement value on a cancelled drag | 12/12 | 0/12 |
| Fresh drag committed once after each test | 336/336 | 336/336 |

The [media slider](../../../ports/web/media-slider.mjs) also skips redundant progress and endpoint updates. Simulated playback reported each of 21 successive positions eight times on a trip from zero to 100 and back. Across 1,008 assignments the two CSS properties received **156 writes, down from 2,016** (92.3% fewer calls to `setProperty` or `removeProperty`). Thumb position and endpoint fill passed all 126 checks in both builds. A caller can still force a refresh with `slider.refresh()`. This measures CSS calls only. Frame rate, energy and physical input latency remain unmeasured.

The [SwiftUI reference](../control-updates/README.md#swiftui-reference-and-settled-endpoints) covers the settled slider on iOS and iPadOS 27.3 with XCTest in both appearances. A fresh Chromium run reproduced [all 24 archived endpoint observations](../control-updates/web.json), including both directions and the return to zero. The callback and keyboard tests exercise the Glassloom Web API. SwiftUI behavior during a track replacement, physical touch, assistive input and mobile presentation timing remain unverified.

We also replayed the [two SwiftUI sets of 28 contacts](../../interaction/apple-27/slider-returns-0.3/web/README.md) and [24 immediate re-grips](../../interaction/apple-27/slider-retaps/README.md#web-replay) in all three engines. Each report matched the linked archive apart from the module identifier. The largest settled difference was 0.111 pt along the 252 pt rail. The raised thumb survived each re-grip across four phases of both the 60 and 120 Hz virtual clocks. These tests use synthetic events with the original delivery times.

## Packaged preview

Two builds of the Web ZIP containing `glassloom-b77a07a4ea50d1fb` had the same SHA-256 digest, `eded25a174bf7ab862ff4df5db6f22f1fd01017bc6efd0a58a50aecf737c14d9`. All 84 checksums matched after extraction. The extracted controls reproduced [the slider results](after.json) and [tab results](../tabs/after.json) across the three browsers in both appearances.

On the same M2 Max, [Chromium](package/chromium-validation.json) and [WebKit](package/webkit-validation.json) each passed 1,000 WebGPU and WebGL 2 recovery checks. All 144 [adaptive label checks](package/adaptive-motion.json) passed with a delayed GPU result. These runs cover the packaged modules on desktop macOS.

## Repeat

To check both recordings offline, run the [Python checker](../../../scripts/check-slider-ownership.py) from the repository root. It checks 336 recorded handoffs and 16 keyboard routes per build, including focus, accessible names, disabled values and CSS call counts. Pass a folder containing `before.json` and `after.json` to check a copy. The checker targets these exact browser versions and inputs.

```sh
python3 scripts/check-slider-ownership.py
```

To run the controls again, install the [browser dependencies](../../../docs/agent-inspection.md#first-replay) and use the following commands.

```sh
node site/scripts/test-slider-ownership.mjs
node site/scripts/test-control-rebinding.mjs
node site/scripts/test-slider-endpoints.mjs
node site/scripts/replay-slider-returns.mjs
node site/scripts/replay-slider-returns.mjs --repeat
node site/scripts/replay-slider-returns.mjs --retaps
python3 scripts/check-catalog-slider.py --control-updates evidence/verification/control-updates
```

Pass the versioned module directory from an extracted Web ZIP to the first command to check that build. Append `--baseline` to record an older build without requiring it to pass the new checks. The baseline used `glassloom-ee5cfff2faca5443`. The revised checkout and its generated module returned identical reports.
