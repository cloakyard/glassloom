# Toolbar layout direction

SwiftUI reverses both the order of toolbar groups and the positions within a group. It keeps the commands in the same reading order. Compare the [left-to-right](swiftui/ltr/frame-0.png) and [right-to-left](swiftui/rtl/frame-0.png) recordings of Places. Both use English labels and the same physical left and right chevron symbols.

At 640 pt, six clicks from the title toward the trailing edge selected Previous, Next, Pin, no action for disabled Copy, Share and Add. At 360 pt, More was centered near x = 26 in the mirrored layout. Left entered the submenu and Right returned to its parent. The native recordings tested both arrow directions.

## Run the comparison

From the repository root, with Pillow and NumPy available, run `python3 scripts/verify-toolbar-direction.py`. The [verifier](../../../../scripts/verify-toolbar-direction.py) reads the images, command receipts and accessibility trees. It checks the [saved measurements](results.json) on every run. For fresh Linux windows, run `scripts/compare-adaptive-toolbar-linux --direction` with the Linux capture tools. The [desktop workflow](../../../../.github/workflows/toolbar.yml) runs the native reference and the Mac and Windows examples.

The [hosted run](https://github.com/cloakyard/glassloom/actions/runs/49198930809) produced the Mac, Windows and SwiftUI recordings. The Linux examples used the same revision on Mesa software graphics. Glassloom changes the width of a pane inside a 640 pt client. The SwiftUI example changes the window itself. The native traffic lights occupy part of the title area. The Glassloom pane reserves a 96 pt leading inset.

| Glassloom desktop | Configurations | Steps |
| --- | --- | ---: |
| macOS | Light and dark at 1× | 88 |
| Windows | Light and dark at 96 DPI | 88 |
| X11 | Light at 1×, 1.25×, 1.5× and 2× | 176 |
| Wayland | Light and dark at 1× and 2× | 176 |

## What the recordings show

- SwiftUI kept the same collapse boundaries in both directions. The first pair fits at 388 pt, the next group at 529 pt and Add at 537 pt. The [mirrored toolbar log](swiftui/rtl/toolbar.json) records the visible groups and subitems at each boundary and one point below it.
- The [native pointer and menu actions](swiftui/rtl/inputs.json) distinguish commands with similar geometry. The maximum difference in horizontal icon centers across the measured Glassloom layouts was 2 pt. The comparison checks the tips and tails of the double chevron to distinguish its direction from its location.
- With Keyboard Navigation enabled, the [native AX client](swiftui/rtl/focus/tree.json) observed Next → Pin → Share → Pin for Tab, Tab, Shift-Tab. Mac accessibility, Windows UI Automation and Linux AT-SPI agreed. The [44-step replay](../../../../ports/toolbar_direction.steps) checks the enabled state of Copy, the focused control, painted ring, menu row, callback log and status changes. Pointer clicks on inline buttons are graded by action and status. The resulting focus after a pointer click can vary by platform.
- With Share selected, F1 switched a 360 pt pane [to left-to-right](mac/light/direction/ltr.png) and [back to right-to-left](mac/light/direction/rtl.png). The selected row returned to the same bounds. Expanding the pane [returned focus to the inline action](mac/light/direction/promoted.png). Near the left window edge the child panel opens to the right to stay on screen. The logical entry key remains Left.
- Each platform log retains the available action, resize and frame entries. Some drivers also keep early images from first presentation or pointer presses. The comparison scores the settled images. The 528 observations measure command behavior and selected geometry. They do not establish presentation latency or identical glass optics.

## Open comparisons

In the native inline arrow probe, AX reported Add after either horizontal arrow from Next, yet no toolbar button reported focus and [the ring disappeared](swiftui/rtl/focus/left.png). The [idle control](swiftui/rtl/focus/idle.png) kept Next focused. We retain those AX observations separately. Glassloom changes submenu navigation and leaves inline horizontal arrow bindings to the host.

The example sets layout direction explicitly. It does not select a system language, translate strings, reshape mixed-script text or flip arbitrary artwork. Actual Arabic and Hebrew strings, speech, hardware timing and platform-specific window chrome still need comparisons.
