# Interrupting a drag across a focused tab bar

Drag from Today to Notes and keep holding. Move keyboard focus to Pin. The selection lens should return to Today while the contact stays down. Releasing should leave focus on Pin so Space can check it.

The [paired runs](replays.json) used the same [scenes](../../../../reference/inspection/scenes.rs) with the navigation code from `fa44b57dc` and then `b5d20d7af`. The earlier code passed 16 of 23 scenarios. The revised [dock](../../../../crates/glassloom/src/navigation/dock.rs) passed all 23. Each run made 2,012 checks, including 974 in the eight additional cases.

| Touch sequence | Before | After |
| --- | --- | --- |
| Transfer focus and wait 720 ms plus one 16 ms frame while holding | ![The raised lens stays on Notes](touch-drag-transfer-before.png) | ![Today has its resting fill and the raised lens is gone](touch-drag-transfer-after.png) |
| Transfer focus and release before paint, then press Space | ![Notes opens and Pin stays unchecked](touch-drag-transfer-burst-before.png) | ![Today stays open and Space checks Pin](touch-drag-transfer-burst-after.png) |

Both mouse and touch previously opened Notes after focus moved to Pin. Escape also let the pending release pick Notes. Pressing Home on Today exposed the same problem because the selected key stayed unchanged. The revised bar cancels the active gesture on keyboard navigation even when the host receives no change. Right during the drag still opens Map once.

The recorded `centers` are horizontal centers in points of the narrow selection lenses, excluding the full-width glass bar. The replay separately checks the title, each resting face and the host callback count. A mouse still hovering Notes can tint its face after cancellation. Moving outside must clear that tint.

Run the first two commands on macOS with Metal. The last command checks the archived results and image hashes on any platform.

```sh
python3 scripts/inspect-macos.py run native/views --scenario touch-drag-transfer --capture frames
python3 scripts/inspect-macos.py suite native/views --jobs 4 --capture frames
python3 -m unittest scripts.test_inspect_macos.Inspection.test_tab_focus
```

Tests ran on macOS 27.3.1 with an Apple M2 Max in a hidden 360 × 200 pt Metal window at 2×. Light appearance was active. Reduce Motion, Reduce Transparency and Increase Contrast were off. GPUI simulated mouse, direct contact, focus traversal and keyboard events. Physical input, system focus routing, presentation timing and comparable iOS 27 and iPadOS 27 gestures remain unverified.
