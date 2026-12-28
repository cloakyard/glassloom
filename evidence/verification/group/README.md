# Transparent groups on desktop

On December 28, 2026, the Mac comparison passed after a fix for accessibility order. We compared a row of two conditional children and a sibling outside the group. [Web](../collections/README.md#transparent-groups) already covers a transparent group of buttons. The [Linux](linux/README.md) and [Windows](windows/README.md) keyboard replays now compare the interactive row to the same SwiftUI reference.

## Restoring children

The [SwiftUI reference](../../../reference/interaction/GroupAX.swift) and [GPUI example](../../../examples/group_focus.rs) used hidden windows on macOS 27.3.1 (26C91) at 2×. Both use the same AppKit reader, which walks every accessibility child without filtering roles or sorting by position. SwiftUI received accessibility presses. GPUI received Space and programmatic forward and backward focus requests. Each parent retained the three checkbox values.

| Change | SwiftUI and corrected Glassloom order | Left edges in pt |
| --- | --- | --- |
| Apply 4 pt horizontal padding inside a 30 pt frame | First, Second, Outside | 4, 40, 72 |
| Remove Second | First, Outside | 4, 36 |
| Reinsert Second | First, Second, Outside | 4, 40, 72 |
| Remove both children | Outside | 0 |
| Restore both children | First, Second, Outside | 4, 40, 72 |
| Apply the same padding outside the frame | First, Second, Outside | 4, 48, 88 |

[Before the fix](before.jsonl), AppKit returned First, Outside, Second after reinserting the middle child. Restoring the entire group put Outside first. Eight of 19 observations had the wrong order despite correct layout and GPUI focus. The [shared AppKit peer](../../../crates/glassloom/src/button_access.m) now reconciles newly mounted controls with their siblings in paint order on the main queue. Existing views keep their identities. Ordinary redraws only record sequence numbers. A reorder sends a layout change notification.

Two [SwiftUI runs](swiftui.jsonl) agreed across ten states. Three [Glassloom runs](mac.jsonl) agreed across 19. The checks include all three edits, selection on restoration, both modifier orders, and forward and reverse wraparound without an extra focus or accessibility stop. The extra GPUI traversal steps must preserve the preceding native tree. The windows stayed hidden, so AppKit reported no system focus. The recorded `gpuiFocus` comes from GPUI focus handles. The comparison leaves key-window Tab handling, VoiceOver speech and removal of the focused control open.

## Visible layout and pointer input

The [form study](../forms/README.md#layout-and-input) supplies visible light and dark captures from SwiftUI on macOS 27.2.1 (26B131) at 2×, with standard motion, transparency and contrast. The [grader](../../../scripts/verify-group-parity.py) remeasures wide, compact, mirrored and restored layouts and checks pointer callbacks. The 6 pt parent spacing and 4 pt insets give 14 pt between the grouped markers and 10 pt before the outside sibling. All marker edges agreed.

* Mac Metal covered light and dark at 2×.
* Linux llvmpipe covered X11 and Wayland in light and dark at 1× and 2×.
* Windows Server 2022 build 20348 covered light at 96 DPI.
* The [browser replay](../collections/web.json) covers six Chromium, WebKit and Firefox runs with keyboard traversal and the same marker boxes.

The native group requests no transition. These comparisons cover the resulting positions, restoration and visible hit regions. The hidden test reads the settled tree after three draws and a 10 ms main-queue opportunity. It does not measure display timing, speech or the first frame of a conditional change. The peer fix handles new mounts. Reordering already mounted controls and mixing controls with custom accessibility views need their own checks. The separate marker study only uses pointer input. The interactive row adds 152 Linux stops with AT-SPI and 19 Windows stops with UI Automation.

## Reproduce

Run the first command on any host with the form image dependencies. The grader checks the original failure and rejects eight altered records. The remaining commands use Xcode, the prepared GPUI checkout and a logged-in Mac. They keep both windows off screen.

```sh
python3 scripts/verify-group-parity.py
cargo build --locked -p glassloom-probe --example group_focus
work=$(mktemp -d)
target/debug/examples/group_focus --reference > "$work/swiftui.jsonl"
target/debug/examples/group_focus > "$work/mac.jsonl"
python3 scripts/verify-group-parity.py --swiftui "$work/swiftui.jsonl" --mac "$work/mac.jsonl"
```
