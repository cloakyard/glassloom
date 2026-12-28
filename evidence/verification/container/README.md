# Shared glass across controls

The verified case is one piece of regular glass joining circular toolbar controls with separate actions. The [SwiftUI reference](../../../reference/groups/GroupReference.swift) uses GlassEffectContainer on macOS 27.2.1 (26B131), 2×, both appearances with default motion, contrast and transparency. The gap between two 44 pt tools moves through the 32 pt container spacing. The [grader](../../../scripts/verify-container-parity.py) measures the bridge at the midpoint between their glyphs and compares masks to the matching SwiftUI frame.

| Platform | Observations |
| --- | --- |
| Mac | The [pair](../../interaction/toolbar-group/pair/results.json) and [trio](../../interaction/toolbar-group/three/results.json) include a second 60 pt size, spacing variants, pointer ownership and return to the original position. The [Mac accessibility client](../../interaction/toolbar-group/ax.json) focused eight presets and checked 56 gaps. |
| Linux | [Software Vulkan](../../interaction/toolbar-group/linux/) on X11 and Wayland at 1× and 2× gave 40 settled trio states. Both joins reached the 8 pt and 32 pt gap references within 2 pt. Rejoining restored the original crop exactly. |
| Windows | The [desktop replay](../../interaction/groups/windows/) at 96 DPI verified pairs and mixed-size horizontal and vertical trios. The measurement checks named UI Automation children, icon centers, overlap, cancellation and bridge recovery. |
| Web | The [package replay](web/) ran 84 WebGL 2 states in Chromium, Firefox and WebKit on macOS 27.3.1 at 2×. The 44 pt pair reversed direction twice. The largest bridge difference was 1 pt in light and 2 pt in dark. The smallest intersection over union was 0.9948. Repeated gaps rendered identically. |

On Web, the canvas is hidden from assistive technology. The two underlying buttons retained their names and keyboard actions. Clicks on the left, in the bridge and on the right yielded the same cumulative counts as SwiftUI. WebKit skipped buttons on plain Tab in this configuration, so the test focuses each directly before sending Space and Return. The [toolbar comparison](../toolbar/README.md) separately exercises activation, keyboard focus and accessibility for the buttons on each host.

These measurements sample geometry at specific gaps. They do not establish frame timing, a physical surface tension simulation, arbitrary shape unions, matched identities between screens or continuous recoil at separation. The dark SwiftUI bridge appears slightly earlier than Web at the 16 pt gap. The Web comparison uses software and Apple GPU paths as identified in each JSON file.

Run `python3 scripts/verify-container-parity.py`. To capture the Web case after extracting a preview, set `GLASSLOOM_WEB_PACKAGE` to the extracted glassloom-web directory, then run `node site/scripts/test-container-parity.mjs output` followed by `python3 scripts/verify-container-parity.py --web output`.
