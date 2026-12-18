# Dispatch desktop recordings

The [example](../../../crates/glassloom/examples/dispatch/scene.rs) opens four messages in a 704 × 512 pt host. Each recording follows [the same 63 inputs and observations](../../../ports/dispatch.steps). The action strip, sheet and cover all use the shared glass surface.

| Recordings | Conditions | What the report measures |
| --- | --- | --- |
| [macOS](mac/results.json) | [macOS 26.7.3](mac/host.txt), 1× Aqua, [Reduce Motion and Reduce Transparency on](mac/conditions.json) | Active key window, pixels below the 32 pt title bar |
| [Windows](windows/results.json) | [Windows Server 2022](windows/host.json), 96 DPI | Client size, single window, action edges and sheet heights |
| [Linux](linux/results.json) | X11 and Wayland at 1× and 2× | Geometry, pixels, and the focused node, toggles and buttons exposed through AT-SPI |

The [hosted Mac and Windows run](https://github.com/cloakyard/glassloom/actions/runs/49451191432) used the same application revision as Linux. Each state name in a report identifies a PNG in the corresponding recording folder. For example, compare [the armed row](linux/wayland/2/armed.png) with [the reversal](linux/wayland/2/reverse.png). Linux uses the host and scale as subdirectories.

## What to look for

* Pin opens to 88 pt. Archive and Later occupy the opposite edge. Mirror moves both to the left with Archive outermost. White text remains visible on both dark fills.
* Reversing a drag, moving vertically and releasing outside the row all preserve the sender order. A full swipe released inside archives the first message. On Linux the next row takes focus.
* The list scrolls at the 350 pt stop. Once its top is visible, a further upward wheel event shrinks the sheet to 176 pt. A drag to 376 pt settles at 350 pt. Escape restores 456 pt during a second drag. Releasing the pointer then leaves the sheet open.
* Tab and Shift-Tab wrap inside the sheet. The reader covers the host. Closing it with Escape or Back restores Read full. On closing the sheet, focus returns to the second message. Linux exposes that sequence through AT-SPI.
* Frost changes both the rows and the sheet. The report counts square points where a channel changed by more than 12. The sheet has a backing to reduce interference from the inbox. The transparent Linux and Windows captures also check a blank patch for stray text.

Run `python3 scripts/verify-dispatch.py` from the repository root to regrade all six runs against the recorded results. The [checker](../../../scripts/verify-dispatch.py) measures the grip and the first list marker independently where both are visible. It compares restored regions after release, dismissal and reset, with an allowance for the pointer in Wayland captures.

These recordings exercise desktop pointer, keyboard and wheel input. They leave native SwiftUI and iOS comparisons, touch and trackpad inertia, intermediate animation frames, speech, dark appearance and other accessibility settings open. The cover fills its host inside a single window.
