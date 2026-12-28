# Focus transfer during a press

Hold Soundings, move keyboard focus to Pin, lift the finger and press Space. The old checkbox changed on lift and Space selected Pin. The corrected control leaves Soundings alone. Dragging from Near to Far and moving focus immediately before lift now leaves Near selected.

| Input | Before | After |
| --- | --- | --- |
| Tap with focus moved before lift | ![Both checkboxes became selected](touch-transfer-before.png) | ![Only Pin is selected](touch-transfer-after.png) |
| Drag with focus transfer and lift in one frame | ![Far was committed on lift](touch-drag-transfer-burst-before.png) | ![Near remains selected](touch-drag-transfer-burst-after.png) |

The [24 paired replays](replays.json) passed 5 scenarios with the controls from `60b9955ac` and 24 with `337d09a9e`. Both runs made 2,078 checks. They used the same inspector, scene inputs and renderer sources. The shared [focus check](../../../../crates/glassloom/src/focus.rs) detects transfers both during rendering and when a release arrives before GPUI delivers blur notifications. An initially unfocused control remains clickable.

* The button, checkbox, switch and segmented picker exercise `mouse-transfer` and `touch-transfer`. The button, switch and picker also exercise `touch-drag-transfer`. Each repeats with `-burst` to deliver focus traversal and release before the next paint. All eleven burst cases used to commit the old action. The checkbox also committed both slower releases. The picker, button and checkbox retained a pressed highlight on the transfer frame in at least one slower replay.
* The stepper exercises `touch-blur-burst` and `touch-drag-blur-burst`. The old lifts changed 5 to 6 or 4. The corrected stepper stays at 5 until Space activates Reset once.
* Every replay checks the first control's value and change count. The Pin scenes also verify focus, the second control’s binding and its painted checkmark. Animated surfaces may settle after transfer.

```sh
node site/scripts/inspect.mjs run native/range --backend macos --scenario touch-drag-transfer-burst --capture frames
node site/scripts/inspect.mjs run native/check --backend macos --scenario touch-transfer --capture frames
node site/scripts/inspect.mjs suite --backend macos --jobs 4 --capture frames
```

The inspector used a hidden 360 × 200 pt Metal window at 2× on macOS 27.3.1, Apple M2 Max, Light appearance. Reduce Motion, Reduce Transparency and Increase Contrast were off. Input comprised GPUI mouse, keyboard and direct contact events, simulated activation and traversal through the window’s tab stops. Physical simultaneous input, system focus routing, presented animation timing and iOS 27 or iPadOS 27 comparisons for these sequences remain unverified.
