# Inspecting moving glass on Web

On December 27, 2026, the [player](../../../site/scripts/inspect/fixtures/player.mjs) used the Glassloom 0.3 development modules in `glassloom-8ec3c2f3fc859a6b` on an Apple M2 Max, macOS 27.3.1. The [inspection guide](../../../docs/agent-inspection.md#inspect-motion) covers setup and the result format.

## Motion and input

The [motion run](motion.json) used headless Chromium 161.0.8219.4, light appearance, 390 × 520 CSS pixels at 2× and synthetic touch pointer events. Five gestures ran at 60 and 120 virtual ticks per second with standard and reduced motion on four paths. These were WebGPU on the confirmed Apple Metal device, WebGPU and WebGL 2 with SwiftShader requested, and opaque fallback. All 80 replays passed 5,892 checks and captured 544 checkpoints. Each gesture produced at least two distinct PNGs.

The runner compares values, events, fixed hit bounds and timestamps exactly. It allows up to 0.05 CSS pixels of deviation in center, width and height, and 0.001 in lift. The samples in the report are the first 60 Hz run for each gesture and motion setting. Deltas compare all other runs to those samples. All reported geometry and lift deltas were zero at the recorded precision. The linked PNGs come from a separate hardware run at 120 Hz.

| Slider state | Time from press | Width in CSS pixels | Observation |
| --- | ---: | ---: | --- |
| At rest | 0 ms | 37 | The thumb starts at 50%. |
| [Held](player-held.png) | 650 ms | 57 | The 252 × 44 hit area stays fixed. |
| [Stretched](player-stretched.png) | 700 ms | 58.853 | At 100%, the center travels 5.446 pixels past the normal stop. |
| Release | 1,250 ms | 54.235 | The value is back at 50%. No change event fires. |
| [Recoil](player-recoil.png) | 1,500 ms | 36.103 | The glass has cleared. The solid cap continues moving without requesting another optical update. |
| Settled | 2,200 ms | 37 | No control animation callback remains. |

A registered second grip must reach the slider even when the old release would still be moving. The [regressions](../../../site/scripts/test-inspection.mjs) suppress that press, obstruct the switch, move the readout offscreen, disconnect value feedback and remove lens opacity from a disposable switch build. Each fault must be detected.

## Comparison with SwiftUI

Xcode 27.3 ran six XCTest drags on each simulator with standard motion and again with Reduce Motion. All four runs passed, covering 24 gestures and 760 input samples. The first movement arrived 650–667 ms after contact. The [simulator measurements](simulator-holds.json) include the button, segmented picker, switch and slider. The player has no segmented picker.

| Held width, standard / reduced | iPhone 17, iOS 27.3 (pt) | iPad A16, iPadOS 27.3 (pt) | Web (CSS px) |
| --- | ---: | ---: | ---: |
| Button | 134 / 118 | 134 / 118 | 134 / 118 |
| Slider | 57 / 35.67 | 57.5 / 35.5 | 57 / 37 |
| Switch, dragging on | 59.33 / 37 | 58 / 36.5 | 58.016 / 37 |

The simulator columns measure the visible span in a captured frame over a uniform backdrop. For reduced sliders, the separate white coverage estimate was 37.00 and 36.71 pt. See the [sampling method](../../interaction/apple-27/touch-0.3/README.md). Web measures transformed element bounds over a patterned backdrop. A close width cannot establish matching optics or spring timing. Physical touch, native pointer capture, frame delivery, energy consumption and screen reader output remain unverified.

## Re-gripping the end of a rail

In a [separate continuity test](regrip.json), the first grip started at the midpoint of a 252 px rail. After 300 ms the finger moved 196 px right, lifted 8 ms later, then pressed 107 px right of center after 30 ms. The test compared the last frame with a sample 0.001 ms after the second press. The file records center relative to the rail (`x`), width (`w`), lift, left rail pull and value.

Before the change, `glassloom-8e7df63e34f905b4` jumped 5.33–5.34 px and lost 2.07 px of width. The new build preserved center and width within 0.001 px across Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2. The [consumer test](../../../site/scripts/test-touch-consumer.mjs) also reverses the direction. Separate replays of recorded simulator contacts preserved lift across 576 re-grips. Peak settled position error was 0.111 rail points for the first recording and 0.044 for its repeat.

## Reproduction

Run from the checkout root with the [Web tools](../../../docs/agent-inspection.md#first-replay) and all three Playwright browsers installed. The simulator commands require Xcode and the matching runtime.

```sh
node site/scripts/check-inspection-motion.mjs --hardware
node site/scripts/inspect.mjs run player/position --scenario stretch-return --adapter hardware --hz 120 --capture frames
node site/scripts/replay-slider-returns.mjs
node site/scripts/replay-slider-returns.mjs --repeat
node site/scripts/replay-slider-returns.mjs --retaps
GLASS_IOS_DEVICE_TYPE=com.apple.CoreSimulator.SimDeviceType.iPhone-17 scripts/compare-touch
GLASS_IOS_DEVICE_TYPE=com.apple.CoreSimulator.SimDeviceType.iPad-A16 scripts/compare-touch
python3 -m unittest scripts.test_touch_motion scripts.test_touch_rims
```

Two independent preview builds produced ZIP SHA-256 `47f2a681095c0f806c6b2c1f813350c46ccd8a43c99dec2d0403bfd6ade2a31e`. All 80 entries in SHA256SUMS matched. The extracted [standalone](../../../site/scripts/test-web-consumer.mjs) and [React](../../../site/scripts/test-react-consumer.mjs) consumers passed in all three browsers. Chromium exercised WebGPU and WebGL 2 in React. Firefox and WebKit exercised its solid path. The inspector and its player fixture stay outside the ZIP.
