# Library and Settings on macOS

On December 27, 2026, Glassloom 0.3 ran on an Apple M2 Max with macOS 27.3.1 (26C91) and a 2× display. The [hidden Metal inspector](../../../../reference/inspection/library.rs) drove the [example](../../../../crates/glassloom/examples/library/scene.rs) through GPUI mouse and key events. The windows used simulated activation and the system’s light appearance. Motion and transparency were enabled, with standard contrast.

| Scenario | Frames | Checks | Result |
| --- | ---: | ---: | --- |
| `settings-return` | 8 | 89 | Open from search. The profile changes, the first bare key leaves the query alone and Command-F resumes editing. |
| `settings-reopen` | 14 | 148 | Select Pine, turn off previews and choose Large. The next Open Settings click creates a fresh panel with the saved profile. |
| `settings-fast-close` | 9 | 101 | Replace the profile and close in the same GPUI update. The Library retains both Pine and the new profile. |

[All 31 checkpoints](replays.json) include the window, focus, model, input and SHA-256 of each PNG. Compare the [selection before Settings](select.png) with the [first frame after closing](returned.png). The filter and Pine survive while the larger title, missing preview and new summary show the preferences took effect.

Before the fix, replacing Home with `atlas` and closing before the text observer ran showed `atlas` in the field but Home in the returning window. The close handler now saves the latest text before releasing the view. This forced ordering reproduced the loss in the hidden window. Ordinary-speed typing in the visible comparison did not reproduce that race.

## Reproduce

```sh
python3 scripts/inspect-macos.py suite native/library --capture frames --jobs 3
./scripts/compare-library --settings-return
./scripts/compare-library --settings
```

The last two commands drive visible SwiftUI and Glassloom windows with system keyboard and pointer events. They require Accessibility and Screen Recording access. [Window and accessibility observations](visible.json) cover eight keyboard checkpoints and 13 Settings checkpoints in each app and appearance, with hashes of the captured images. Both window returns preserved the active query. The two-window study also checks that Find resumes editing in the correct window.

Hidden PNGs contain the GPUI draw pass. AppKit supplies the panel background in the visible app. Simulated activation cannot grade OS focus transfer, speech, display latency or physical touch. The [Web modal comparison](../../../web/library-return.md) exercises its own focus and interruption paths.
