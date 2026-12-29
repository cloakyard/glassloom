# Library Settings focus and painted controls

The [Windows replay](../../../ports/windows/library_workflows.py) opens a second library, changes shared settings through UI Automation, then uses Left, Space, Right and Tab. The [SwiftUI recording](light/swiftui/observations.json) used macOS 27.2.1 build 26B131 with Keyboard Navigation off and accessibility actions. It kept keyboard focus in Profile through the edits. On Windows the active control changes with each action.

| Light appearance, 96 DPI | Settings access | Two-window keyboard return |
| --- | ---: | ---: |
| [Windows 11 ARM64 in UTM](../../windows/arm64/desktop/settings-access/results.json) | 22 | Not recorded |
| [Windows Server 2022 archive](windows/light/results.json) | 22 | [10](../library-settings-return/windows/light/results.json) |
| [Windows Server 2022 CI at b09c0a58](https://github.com/cloakyard/glassloom/actions/runs/52500374753) | 22 | 10 |

The [grader](../../../scripts/verify-library-settings-access.py) matched the full focused UIA element to its current control or window. Across the 86 Windows captures it sampled the top and bottom edges of 480 controls. There was one ring on each of 70 focused controls and no ring on the sampled controls in the 16 window-focus frames. The original Server capture returned to the New Window button on the final close. The ARM guest and later Server run returned to the window. Fresh captures require window focus.

Across the 50 Settings frames, the switch thumb, all 150 segment faces and the slider thumb agreed with UIA. Left moved the ring to Medium while Large stayed filled until Space. Right moved the slider from 75% to 80%. At all four tested values the thumb center was within one pixel of its expected position.

The [return check](../../../scripts/verify-library-settings-return.py) includes the two initial Windows focus frames before the eight shared steps. On Windows the first filter retained `p`, the second retained `la` after an unfocused Z, and explicit editing replaced it with `k`. The selected-place labels and screenshot text also agreed across [SwiftUI and Glassloom on Mac](../library-settings-return/results.json) and Linux [Light](../library-settings-return/linux/light/results.json) and [Dark](../library-settings-return/linux/dark/results.json) at 1× and 2× on both X11 and Wayland. These checks use recorded input. Narrator and VoiceOver speech, Windows high DPI and Windows Dark remain open.

## Replay

```sh
python3 scripts/verify-settings-parity.py
python3 -m unittest discover -s scripts -p test_settings_parity.py
```

For a CI capture, extract the matching `windows-glass` and `library-readback` artifacts into the same directory. Pass its `settings-access` directory to `scripts/verify-library-settings-access.py --check-recorded` and its `settings-return` directory to `scripts/verify-library-settings-return.py --windows --check-recorded`.
