# Holding a control while a second device taps

The Soundings button used to fire as soon as the finger lifted, even while the mouse button was still down. Both captures below show the same point 180 ms after that tap. The button now stays pressed with zero actions. Releasing the mouse fires it once.

| Before | After |
| --- | --- |
| ![Soundings has returned to rest and the action count is one](before.png) | ![Soundings remains pressed and the action count is zero](after.png) |

## What the inspector found

The [15 paired replays](replays.json) cover the button, checkbox, segmented picker, slider and switch. All 15 failed with the controls from `668090b15`. Three fired early and twelve lost the mouse edit. With `a2a4e34f1`, all 1,169 checks passed across these cases. The full suite passed 10,513 checks across 139 scenarios. The same inputs now produce one change each, with no early actions.

| Scenario | Input sequence | Early actions before → after | Lost edits before → after |
| --- | --- | ---: | ---: |
| `mouse-owner` | Hold with the mouse, tap the same control, then finish the mouse edit. | 2 → 0 | 3 → 0 |
| `mouse-away` | Hold with the mouse and tap outside the control before finishing. | 0 → 0 | 5 → 0 |
| `mouse-takeover` | Touch first, press with the mouse before the finger moves, then lift the finger. | 1 → 0 | 4 → 0 |

A tap can produce a synthetic mouse down and up. The [shared input code](../../../../crates/glassloom/src/touch.rs) records whether the control accepted that pair. A tap on another target keeps its own route. It cannot release an existing mouse press through an outside-up handler. A touch can also move focus away from the slider without releasing the held thumb.

At `maintain`, the inspector checks the button and checkbox pixels, the Far segment highlight, and the location of the lifted slider and switch thumbs. The slider then moves from 50% to 75%. A separate `touch-tap` replay on each control checks that an ordinary tap still activates it.

## Reproduce on macOS

```sh
node site/scripts/inspect.mjs run native/command --backend macos --scenario mouse-owner --capture frames
node site/scripts/inspect.mjs run native/strength --backend macos --scenario mouse-away --capture frames
node site/scripts/inspect.mjs suite --backend macos --jobs 3 --capture frames
```

The measurements used a hidden 360 × 200 pt Metal window at 2× on macOS 27.3.1, Apple M2 Max, Light appearance. Reduce Motion, Reduce Transparency and Increase Contrast were off. The inspector supplied mouse events, direct contacts and activation. The labels describe competing input before a touch claims a drag. Physical simultaneous input, presented frames, a second device during a claimed touch drag, and iOS 27 and iPadOS 27 comparisons for these sequences remain unverified.
