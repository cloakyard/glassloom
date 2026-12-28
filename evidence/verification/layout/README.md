# Stacks, layers, spacers and dividers

On December 28, 2026, the macOS, Linux and Windows examples passed the representative comparisons below for HStack, VStack, ZStack, Spacer and Divider. We tested the layout primitives with explicit sizes and gaps. They do not animate or receive focus on their own. We measured the movement of their children when the layout changed and followed keyboard focus and accessible actions through both rows of a live panel.

## Layout and input

The [SwiftUI study](../../../reference/interaction/StackReference.swift) and [Glassloom study](../../../crates/glassloom/examples/stacks/scene.rs) use the same 520 × 352 pt content area. The [grader](../../../scripts/verify-layout-parity.py) reads all 14 visible tile areas and bounds, two flexible spaces and three separator profiles from each of 36 desktop frames and six SwiftUI frames. It tests the wide layout, its compact mirror, then the return. Every tile moved the same distance as in SwiftUI on both changes. Every desktop renderer restored the measured area exactly.

| Target | Input | Largest tile or divider offset | Largest divider contrast difference out of 255 |
| --- | --- | ---: | ---: |
| [macOS 27.3.1, build 26C91](metal/results.json), Metal at 2× | Scripted pointer presses and layout changes | 0 pt | 1.33 |
| [Debian 13, X11 and Wayland at 1×](linux/light/results.json), Mesa 25.0.7 llvmpipe | Scripted keys and pointer | 0.5 pt | 1 |
| [Debian 13, X11 and Wayland at 2×](linux/dark/results.json), same renderer | Scripted keys and pointer | 0 pt | 1 |
| [Windows Server 2022 build 20348](../../interaction/stacks/windows/light/environment.json), 96 DPI, archived frames | Scripted keys and pointer | 0.5 pt | 1 |

Each row includes light and dark appearances. The Mac captures used active key windows, standard contrast, transparency and motion. The archived Windows [light](../../interaction/stacks/windows/light/results.json) and [dark](../../interaction/stacks/windows/dark/results.json) images were also regraded against the new SwiftUI frames. The Windows 11 ARM64 replay below adds keyboard focus and accessibility observations.

- **HStack and Spacer** shared spare width equally at 92 pt per gap in the wide row. The reversed row retained the two minimums of 24 and 12 pt. The second row switched from bottom to top alignment.
- **VStack and Divider** switched from trailing to leading alignment. Each rule remained 1 pt thick in the row, column and centered over Regular glass. The two fields and two switches kept a 57 pt center distance through input.
- **ZStack** clipped larger descendants to 80 × 72 pt. Five presses selected mint, blue, coral, no tile and mint in that order. SwiftUI logs completed taps and the Rust study logs mouse down. These checks compare target ownership.

## Keyboard and accessibility

The [SwiftUI panel](../../../reference/interaction/StackPanel.swift) and [public Rust example](../../../crates/glassloom/examples/stacks.rs) place two horizontal rows with flexible space in a vertical stack. A divider separates the rows. A glass surface sits behind them in a centered layer stack. On the first Mac run the [switch centers](before/gpui-switches.json) were 59 pt apart, against [57 pt in SwiftUI](before/native-switches.json). Specifying the example's text size and line height restored the 57 pt spacing. This avoids changing the default for other apps.

In the light Mac window at 2×, the [external AX client](../../../reference/interaction/StackPanelAX.swift) focused the first editor and entered **a**, Tab, **b**, Shift-Tab. The application focus, focus flags, accessible names, roles and values matched across [SwiftUI](native-fields.json) and [Metal](gpui-fields.json). Both strings survived traversal. The GPUI editor reports an AX frame inset by 1 pt. The grader checks horizontal centers and vertical spacing in window coordinates because the title bars differ.

The client also pressed **Show previews** and **Play sounds** using AX. Both the [native switches](native-switches.json) and [Glassloom switches](gpui-switches.json) changed once each. With Keyboard Navigation off, Tab and Shift-Tab skipped both switches and Space had no effect. A separate attempt to force switch focus via AX on the old build left SwiftUI unfocused and GPUI focused. This difference remains open for Toggle. The stack comparison measures traversal through the editable children and ordinary switch behavior.

In [X11](linux/light/x11-1/fields/panel.json) and [Wayland](linux/light/wayland-2/fields/panel.json), Tab focused the first editor. The same key sequence matched the Mac focus order and edits. Both AT-SPI click actions changed the expected switch. Linux permits ordinary Tab to focus switches, so Space then toggled the first and Shift-Tab wrapped to the second. The [AT-SPI client](../../../ports/linux/stack_panel.py) used xdotool and wtype in isolated Docker sessions. All 48 Linux states passed at 1× and 2×, including 96 checks that the visible focus ring agreed with the reported focus.

On Windows 11 ARM64 build 26300.10251 in UTM, the [UI Automation client](../../../ports/windows/stack-panel.ps1) tested the current Windows build at 96 DPI. [Field focus](windows/fields/panel.json) followed the same sequence and preserved both typed values. The [two switch actions](windows/switches/panel.json) exposed the same names and values through the Toggle pattern. Windows focused each invoked switch. The Mac skipped them with Keyboard Navigation off. In all nine Windows states, both focus probes matched the visible ring and all centers landed within 0.5 pt of SwiftUI. The window used the light appearance. This sample covers a virtual adapter and scripted input.

## Repeat

Run the archived comparison and the negative controls from the repository root.

```sh
python3 scripts/verify-layout-parity.py
python3 -m unittest scripts.test_stacks
```

On a 2× Mac in light appearance with Keyboard Navigation off, use `scripts/compare-stacks` and `scripts/compare-stack-focus`. The latter reads public Accessibility attributes in the launched windows and posts synthetic keys to their processes. It needs Accessibility access, and the scripted letters assume a US keyboard layout. For Linux use `scripts/compare-linux --stacks --focus` followed by `GLASS_APPEARANCE=dark scripts/compare-linux --stacks`.

For [Windows ARM64](../../../ports/windows/arm64.md), build the `stacks` example. Run the script in an interactive test desktop at 100% scaling, keeping the example in the foreground. Use a fresh output directory. Its screenshots cover the 520 × 352 client area.

```powershell
.\ports\windows\stack-panel.ps1 -Executable .\stacks.exe -OutputDirectory .\panel
python scripts/verify-layout-parity.py --windows panel
```

These observations leave caller-supplied animations, arbitrary alignment guides, dynamic text baselines, underflow, noncenter overlays, fractional scales, other material strengths, high contrast, physical touch and spoken feedback open. The results apply to the layout primitives. The interactive children have their own verification requirements.
