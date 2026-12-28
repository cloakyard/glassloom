# Form on four platforms

On December 28, 2026, the representative comparison passed for Form. We used a column form for appearance, reflow and hit testing, and grouped settings for keyboard traversal, accessibility and edits. The [grader](../../../scripts/verify-form-parity.py) compares the form as a container. Individual switch, picker, stepper and slider appearance and spring behavior have their own checks.

## Layout and input

The [SwiftUI column reference](../../../reference/interaction/FormReference.swift) used macOS 27.2.1 (26B131), 2×, an active window and standard motion, transparency and contrast. We remeasured the archived desktop pixels and replayed the [same pointer locations](../../../reference/interaction/forms.points) in three browsers. The column width changed from 472 to 256 pt, then returned to 472 pt mirrored and finally to its original layout. SwiftUI requests no animation for those changes. We compared each resulting pose and restoration. The 15 callbacks and two misses agreed, including hits on both sides of a group boundary. SwiftUI records completed taps and GPUI records pointer down.

| Target | Input and rendering | Result |
| --- | --- | --- |
| [Mac](../../interaction/forms/results.json) | Metal, 2×, light and dark, simulated pointer | All marker edges matched. Text edges differed by at most 1 pt. Switch travel was 18 pt. |
| [Linux](../../interaction/forms/linux/light/results.json) | X11 and Wayland, llvmpipe, 1× and 2×, light and [dark](../../interaction/forms/linux/dark/results.json), scripted pointer | Matched all marker edges. Text edges differed by up to 13 pt and switch position by 5 pt. Switch travel was 18 pt. |
| [Windows](../../interaction/forms/windows/light/results.json) | Windows Server 2022 build 20348, 96 DPI, light, pointer, keys and UI Automation | Matched all marker edges. Text edges differed by 9.5 pt and switch position by 5 pt. Space, click and drag each produced 18 pt of travel. |
| [Web](web.json) | Headless Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1 on macOS 27.3.1 (26C91), 2×, light and dark, Playwright mouse | Matched every marker edge and final image. The largest nested fill difference was two levels out of 255. |

## Control order and edits

We ran a [SwiftUI grouped form](../../../reference/interaction/FormAX.swift) twice on macOS 27.3.1 (26C91). Both runs produced identical [observations](swiftui.json). The hosting window stayed hidden. The probe requests the accessibility tree for its own process and invokes the controls directly. Some actions returned false even though the bound value changed. We therefore checked the resulting roles, labels, choices and values after every action. The switch turned off, repeats increased to two, Drop replaced Bell and volume increased from 0.5 to 0.6. All edits survived narrowing from 500 to 274 pt and restoring. This reference measures accessible order and edit results. It cannot establish keyboard focus in a key window.

The separate [desktop replay](../../interaction/preferences-focus/README.md) measured 28 steps per configuration on macOS 26 with Keyboard Navigation on, Windows at 96 DPI and all four Linux configurations. It supplied 168 observations from AX, UI Automation and AT-SPI. Each configuration matched the four native edits. Focus moved 16 times and stayed on the slider through resizing, enlarged text and mirroring. The [paired Mac field panel](../layout/README.md#keyboard-and-accessibility) records the different behavior with Keyboard Navigation off.

The [browser replay](../../../site/scripts/test-form-parity.mjs) visited all six interactive controls and the radio group by accessible role and name. With WebGL 2, all 84 sampled focus and value states agreed. Tab crossed the switch, repeats, selected sound and slider. WebKit used Option-Tab. Right moved the keyboard cursor to Drop while Bell remained selected. Space committed the change. The slider kept focus as the viewport moved from 1210 to 390 CSS px and back. Shift-Tab returned through the selected sound and repeats to the switch.

## Remaining differences

The [older grouped geometry study](../../interaction/preferences/README.md) showed a 24 pt offset at 274 pt width where Glassloom preserves a long label by moving the value underneath. That compact grouped layout, dark Windows, physical input, VoiceOver, Narrator and display timing remain outside this pass. Orca announced the selection immediately on X11 and only on return on Wayland. The browser and desktop runs used different viewport widths for the edit test.

## Repeat

Run the first command on any host with the measurement dependencies. On Mac, use the next commands to capture new native observations and replay the built site with Playwright. Serve the built site on loopback before starting the browser test.

```sh
python3 scripts/verify-form-parity.py
work=$(mktemp -d)
xcrun swiftc -parse-as-library reference/interaction/FormAX.swift -o "$work/form"
"$work/form" > "$work/swiftui.json"
SITE_URL=http://127.0.0.1:4321 node site/scripts/test-form-parity.mjs > "$work/web.json"
python3 scripts/verify-form-parity.py --swiftui "$work/swiftui.json" --web "$work/web.json"
```
