# Keeping pane sizes stable across interrupted drags

The [divider](../../../../crates/glassloom/src/split.rs) previews the leading pane size while the pointer is down. Only a completed drag can commit that preview. A touch tap may focus the divider. Its two synthetic mouse events must leave the size and any physical mouse drag alone.

The divider from `2d1a62509` passed 8 of the [21 scenarios](../../../../reference/inspection/split.rs). The revised divider from `6b8d86835` passed all 21. Each run checked 1,191 assertions. The [paired results](replays.json) include the build hashes, gestures, accepted sizes, callback counts and the rendered size at each measured step.

| Sequence | Before | After |
| --- | --- | --- |
| Drag from 180 to 228 pt. Move keyboard focus to Pin without lifting. | ![A stale preview remains at 228 pt](touch-drag-transfer-before.png) | ![The same frame restores the 180 pt pane](touch-drag-transfer-after.png) |
| Drag vertically, move focus, release before paint and press Space. | ![Pin checks but Library grows to 164 pt](touch-drag-vertical-transfer-burst-before.png) | ![Pin checks and Library stays at 100 pt](touch-drag-vertical-transfer-burst-after.png) |
| Hold a mouse drag, tap the divider by touch, then release the mouse at 244 pt. | ![The tap cancels the drag and leaves 180 pt](mouse-hold-tap-before.png) | ![Mouse release commits 244 pt once](mouse-hold-tap-after.png) |

Nine focus changes previously left stale pixels, committed an unintended size or let the late input take focus back. Two taps during mouse drags canceled the original edit. Two other taps moving only 2 pt committed that movement as a resize, even after Escape. All 13 now pass. Eight other cases check normal horizontal, vertical and right-to-left resizing, key takeover, Escape, touch cancellation and a missing mouse release.

`dividerPt` measures the width or height of the leading pane from the pixels of the rule or focus ring. A right-to-left layout measures from the right. Compare it with `value`, the host's saved preference. For a normal drag they differ by 48 pt at `cross`. The release delivers another 16 pt of movement. Both must show a 64 pt increase with one callback.

Run on a Mac with Metal. The last command checks the archive and image hashes on any platform.

```sh
python3 scripts/inspect-macos.py run native/split --scenario touch-drag-transfer-burst --capture frames
python3 scripts/inspect-macos.py suite native/split --jobs 4 --capture frames
python3 -m unittest scripts.test_inspect_macos.Inspection.test_split_focus
```

Tests ran on macOS 27.3.1 with an Apple M2 Max in a hidden 360 × 200 pt Metal window at 2× in Light appearance. Reduce Motion, Reduce Transparency and Increase Contrast were off. GPUI simulated keyboard input, focus traversal, mouse and direct touch. Physical mixed input, native focus routing, presentation timing, nested inspectors and matching iOS 27 and iPadOS 27 gestures remain unverified.
