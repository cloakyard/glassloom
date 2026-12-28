# Stepper ownership and live repeat

Press the upper arrow for Copies, press Escape, then lift the finger. The old stepper changed 5 to 6 on lift. The corrected stepper stays at 5 until the next tap. The second row shows a mouse drag to the lower arrow after a competing touch. The lower highlight now follows the mouse.

| Input | Before | After |
| --- | --- | --- |
| Lift after Escape | ![Copies changed to 6 on lift](touch-escape-before.png) | ![Copies stayed at 5](touch-escape-after.png) |
| Drag after a second input | ![Both arrows have lost the highlight](mouse-owner-before.png) | ![The lower arrow tracks the mouse](mouse-owner-after.png) |
| Move focus after a repeat | ![The upper arrow remains pressed](touch-repeat-blur-before.png) | ![The upper arrow clears on the first frame](touch-repeat-blur-after.png) |

The same [24 scenarios](../../../../reference/inspection/stepper.rs) ran against the stepper from `d412205b5` and the fixes in `569d89ee9` and `b4a1e85d7`. Only the stepper source differs between the two input fingerprints. The first run passed 14 and the second passed all 24. Each run made 1,665 checks. The [recorded results](replays.json) include build hashes, the ten regressions, image hashes and the five live repeat traces. The full suite passed 14,650 checks across 192 scenarios.

## What the replays exercise

* `touch-escape` cancels the preview before the contact becomes a tap. The inspector delivers the late tap and a fresh one, then checks the value and callback count.
* `mouse-owner`, `mouse-away` and `mouse-takeover` keep a held mouse button in control across a second contact on the stepper, a tap elsewhere or a touch that began first. The inspector checks each arrow’s pixels separately as the pointer crosses the divider.
* `touch-drag-stray-up` ignores an unrelated mouse release during a claimed touch drag. The finger lift decrements once. `restart-outside` ends a lost mouse press when another press starts elsewhere.
* The four `*-blur` cases move focus from Copies to Reset during a preview, a drag, a mouse press or a live repeat. GPUI dispatches blur after paint. Checking focus during render removes the old highlight in the first frame of the transfer. Space then activates Reset.
* `touch-repeat-*` yields to GPUI’s event loop for 680 ms. The platform long press and the stepper's own timer produce an increment from 5 to 6. After Down Arrow, Escape, focus transfer, deactivation or contact cancellation, the inspector yields for another 570 ms, past the next 502 ms repeat interval. It checks that no extra increment arrived.

## Replay

```sh
node site/scripts/inspect.mjs suite native/stepper --backend macos --jobs 4 --capture frames
node site/scripts/inspect.mjs run native/stepper --backend macos --scenario touch-repeat-blur --capture frames
python3 -m unittest scripts.test_inspect_macos
```

These captures used a hidden 360 × 200 pt Metal window at 2× on macOS 27.3.1, Apple M2 Max, Light appearance. Reduce Motion, Reduce Transparency and Increase Contrast were off. The inspector injected mouse, keyboard and direct contact events, simulated activation and moved focus through the window’s tab order. Times identify capture checkpoints. They do not measure display latency. Physical simultaneous input, system focus routing, presented frames and iOS 27 or iPadOS 27 comparisons for these sequences remain unverified.
