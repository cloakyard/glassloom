# Moving focus away from a slider during contact

Hold the Glass strength slider, transfer keyboard focus to Pin, release and press Space. The [slider](../../../../crates/glassloom/src/slider_control.rs) now leaves focus with Pin. An interrupted touch drag restores the original 50% value exactly once. On a mouse edit the slider keeps the last accepted position and ignores later movement and release.

The [paired runs](replays.json) used the same [inspector scenes](../../../../reference/inspection/scenes.rs), with the slider from `7b638a9de` and then `04d72512e`. The earlier slider passed 18 of 27 scenarios. The revised slider passed all 27. Each build ran 2,912 assertions, including 1,088 across the nine new scenarios.

| Sequence | Before | After |
| --- | --- | --- |
| Focus transfer and release before the next paint, then Space | ![Slider kept focus and changed to 75%](touch-transfer-burst-before.png) | ![Value stays at 50% and Space selects Pin](touch-transfer-burst-after.png) |
| Drag to 75%, transfer focus and move to 25% before paint | ![The stale movement briefly changed the preview to 25%](touch-move-transfer-burst-before.png) | ![Slider and preview return to 50%](touch-move-transfer-burst-after.png) |

All six sequences with input between traversal and paint previously changed the value or fired an extra callback. A late tap or the first horizontal movement could also take focus back from Pin. The other three sequences waited for a paint before release. Their active rail tint persisted for the transfer frame.

The replay checks the slider cap, glass panel strength and active rail color separately from the host value and callback count. In `touch-drag-transfer`, GPUI delivers blur after painting the frame supplied by the host at 75%. The tint clears on that frame. The host receives 50% on blur and the next paint must show 50%. In `touch-drag-transfer-burst`, the late input arrives before paint. The transfer frame itself must show 50%.

Run on macOS with Metal, or recheck the archived results using the last command on any platform.

```sh
python3 scripts/inspect-macos.py run native/strength --scenario touch-move-transfer-burst --capture frames
python3 scripts/inspect-macos.py suite native/strength --jobs 4 --capture frames
python3 -m unittest scripts.test_inspect_macos.Inspection.test_slider_focus
```

Tests ran on macOS 27.3.1 with an Apple M2 Max in a hidden 360 × 200 pt window at 2×. Light appearance was active. Reduce Motion, Reduce Transparency and Increase Contrast were off. Input used simulated GPUI mouse, direct contact, keyboard events and focus traversal. Physical mixed input, platform focus routing, presented timing and matching iOS 27 and iPadOS 27 gestures remain unverified.
