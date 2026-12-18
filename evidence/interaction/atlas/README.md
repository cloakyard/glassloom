# Adaptive tabs in Atlas

[Atlas](../../../crates/glassloom/examples/atlas/scene.rs) follows a field note and a three-stop walk through four destinations. The application receives keys, pointer clicks and window events. The expected selections and placements live in the [checker](../../../scripts/verify-atlas.py), outside the application.

| Step | Before | After | What to compare |
| --- | --- | --- | --- |
| Minimize | [Wide bar](linux/x11/1/mirror.png) | [Inline](linux/x11/1/mini.png) | The counter moves beside the tabs. The new space changes which edge the detail covers. |
| Hide and restore | [Logbook only](linux/x11/1/hide.png) | [Both sections](linux/x11/1/restore.png) | Notes fills the gap. Tides becomes selected when Forecast reappears. |
| Change strength | [Clear](windows/clear.png) | [Frosted](windows/frost.png) | Both the accessory and detail pane use the same strength setting. |
| Return to the journal | [Before switching](linux/wayland/1/uncut.png) | [After wrapping](linux/wayland/1/compactwrap.png) | The same 13 UTF-16 units remain selected. |
| Reflow | [Padded](windows/room.png) | [Desktop](windows/fit.png) | The final eight characters stay selected while earlier rows come into view. |

## How to read the evidence

Each run covers the same [53 inputs and states](../../../ports/atlas.steps) in a 704 × 512 pt client area. The first step records the initial window. A separate edit log contains the text as UTF-8 hex, UTF-16 selection endpoints, undo and redo availability, alignment and formatting. The checker reconstructs the note from the [original text](../../../crates/glassloom/examples/quill/note.txt). It also requires a single foreground window, checks the selected tab's painted position and measures the bottom band of the chart, visible sun and changes to both glass regions. After two undo commands and a return to the beginning, the note must look like the opening frame.

[Linux](linux/results.json) covers X11 and Wayland at 1× and 2× with software Vulkan. AT-SPI independently reports the two named tab lists, visible order, selected tab, focus, toggle states, and journal text and selection. The wave emoji counts as one Unicode scalar in AT-SPI and two UTF-16 units in the edit trace. The first chart can reach the accessibility tree before the compositor displays it. The recorder waits for the selected label to paint and retains the initial frame in the temporary capture directory when it has to retry.

[Windows](windows/results.json) covers the client area on [Windows Server 2022](windows/host.json) at 96 DPI. This [desktop run](https://github.com/cloakyard/glassloom/actions/runs/49395578416) used the public example, desktop keys and pointer clicks. The Windows trace checks the window and rendered outcome. The Linux accessibility checks apply only to the Linux recording.

## Measure the editor on the same Mac

The [Mac replay](https://github.com/cloakyard/glassloom/actions/runs/49393955715/job/152025378164) recorded [Atlas](mac/results.json) and [SwiftUI TextEditor](mac/swiftui/conditions.json) on [macOS 26.7.3](mac/host.txt) in Aqua at 1× with Reduce Transparency and Reduce Motion enabled. The [Swift reference](../../../reference/interaction/QuillReference.swift) uses the same note and 592 × 216 pt editing region. All eight native text values and selection ranges matched. The Mac run predates the public bar metrics builder. Linux and Windows used the later defaults.

Subtract the opening frame from the selected title, including the area left by the caret. Within the first 152 × 32 pt of the document, the bounds of pixels changing by more than 15 in any sRGB channel were as follows.

| Recording | Left | Top | Width | Height |
| --- | ---: | ---: | ---: | ---: |
| [SwiftUI](mac/swiftui/title.png) | 4 | 0 | 66 | 17 |
| [Quill with default padding](../quill/mac/results.json) | 11 | 8 | 65 | 20 |
| [Atlas with desktop metrics](mac/title.png) | 5 | 0 | 65 | 17 |
| [Windows](windows/title.png) | 5 | 0 | 64 | 17 |
| [X11](linux/x11/1/title.png) and [Wayland](linux/wayland/2/title.png), both scales | 5 | 0 | 68 | 17 |

The title change on Mac begins 1 pt farther right and ends at the same right edge. Measuring the first three lines independently explains why the desktop preset keeps its 5 pt inset. In [SwiftUI](mac/swiftui/start.png) and [Atlas](mac/start.png) the dark ink starts at x = 6 pt and y = 3, 20 and 37 pt. The second and third lines still differ by up to 1 pt in height or width. The checker measures pixels with every sRGB channel below 150. Its 2 pt regression tolerance applies only to these bounds. It does not establish overall visual parity.

## Reproduce

Use `python3 scripts/verify-atlas.py` to regrade archived recordings. Use `scripts/compare-studio-linux --atlas` for a new Linux run after configuring the [Linux dependencies](../../../ports/linux/Dockerfile). The [desktop workflow](../../../.github/workflows/studio-runtime.yml) records on Windows and macOS. Grade an extracted artifact with `python3 scripts/verify-atlas.py --desktop DIRECTORY`.

The host controls visibility, order, minimization and the proposed slot size. This study measures settled frames. Native tab customization, automatic scroll-driven minimization, drag reordering, continuous resizing, screen reader speech and hardware presentation timing remain open. The SwiftUI editor reference covers the note only. It provides no native reference for the tab bar or arrangement.
