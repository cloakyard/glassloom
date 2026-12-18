# Unavailable choices and interrupted edits in Preferences

The [42 inputs](../../../ports/preferences-availability.steps) use the [Preferences example](../../../crates/glassloom/examples/preferences/scene.rs) with the shared picker and focus handoff. The [Linux results](linux/results.json) from [e7ce4d32](https://github.com/cloakyard/glassloom/commit/e7ce4d32) cover software Vulkan on X11 and Wayland at 1× and 2×. The [desktop workflow](https://github.com/cloakyard/glassloom/actions/runs/49509050097) at [f27beafc](mac/revision.txt) recorded [Mac AX with Keyboard Navigation on](mac/results.json) and [Windows UI Automation at 96 DPI](windows/results.json). The focused control agreed at every step across all six configurations. Each run had 30 focus moves. Two actions changed the selected sound. A click selected Ping and Space selected Drop.

| Interaction | Observed outcome |
| --- | --- |
| Disable previews while focused | Focus moves to Repeat alerts. Shift-Tab wraps to the slider and Tab skips the disabled switch. |
| Press Right, then Escape | The focus ring moves from Bell to Drop and back. Bell stays selected. |
| Disable Drop during a preview | Focus returns to Bell. Arrow keys skip Drop in both directions. Clicking Drop has no effect. |
| Press Ping, press Escape and release | The pressed shade clears before release. Bell stays selected. |
| Start a second press on Ping and release on disabled Drop | Bell stays selected. A fresh click on Ping commits once. |
| Disable the selected Drop option | The dimmed selection stays on Drop. The ring moves to Bell. Restoring Drop returns focus to it. |
| Disable the whole picker | Focus moves to Alert volume. Tab and Shift-Tab move directly between the slider and stepper. |
| Disable the switch and stepper together | Drop gains focus without an intermediate focus event on the stepper. |

The [grader](../../../scripts/verify-preferences-availability.py) compares the focus flags, event targets, enabled and sensitive flags, exported click actions and stored values. The [Mac observer](mac/observations.json) also captured the target of each AX focus, selection and value notification. On Linux and Windows the grader samples the ring separately from each segment face in ten light-mode frames per configuration. The [Windows](windows/unavailable-selection.png) and [Linux](linux/x11/1/unavailable-selection.png) recordings show the same focus and selection changes. In [the held frame](linux/x11/1/hold.png), Ping reads RGB (180, 180, 181). [Escape](linux/x11/1/cancel-hold.png) restores (216, 217, 218). A [disabled selection](linux/x11/1/unavailable-selection.png) still shows a distinct blue fill.

The earlier build blurred the window before selecting a replacement. Each `before.json` retains the two affected event sequences and Orca utterances from that experiment. All four AT-SPI clients observed the extra window focus. Only the [X11 1× reader](linux/x11/1/before.json) announced “Preferences frame”. With the direct handoff all four clients report just the destination. Orca 48.1 reads that control in all four runs. On Wayland it still reads the selected sound only when focus returns after Space. The reader used a private X display for its keyboard map. These are debug utterances. Audio, physical input and native SwiftUI behavior for individual disabled segments remain open.

The [Orca recorder](../../../ports/linux/preferences_orca.py) closes its measurement interval before stopping the reader. It then sends Tab inside the disposable session to wake the accessibility event loop and checks that Orca finished writing the log. Earlier captures missed the final control name in three of four runs. The grader now requires one announcement naming the destination for each focus move. A key echo by itself fails the check.

## Reproduce

Run `python3 scripts/verify-preferences-availability.py` to grade the saved evidence. On a prepared Linux desktop, run `scripts/compare-studio-linux --preferences-availability` with an optional directory containing `preferences` and `fixture_pointer`. Set `GLASS_PREFERENCES_ORCA` to the English Orca executable to repeat the speech checks. The live replay reads the bounds reported by each system before clicking. Pixel samples in the archived check use the recorded Linux and Windows geometry.

The [desktop workflow](../../../.github/workflows/preferences-focus.yml) launches a fresh app for this trace after the original focus replay. Run `python3 scripts/verify-preferences-availability.py --desktop DIR` on the extracted `availability` directory. The Mac observer uses Keyboard Navigation and listens for AX notifications. The Windows driver reads UI Automation after every step.
