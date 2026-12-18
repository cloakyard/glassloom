# Calendar selection in Almanac

[Example](../../../crates/glassloom/examples/almanac/scene.rs) · [Inputs](../../../ports/almanac.steps) · [Image and accessibility checks](../../../scripts/verify-almanac.py) · [SwiftUI reference](../../../reference/interaction/AlmanacReference.swift)

The left grid chooses an arrival. The right grid toggles individual sessions. Both share one glass strength, one date range and one definition of today. Each calendar paints a single surface underneath all its controls.

## What the replay checks

Each run follows 60 steps in one foreground window. The grader computes the day at each of the 42 positions from Python’s Gregorian calendar, including the first weekday and the mirrored order. It reads the blue fill at each position independently of the app. An empty array in `visibleDates` means no selection on the current page. A null value means Help covers the session grid. On Linux the accessible controls are checked even when obscured.

| Steps | Expected behavior |
| --- | --- |
| winter through earlier | January 31 pages to leap day. Tab leaves the grid and Shift Tab returns. A click on February 28 has no effect. Left skips it and Space selects February 27. |
| forward through february | Cross into March. End stops on the 15th and Right cannot move farther. Return to February and select the first available day. |
| remove through retained | Remove February 6, add the 13th and skip the 14th. Select the 15th in two different months. Returning to February retains the March choice. |
| week through narrow | Start on Monday, reverse the week, then move left to the 16th. Applying Limit drops the March choice and moves the arrival to February 5. |
| clear through outside | Change glass strength. Click Help and dismiss it with Escape. Open it with Space and click over Limit to dismiss. The range stays restricted. |
| menu through reset | Escape cancels the title menu. Reopen it, type S, then press Return to switch terms. Reset restores the original calendars. |
| desktop through expand | Repeat six selections at desktop density. The header dot focuses February 12 while the arrival stays on March 15. Return commits today. Remove a session and switch back to Large. |

## Recording conditions

- [Linux](linux/results.json) ran on software Vulkan under X11 and Wayland at 1× and 2×. Each of the 240 AT-SPI observations checks the named dates, availability, pressed state, menu items, dialog and focus. These checks do not assess speech output.
- [Windows](windows/results.json) ran in a foreground window on Windows Server 2022 at 96 DPI with desktop clicks and keys.
- [Mac](mac/results.json) ran on macOS 26.7.3 at 1× in Aqua with Reduce Motion and Reduce Transparency. The probe sent pointer events and GPUI keystrokes. [Run 49359633586](https://github.com/cloakyard/glassloom/actions/runs/49359633586) recorded both desktop jobs and the SwiftUI samples.

## SwiftUI comparison

Both Mac windows placed the graphical picker in a 308 × 328 pt slot. The reference uses the Gregorian calendar, US English, UTC noon and an inclusive January 24 through March 15 interval. Each frame sets the value directly. The native control occupies 139 × 148 painted pixels including the border. The Glassloom Desktop layout uses 138 × 148 pt.

For each frame, the checker finds the dominant gray selection fill in the SwiftUI grid and the blue selection fill in Glassloom. It rejects isolated glyph pixels and measures the centroid relative to the slot’s top left. These are estimates from a 1× capture. Positive offsets point right and down.

| Date in 2024 | Horizontal offset (pt) | Vertical offset (pt) |
| --- | ---: | ---: |
| January 31 | +0.31 | +0.10 |
| February 1 | −0.22 | +0.01 |
| February 27 | −0.28 | +0.04 |
| February 29 | −0.38 | +0.17 |
| March 1 | −0.20 | 0.00 |
| March 15 | −0.17 | +0.06 |

The samples establish selected-day positions for single dates. The fill, focus ring, heading, arrows and today marker still differ. SwiftUI’s range has no individual blackout dates. Native multi-selection, time fields, wheels, locale-specific formatting, dark appearance, unrestricted transparency and physical displays need separate comparisons.

Run `scripts/compare-studio-linux --almanac` on a prepared Linux host. Run `python3 scripts/verify-almanac.py` to check the saved captures with Pillow and NumPy. Use `--write` only to regenerate the result files from reviewed recordings.
