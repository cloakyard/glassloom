# Ending a press in a point menu

The [context menu fixture](../../../../reference/inspection/context.rs) sends a right click to Atlas, retains the `GlassMenu::open_at` result and presses Notes with a mouse or simulated direct touch. It records selection and paint independently. `popupOpen` reads the retained handle. `panelChanged` compares the command area against the closed image. `value` is 0 for no command, 1 for Map or 2 for Notes. `changes` counts actual callbacks.

The menu from `12d693f61` passed 13 of 22 scenarios. The fix in `d77c51e1e` passed all 22. Each run checked 1,710 assertions across 168 checkpoints. The [paired records](replays.json) include the exact inputs, build hashes, focus owners, callbacks and image checksums.

| Sequence | Before | After |
| --- | --- | --- |
| Hold Notes and move focus to Pin. Inspect the transfer frame. | ![Pin receives focus while the menu still covers Atlas](mouse-transfer-transfer-before.png) | ![Pin receives focus and the menu disappears immediately](mouse-transfer-transfer-after.png) |
| Press Home and release the mouse over Notes before another frame. | ![The old release chooses Notes and closes the menu](mouse-key-before-paint-late-up-before.png) | ![Map stays highlighted for keyboard activation](mouse-key-before-paint-late-up-after.png) |
| Move outside with no button held, then deliver a late release over Notes. | ![The old release activates Notes](mouse-lost-outside-late-up-before.png) | ![The menu waits for a new press](mouse-lost-outside-late-up-after.png) |

Six mouse releases previously ran the wrong command. One followed a transfer of focus before paint, two followed keyboard navigation and three followed button loss or a replacement press in the padding. Three other focus transfers left a visible panel for one frame after its handle reported closure. All nine cases now pass.

The other 13 scenarios protect normal selection, holding, dragging to another command, leaving and returning with the button held, touch cancellation, keyboard takeover from touch, Escape, deactivation and pressing during reveal. Both keyboard and pointer activation restore focus to Atlas. Moving focus to Pin leaves Pin in control. The replay checks dismissal on deactivation but does not require a particular focus owner after reactivation.

Run the first two commands in a logged-in macOS session. The last checks the saved results and PNG hashes on any platform.

```sh
python3 scripts/inspect-macos.py run native/context --scenario mouse-key-before-paint --capture frames
python3 scripts/inspect-macos.py suite native/context --jobs 4 --capture frames
python3 -m unittest scripts.test_inspect_macos.Inspection.test_context_interruptions
```

The test used macOS 27.3.1 on an Apple M2 Max with a hidden 360 × 200 pt Metal window at 2× in Light appearance. Reduce Motion, Reduce Transparency and Increase Contrast were off. GPUI simulated activation, keyboard, mouse and direct contact. The context menu opened by right click in every scenario, including the tests that then used touch. Long press to open, toolbar overflow, physical input, other platforms and comparison with iOS 27 or iPadOS 27 remain unverified here.
