# SwiftUI bar measurements on iPhone and iPad

The [native app](../../../reference/bar-study/BarStudy.swift) ran on the iPhone 17 and iPad (A16) simulators with iOS and iPadOS 27.3 (24C64) and Xcode 27.3. [XCTest](../../../reference/bar-study/BarStudyTests.swift) used taps in portrait in Light, Dark and mirrored Light. All six sequences passed. The foreground window was key, with standard contrast, transparency and motion. This measures the SwiftUI reference. Web results are in the [badge](../badge/README.md) and [toolbar](../toolbar-spacer/README.md) comparisons.

| Measurement in points | [iPhone 17](iPhone-17.json) | [iPad A16](iPad-A16.json) |
| --- | ---: | ---: |
| Viewport | 402 × 874 at 3× | 820 × 1180 at 2× |
| Tab accessibility frame height | 54 | 36 |
| Extra center distance across fixed spacer | 3.33 | 3.50 |
| Bottom command centers from the leading edge | 52, 201, 350 | 32, 410, 788 |

## What the user sees

Inbox starts at zero with no badge. Saved shows New and Explore shows 12. A tap sets Inbox to 7, clears Saved and changes Explore to 128. Selecting Explore and restoring the first values leaves Explore selected. All three tab centers stay fixed. The [grader](../../../scripts/check-mobile-bars.py) counts two red badge regions per frame, measures their dimensions and checks the nearest tab in both writing directions.

| Device | Initial | Updated |
| --- | --- | --- |
| iPhone | [Light](iPhone-17/light-initial.png) | [Light](iPhone-17/light-updated.png) |
| iPad | [Mirrored Light](iPad-A16/rtl-initial.png) | [Mirrored Light](iPad-A16/rtl-updated.png) |

On the phone, the accessibility value changed with the number or text. On the tablet, the top tabs displayed the badges while returning empty values to XCTest. This difference matters when inspecting an interface through its accessibility tree. The Web implementation exposes the description in both layouts. VoiceOver speech and physical input timing remain unmeasured.

## How the actions move

The trailing group contains Write and Flag, followed by a fixed spacer and Add. Two flexible spacers distribute Begin, Pause and Finish along the bottom. XCTest tapped all six actions, checked the visible result after each, removed the fixed spacer, then restored it. The [joined](iPhone-17/light-joined.png) and [separated](iPhone-17/light-separate.png) bars show why measuring only the outer frame can miss a change in group spacing.

Each capture retains the unscaled top strip from 28–128 pt or the bottom 100 pt. Toolbar images stack those two strips. Each JSON file records accessibility frames in screen coordinates, environment settings and the SHA-256 of every strip. The image checks cover badge placement. Toolbar distances use accessibility frames, which can be smaller than the visible controls.

## Reproduce

Use Python with Pillow and NumPy to recheck both sets of 21 frames.

```sh
python3 scripts/check-mobile-bars.py --check-recorded
```

For a fresh reference, install XcodeGen and the 27.3 simulator runtime. The script creates and removes a temporary simulator for each model in sequence. Use a new output directory.

```sh
python3 scripts/check-mobile-bars.py --capture target/swiftui-bar-study
```
