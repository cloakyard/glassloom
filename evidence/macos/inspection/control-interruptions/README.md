# Interrupting a press with a key or a window change

Hold a finger on Far, press Right to move the keyboard cursor from Near to Mid, lift the finger, then press Space. The old picker committed Far on lift. The corrected picker waits for Space and selects Mid.

| Before | After |
| --- | --- |
| ![Far has taken the selection and keyboard ring](before.png) | ![The keyboard ring and selection remain on Mid](after.png) |

The [29 replays](replays.json) used the same inputs and checks on both builds. The earlier controls from `d9bc64daa` passed 22. The controls from `1d5e0fa28` passed all 29, with 2,472 checks. The full native suite then passed 12,985 checks in 168 scenarios.

## What changed

The input system can clear the visible highlight on key down and still turn the eventual finger lift into a mouse click. Each focused control now clears its [pending press](../../../../crates/glassloom/src/touch.rs) when it receives the key. The checkbox also clears this state on window deactivation. Space ends button tracking before invoking the action, so the mouse release cannot invoke it again before the next paint.

| Replay | Previously observed | After the fix |
| --- | --- | --- |
| `touch-escape` | Four late lifts selected Far, changed 50% to 75%, checked the box or switched on. | Escape keeps the original value. A fresh tap commits once. |
| `touch-deactivate` | The checkbox highlight returned on reactivation. The old lift toggled it. | The checkbox stays idle until the fresh tap. |
| `touch-key` | Lifting on Far displaced the keyboard choice. | Space commits Mid once. |
| `mouse-key-burst` | Space and the old mouse release invoked the button twice in one frame. | One action reaches the host. |

All five controls cover stationary contact. The button, segmented picker, slider and switch also cover a claimed drag with `touch-drag-escape`, `touch-drag-deactivate` and `touch-drag-key`. The slider publishes 75% during the drag. Escape or deactivation restores 50% once, and a fresh tap sets 75%. Right instead takes the live value to 80%. The inspector samples the outer edges of the two overlapping thumb positions to verify the painted step. The button and checkbox both cover the mouse and Space burst.

## Replay on a Mac

```sh
node site/scripts/inspect.mjs run native/range --backend macos --scenario touch-key --capture frames
node site/scripts/inspect.mjs run native/strength --backend macos --scenario touch-drag-escape --capture frames
node site/scripts/inspect.mjs run native/command --backend macos --scenario mouse-key-burst --capture frames
node site/scripts/inspect.mjs suite --backend macos --jobs 3 --capture frames
```

The inspector used a hidden 360 × 200 pt Metal window at 2× on macOS 27.3.1, Apple M2 Max, Light appearance. Reduce Motion, Reduce Transparency and Increase Contrast were off. It dispatched direct contacts, mouse and keyboard events and simulated activation. Physical simultaneous input, OS focus routing, presented frames and iOS 27 or iPadOS 27 comparisons for these sequences remain unverified.
