# Keyboard and assistive focus in Preferences

Run `python3 scripts/verify-preferences-focus.py` from the checkout to grade the recorded data. The [28 inputs](../../../ports/preferences-focus.steps) drive the same [Preferences example](../../../crates/glassloom/examples/preferences/scene.rs) as the [layout study](../preferences/README.md) in a new window. These are separate runs. The image study has no matching frames for the assistive actions.

| Client | Recording | What the client reads |
| --- | --- | --- |
| [Mac AX](mac/observations.json) | [macOS 26 runner](https://github.com/cloakyard/glassloom/actions/runs/49497924246), Keyboard Navigation on | Application focus, per-control focus, values and notification targets |
| [Windows UI Automation](windows/observations.json) | Same run, Windows Server 2022 at 96 DPI | Focused element, control patterns, group selection and client rectangles |
| [AT-SPI](linux/results.json) | Software Vulkan on X11 and Wayland at 1× and 2× | Control flags, values, focus gains and checked, pressed and value events |
| Orca 48.1 | [X11](linux/x11/1/utterances.json) and [Wayland](linux/wayland/1/utterances.json) at both scales | Utterance strings from the reader's debug output during each step |

The app used revision `3c289638` on all platforms. Each client observed 16 moves. After wrapping from the slider to the switch and back, the client focused each directly and set the volume to 0.8. The slider retained focus as the form scrolled, narrowed, enlarged its text, shrank and mirrored. Mac and Linux emitted no further focus gains in those five steps. Tab and Shift-Tab then visited the switch, stepper, selected sound and slider in both directions. The committed sound changed only on Space.

## Control order and clipped bounds

The [shared grader](../../../scripts/preferences_access.py) checks the order of controls returned by each accessibility client separately from keyboard focus. The [SwiftUI form on macOS 27.3.1](../../verification/forms/swiftui.json) exposes previews, repeats, the sound group with Bell, Drop and Ping, then volume. The Linux probe reads each option directly and keeps scrolled controls in its list. AX and UI Automation omit controls that scroll completely out of view. On the final Shift-Tab, previews regains focus and the partially visible stepper remains accessible. Its Windows rectangle ends at the pane boundary at y = 172 px.

The 28 keyboard and assistive steps and [42 availability steps](../preferences-availability/README.md) passed on all six archived configurations. We also regraded the two [desktop CI recordings at `44751701`](https://github.com/cloakyard/glassloom/actions/runs/52495816865) on macOS 26 with Keyboard Navigation on and Windows Server 2022 at 96 DPI. Across those 560 snapshots the grader checked 3,464 control entries. AX notification targets matched the settled control values and focus flags. AT-SPI events matched the control roles. On Windows, 250 stepper and slider observations exposed the expected limits, increments and read-only status. Each of the 130 visible sound groups had three adjacent option rectangles covering the group.

Run `python3 scripts/verify-preferences-availability.py` alongside the focus check. The [regression tests](../../../scripts/test_settings_parity.py) reject 18 changes to copies of the recordings, including reversed lists, missing siblings, stale events and bounds outside the pane. These checks measure the external clients' observations. Spoken traversal with VoiceOver and Narrator remains open.

## What changed

The [initial Mac client](before/mac/observations.json) saw the window as the focused element even while individual controls reported focus. After the renderer began asking the visible control peers, the external focus, flags and notifications agreed. The picker now exposes its keyboard cursor independently of its selected option.

The earlier [X11](before/x11/utterances.json) and [Wayland](before/wayland/utterances.json) runs at 1× used `0b80987e`. Orca read the group name, stayed silent on Right and read the sixth tenth as “0.6000000000000001”. It now reads “Bell selected radio button”, “Drop not selected radio button” and “0.6”. It reads “Drop selected radio button” when focus returns.

On X11 Orca also said “selected” on Space. The Wayland runs recorded both AT-SPI checked changes but no utterance in that step. Orca 48.1 checks for a preceding Space key before presenting a radio-button checked event. Here the Wayland app receives input through wtype while the reader uses a separate Xvfb display for its keymap. The reader did not echo those keys. Repeat with a physical keyboard and the user's Wayland session. Audio, VoiceOver and Narrator remain untested here.

## Repeat the study

The [desktop workflow](../../../.github/workflows/preferences-focus.yml) runs the [Mac observer](../../../reference/interaction/PreferencesAX.swift) and [Windows client](../../../ports/windows/preferences_focus.py). The Mac runner temporarily enables Keyboard Navigation and restores its initial setting on exit. Pass an extracted artifact to `python3 scripts/verify-preferences-focus.py --desktop DIR`.

In the prepared Linux test environment, run `scripts/compare-studio-linux --preferences-focus`. For speech, set `GLASS_PREFERENCES_ORCA` to the English Orca 48.1 executable. The [reader helper](../../../ports/linux/preferences_orca.py) runs in the fixture's disposable session. The archive retains utterance strings and omits the raw debug file. Use `--linux DIR` to grade a directory containing all four sessions. The archived check requires the utterances.
