# Choosing a command during a menu reveal

A touch or mouse press could activate Notes before its label appeared. Holding that same press through the reveal also highlighted Notes and ran it on release. The [menu](../../../../crates/glassloom/src/menu/panel.rs) now uses each panel’s painted label opacity to decide when its rows accept pointer input. The menu keeps ownership of the gesture even when the initial press misses every visible command.

The [hidden replay](../../../../reference/inspection/menu.rs) ran the same inputs against the menu from `4cef3e7b2` and the fix from `4c32de121`. The first passed 6 of 13 scenarios. The second passed all 13. Each run made 776 checks across 101 frames. The [paired results](replays.json) record build hashes, inputs, command values, callback counts, label visibility and the number of painted glass panels.

| Sequence | Before | After |
| --- | --- | --- |
| Touch the second row at `early-press`. | ![Blank space below Layers](touch-reveal-hold-early-press-before.png) | ![The same blank space below Layers](touch-reveal-hold-early-press-after.png) |
| Keep holding until `revealed`. | ![Notes highlights under the stationary finger](touch-reveal-hold-revealed-before.png) | ![The menu opens with Notes unselected](touch-reveal-hold-revealed-after.png) |
| Open Set by touch and tap the unseen second command in its child panel. | ![Both panels close after the command runs](touch-branch-revealed-before.png) | ![Both panels remain open with Map selected](touch-branch-revealed-after.png) |
| Click where Notes will appear during a mouse reveal. | ![The menu closes after the command runs](mouse-reveal-revealed-before.png) | ![Notes remains available for a fresh click](mouse-reveal-revealed-after.png) |

Seven early releases previously invoked Notes. Six began on hidden rows in the root or child panel. The seventh dragged from the trigger and released before the label appeared. Every early release now leaves `changes` at zero. A fresh press on the visible row sets `value` to 2 and `changes` to 1 on release. The other six cases cover touch during settling, instant menus, trigger drags to visible commands and keyboard selection. A trigger drag may begin before Notes is visible and end on it once it appears.

The fixture checks `notesVisible` from contrasting glyph edges in the second row of the captured image. It reads `menuLenses` from the renderer’s glass primitives. Touch uses the default 400 ms reveal except for the zero-duration control. Desktop triggers open immediately by default. The animated mouse cases and keyboard case explicitly request 400 ms. The nested mouse case uses the default animation for a branch.

Run the first two commands in a logged-in macOS session. The third checks the saved results and PNG hashes on any platform.

```sh
python3 scripts/inspect-macos.py run native/menu --scenario touch-reveal-hold --capture frames
python3 scripts/inspect-macos.py suite native/menu --jobs 4 --capture frames
python3 -m unittest scripts.test_inspect_macos.Inspection.test_menu_reveal
```

The recordings used macOS 27.3.1 on an Apple M2 Max, a hidden 360 × 200 pt Metal window, 2× scale and Light appearance. Reduce Motion, Reduce Transparency and Increase Contrast were off. GPUI simulated mouse, direct touch and keyboard input. Physical input, other appearance and accessibility settings, context menus, toolbar overflow, other operating systems and visual comparisons with iOS 27 and iPadOS 27 remain unverified by this replay.
