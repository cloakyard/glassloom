# A slider or switch moves during a press

The native inspector ran 101 scenarios for the switch, stepped slider and continuous slider. **91 passed before the fix and 101 passed afterwards**, with 8,156 checks in each run. The [paired report](replays.json) records the 18 new cases, including eight that already passed. Both runs used the same inspector and the original controls came from `fd5ba0ce7`.

## What changed

| Interruption | Before | After |
| --- | --- | --- |
| Switch returns to its starting point before lift | ![The switch still previews On](switch-before.png) | ![The switch rests at Off](switch-after.png) |
| Stepped slider returns after a touch drag | ![The slider still has a raised lens at 50 percent](slider-before.png) | ![The slider rests at 50 percent](slider-after.png) |
| Continuous slider becomes disabled during a hold | ![The disabled slider retains a glass lens](disabled-before.png) | ![The disabled slider has a muted resting cap](disabled-after.png) |

The relocation cases move the host 32 pt down and back between press and release. They cover stationary holds and drags with both mouse and direct contact. The inspector checks the vacated area, new location, lens geometry, host callbacks, late release and fresh input.

- **Switch.** All four old releases toggled the switch, so the next press toggled it back. Now the old release does nothing and the fresh press toggles once. Disabling and re-enabling also revokes a press. With `finish_drag_when_disabled(true)`, a drag already in progress can still finish while disabled.
- **Stepped slider.** A live mouse edit keeps 75%. A direct drag requests 75% and rolls back to 50% after the displaced frame. The control now lowers its lens on the first moved frame, before delivering callbacks. The next paint reflects the host's response.
- **Continuous slider.** Disabling during the initial hold clears the lens without starting an edit. Disabling during a drag retains the published value. A new drag followed by cancellation delivers its own editing start and end exactly once.
- **Focus.** When keyboard traversal reaches Pin just before the switch recognizes a drag, the switch used to take focus back and toggle on lift. It now leaves focus on Pin. Space checks Pin without changing the switch.

## Reproduce

Run from the repository root in a logged-in macOS session with Metal.

```sh
python3 scripts/inspect-macos.py suite native/soundings --capture frames
python3 scripts/inspect-macos.py suite native/strength --capture frames
python3 scripts/inspect-macos.py suite native/timeline --capture frames
python3 -m unittest scripts.test_inspect_macos.Inspection.test_range_feedback
```

The December 28, 2026 runs used hidden 360 × 200 pt windows at 2×, Apple M2 Max, macOS 27.3.1 (26C91), light appearance and standard motion, transparency and contrast. Input was simulated through GPUI. The [SwiftUI slide and lift recordings](../../macos/inspection/slider-switch.md) establish ordinary binding behavior. These interruption cases test Glassloom's handling of a changed host. Equivalent SwiftUI interruptions, hardware touch, physical presentation timing and other platforms remain unverified.
